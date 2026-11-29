"""Sessões, login e administração de contas (ADR-031; SPEC autenticação, RS-01 a RS-13).

A identidade de uma requisição vem só de `AuthService.authenticate`, a partir do token do cookie.
Nada que o navegador envie (perfil, usuário, autor, destinatário) define identidade.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import hmac
import logging
import secrets
from typing import Callable, Optional
import uuid

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext, current_actor
from app.application.services.permission_catalog import (
    ADMIN_ROLE, LINK_RULES, ROLE_DEFAULT_SECTOR, ROLES, permissions_for,
)
from app.domain.entities.user import User
from app.domain.events import DomainEvent, EventType
from app.infrastructure.events import build_publisher
from app.infrastructure.persistence.models.auth_model import (
    AccountRequestModel, AuthLoginAttemptModel, AuthSessionModel, AuthTrustedDeviceModel, UserAccessProfileModel,
)
from app.infrastructure.persistence.models.patient_model import PatientModel
from app.infrastructure.persistence.models.professional_model import ProfessionalModel
from app.infrastructure.persistence.models.role_models import RoleModel, user_roles
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.security.passwords import (
    burn_verification_time, hash_password, password_policy_errors, verify_password,
)
from config.settings import settings

logger = logging.getLogger("healthos.auth")

SESSION_COOKIE = "hos_session"
ATTEMPT_WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_ACCOUNT = 5
MAX_FAILURES_PER_IP = 20
# Dispositivo conhecido: o bloqueio por conta não vale nele, mas ele tem limite próprio de falhas.
MAX_FAILURES_PER_DEVICE = 5
DEVICE_COOKIE = "hos_device"
DEVICE_LIFETIME = timedelta(days=30)
TOUCH_INTERVAL = timedelta(seconds=60)
GENERIC_LOGIN_ERROR = "E-mail ou senha inválidos."
PENDING_APPROVAL_MESSAGE = "Cadastro aguardando aprovação de um administrador."


class AuthError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def keyed_digest(value: str) -> str:
    """HMAC com a chave do sistema: permite contar tentativas sem guardar e-mail nem IP."""
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def ip_limit_enabled() -> bool:
    """Limite de tentativas por IP.

    Fora de produção, sempre. Em produção, só com TRUSTED_PROXY_COUNT > 0 (o IP do cliente vem do fim
    do X-Forwarded-For, que o proxy confiável acrescenta): sem isso a conexão chega do balanceador e
    todos os visitantes dividiriam o mesmo contador. Em qualquer caso valem o limite por conta e o
    do dispositivo conhecido; ver README, "Proxy e limite de tentativas".
    """
    return settings.ENVIRONMENT != "production" or settings.TRUSTED_PROXY_COUNT > 0


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


@dataclass(frozen=True)
class AccountView:
    id: uuid.UUID
    full_name: str
    email: str
    cpf: str
    phone: Optional[str]
    is_active: bool
    role: Optional[str]
    professional_id: Optional[uuid.UUID]
    patient_id: Optional[uuid.UUID]
    sector: Optional[str]
    is_demo: bool


class _Base:
    def __init__(self, session: AsyncSession, clock: Callable[[], datetime] = datetime.now):
        self.session = session
        self.clock = clock

    async def _publish(self, event_type: EventType, entity_id: uuid.UUID, summary: str,
                       data: Optional[dict] = None) -> None:
        await build_publisher(self.session).publish(DomainEvent(
            event_type=event_type, occurred_at=self.clock(), entity_type="Usuário", entity_id=entity_id,
            summary=summary, data=data or {}))

    async def _role_of(self, user_id: uuid.UUID) -> Optional[str]:
        return await self.session.scalar(
            select(RoleModel.name).join(user_roles, user_roles.c.role_id == RoleModel.id)
            .where(user_roles.c.user_id == user_id).order_by(RoleModel.name).limit(1))

    async def _profile(self, user_id: uuid.UUID) -> Optional[UserAccessProfileModel]:
        return await self.session.get(UserAccessProfileModel, user_id)

    async def revoke_all(self, user_id: uuid.UUID, reason: str) -> int:
        result = await self.session.execute(
            update(AuthSessionModel)
            .where(AuthSessionModel.user_id == user_id, AuthSessionModel.revoked_at.is_(None))
            .values(revoked_at=self.clock(), revoked_reason=reason))
        return result.rowcount or 0


class AuthService(_Base):
    """Login, validação de sessão, logout e troca de senha."""

    async def _build_context(self, user: UserModel, session_id: uuid.UUID) -> AccessContext:
        role = await self._role_of(user.id)
        profile = await self._profile(user.id)
        return AccessContext(
            user_id=user.id, session_id=session_id, full_name=user.full_name, email=user.email, role=role,
            permissions=permissions_for(role),
            professional_id=profile.professional_id if profile else None,
            patient_id=profile.patient_id if profile else None,
            sector=(profile.sector if profile and profile.sector else ROLE_DEFAULT_SECTOR.get(role or "")),
            is_demo=bool(profile and profile.is_demo),
            must_change_password=bool(profile and profile.must_change_password),
        )

    async def _recent_failures(self, column, digest: str, now: datetime) -> int:
        return await self.session.scalar(
            select(func.count()).select_from(AuthLoginAttemptModel).where(
                column == digest, AuthLoginAttemptModel.succeeded.is_(False),
                AuthLoginAttemptModel.attempted_at >= now - ATTEMPT_WINDOW)) or 0

    async def _trusted_device(self, token: Optional[str], user: Optional[UserModel], now: datetime):
        if not token or user is None or len(token) > 200:
            return None
        return await self.session.scalar(select(AuthTrustedDeviceModel).where(
            AuthTrustedDeviceModel.token_hash == token_digest(token), AuthTrustedDeviceModel.user_id == user.id,
            AuthTrustedDeviceModel.expires_at > now))

    async def login(self, email: str, password: str, ip: str, user_agent: Optional[str],
                    device_token: Optional[str] = None) -> tuple[str, AccessContext]:
        """Entra e cria a sessão. Limites: por conta (5 falhas em 15 min), por IP quando há IP de cliente
        confiável (20) e, no navegador onde a conta já entrou (dispositivo conhecido), só o limite do
        próprio dispositivo (5): quem tenta adivinhar a senha não bloqueia o usuário legítimo ali.
        A mensagem é a mesma exista ou não o e-mail. `self.new_device_token` traz o token do cookie
        do dispositivo quando um novo é emitido."""
        now = self.clock()
        self.new_device_token = None
        email = normalize_email(email)
        email_hash, ip_hash = keyed_digest("email:" + email), keyed_digest("ip:" + (ip or "?"))
        failure_entity = uuid.uuid5(uuid.NAMESPACE_URL, f"healthos/login/{email_hash}")

        user = await self.session.scalar(select(UserModel).where(func.lower(UserModel.email) == email))
        device = await self._trusted_device(device_token, user, now)
        origin_hash = keyed_digest(f"device:{device.id}") if device else ip_hash
        if device:
            blocked_account = blocked_ip = False
            blocked_device = await self.session.scalar(
                select(func.count()).select_from(AuthLoginAttemptModel).where(
                    AuthLoginAttemptModel.email_hash == email_hash, AuthLoginAttemptModel.ip_hash == origin_hash,
                    AuthLoginAttemptModel.succeeded.is_(False),
                    AuthLoginAttemptModel.attempted_at >= now - ATTEMPT_WINDOW)) >= MAX_FAILURES_PER_DEVICE
        else:
            blocked_device = False
            blocked_account = await self._recent_failures(AuthLoginAttemptModel.email_hash, email_hash, now) \
                >= MAX_FAILURES_PER_ACCOUNT
            blocked_ip = ip_limit_enabled() and \
                await self._recent_failures(AuthLoginAttemptModel.ip_hash, ip_hash, now) >= MAX_FAILURES_PER_IP
        if blocked_account or blocked_ip or blocked_device:
            burn_verification_time(password)
            await self._publish(EventType.LOGIN_BLOCKED, failure_entity,
                                "Login bloqueado temporariamente por excesso de tentativas.",
                                {"por_conta": blocked_account, "por_ip": blocked_ip, "por_dispositivo": blocked_device})
            await self.session.commit()
            raise AuthError(429, "Muitas tentativas. Aguarde alguns minutos e tente novamente.")

        password_ok = False
        if user is None:
            burn_verification_time(password)
            valid = False
        else:
            password_ok = verify_password(password, user.password_hash)
            valid = password_ok and bool(user.is_active)

        self.session.add(AuthLoginAttemptModel(email_hash=email_hash, ip_hash=origin_hash, succeeded=valid,
                                               attempted_at=now))
        if not valid:
            await self._publish(EventType.LOGIN_FAILED, user.id if user else failure_entity,
                                "Tentativa de login recusada.", {"conta_existente": user is not None})
            await self.session.commit()  # a tentativa conta mesmo com a resposta de erro
            # Cadastro público pendente: só quem sabe a senha descobre que a conta aguarda aprovação.
            if password_ok and await self.session.scalar(select(AccountRequestModel.id).where(
                    AccountRequestModel.user_id == user.id, AccountRequestModel.status == "PENDENTE")):
                raise AuthError(403, PENDING_APPROVAL_MESSAGE)
            raise AuthError(401, GENERIC_LOGIN_ERROR)

        role = await self._role_of(user.id)
        if role not in ROLES:
            await self.session.commit()
            raise AuthError(403, "Conta sem perfil de acesso. Procure o administrador do sistema.")

        token = secrets.token_urlsafe(32)  # RS-03; um token novo a cada login (RS-06)
        model = AuthSessionModel(
            user_id=user.id, token_hash=token_digest(token), created_at=now, last_seen_at=now,
            idle_expires_at=now + timedelta(minutes=settings.SESSION_IDLE_MINUTES),
            absolute_expires_at=now + timedelta(hours=settings.SESSION_ABSOLUTE_HOURS),
            user_agent=(user_agent or "")[:200] or None)
        self.session.add(model)
        if device:
            device.last_used_at = now
        else:
            self.new_device_token = secrets.token_urlsafe(32)
            self.session.add(AuthTrustedDeviceModel(user_id=user.id, token_hash=token_digest(self.new_device_token),
                                                    created_at=now, last_used_at=now, expires_at=now + DEVICE_LIFETIME))
        await self.session.flush()
        context = await self._build_context(user, model.id)
        current_actor.set(context)
        await self._publish(EventType.LOGIN_SUCCEEDED, user.id, f"Login realizado (perfil {role}).",
                            {"perfil": role})
        return token, context

    async def authenticate(self, token: Optional[str]) -> Optional[AccessContext]:
        if not token or len(token) > 200:
            return None
        model = await self.session.scalar(select(AuthSessionModel).where(
            AuthSessionModel.token_hash == token_digest(token)))
        if model is None or model.revoked_at is not None:
            return None
        now = self.clock()
        user = await self.session.get(UserModel, model.user_id)
        if now >= model.idle_expires_at or now >= model.absolute_expires_at or user is None or not user.is_active:
            reason = "INATIVO" if user is None or not user.is_active else (
                "EXPIRADA_ABSOLUTA" if now >= model.absolute_expires_at else "EXPIRADA_INATIVIDADE")
            model.revoked_at, model.revoked_reason = now, reason
            if user is not None:
                await self._publish(EventType.SESSION_EXPIRED, user.id, "Sessão encerrada por expiração.",
                                    {"motivo": reason})
            await self.session.commit()  # registra a expiração mesmo com a resposta 401
            return None
        if now - model.last_seen_at >= TOUCH_INTERVAL:
            model.last_seen_at = now
            model.idle_expires_at = min(now + timedelta(minutes=settings.SESSION_IDLE_MINUTES),
                                        model.absolute_expires_at)
        return await self._build_context(user, model.id)

    async def logout(self, context: AccessContext) -> None:
        await self.session.execute(
            update(AuthSessionModel).where(AuthSessionModel.id == context.session_id,
                                           AuthSessionModel.revoked_at.is_(None))
            .values(revoked_at=self.clock(), revoked_reason="LOGOUT"))
        await self._publish(EventType.LOGOUT, context.user_id, "Logout realizado.")

    async def change_password(self, context: AccessContext, current: str, new: str) -> None:
        if context.is_demo:
            raise AuthError(403, "Esta conta é provisionada pelo ambiente: a senha é definida na configuração do servidor.")
        user = await self.session.get(UserModel, context.user_id)
        if user is None or not verify_password(current, user.password_hash):
            raise AuthError(400, "Senha atual incorreta.")
        errors = password_policy_errors(new, user.email)
        if errors:
            raise AuthError(400, " ".join(errors))
        if verify_password(new, user.password_hash):
            raise AuthError(400, "A nova senha deve ser diferente da atual.")
        user.password_hash = hash_password(new)
        profile = await self._profile(user.id)
        if profile:
            profile.must_change_password = False
        await self.revoke_all(user.id, "SENHA_ALTERADA")  # RS-05: inclusive a sessão atual
        await self._publish(EventType.PASSWORD_CHANGED, user.id, "Senha alterada pelo próprio usuário.")


ADMIN_AUTHORITY = "system:admin"


def _require_admin_authority(actor: AccessContext, *roles: Optional[str]) -> None:
    """Criar, promover a ou rebaixar de ADMIN_SISTEMA exige `system:admin`, além de `user:write` ou
    `role:assign` (CA-AC-19). Assim, se `user:write` for dada a outro perfil, ele não cria administradores."""
    if ADMIN_ROLE in roles and ADMIN_AUTHORITY not in actor.permissions:
        raise AuthError(403, "Só o administrador do sistema cria contas de administrador ou altera esse perfil.")


class AccountService(_Base):
    """Administração de contas pelo administrador do sistema, com proteções contra elevação (RS-12)."""

    async def view(self, user: UserModel) -> AccountView:
        profile = await self._profile(user.id)
        return AccountView(
            id=user.id, full_name=user.full_name, email=user.email, cpf=user.cpf, phone=user.phone,
            is_active=bool(user.is_active), role=await self._role_of(user.id),
            professional_id=profile.professional_id if profile else None,
            patient_id=profile.patient_id if profile else None,
            sector=profile.sector if profile else None, is_demo=bool(profile and profile.is_demo))

    async def list_accounts(self) -> list[AccountView]:
        users = (await self.session.scalars(select(UserModel).order_by(UserModel.full_name))).all()
        return [await self.view(u) for u in users]

    async def _get(self, user_id: uuid.UUID) -> UserModel:
        user = await self.session.get(UserModel, user_id)
        if user is None:
            raise AuthError(404, "Usuário não encontrado.")
        return user

    async def _active_admins(self) -> int:
        return await self.session.scalar(
            select(func.count()).select_from(UserModel)
            .join(user_roles, user_roles.c.user_id == UserModel.id)
            .join(RoleModel, RoleModel.id == user_roles.c.role_id)
            .where(RoleModel.name == ADMIN_ROLE, UserModel.is_active.is_(True))) or 0

    async def validate_links(self, role: str, professional_id: Optional[uuid.UUID],
                             patient_id: Optional[uuid.UUID], sector: Optional[str],
                             user_id: Optional[uuid.UUID] = None) -> Optional[str]:
        """Confere o vínculo exigido pelo perfil. Devolve o setor efetivo."""
        definition = ROLES.get(role)
        if definition is None:
            raise AuthError(400, "Perfil desconhecido.")
        rule = definition.link_rule
        if patient_id is not None and await self.session.get(PatientModel, patient_id) is None:
            raise AuthError(404, "Paciente não encontrado.")
        professional = None
        if professional_id is not None:
            professional = await self.session.get(ProfessionalModel, professional_id)
            if professional is None:
                raise AuthError(404, "Profissional não encontrado.")
        if rule != "any":  # "any" existe só no perfil definido pelos testes automatizados
            required_professional, sectors, default_sector, required_patient = LINK_RULES[rule]
            if required_patient != (patient_id is not None):
                raise AuthError(400, "Só o perfil Paciente se vincula a um paciente, e ele exige esse vínculo.")
            if required_professional and professional is None:
                raise AuthError(400, f"O perfil {definition.label} exige o vínculo com um profissional.")
            if professional is not None:
                allows_professional = rule in ("professional", "pharmacy", "laboratory")
                if not allows_professional or (definition.professional_types and
                                               professional.professional_type not in definition.professional_types):
                    raise AuthError(400, "O tipo do profissional não corresponde ao perfil.")
            if sector is not None and sector not in sectors:
                raise AuthError(400, "Setor incompatível com o perfil.")
            if sector is None:
                sector = default_sector
        for column, value, label in ((UserAccessProfileModel.professional_id, professional_id, "profissional"),
                                     (UserAccessProfileModel.patient_id, patient_id, "paciente")):
            if value is not None:
                owner = await self.session.scalar(select(UserAccessProfileModel.user_id).where(column == value))
                if owner is not None and owner != user_id:
                    raise AuthError(409, f"Este {label} já está vinculado a outra conta.")
        return sector

    async def _set_role(self, user_id: uuid.UUID, role: str) -> None:
        role_id = await self.session.scalar(select(RoleModel.id).where(RoleModel.name == role))
        if role_id is None:
            raise AuthError(400, "Perfil não sincronizado no banco.")
        await self.session.execute(delete(user_roles).where(user_roles.c.user_id == user_id))
        await self.session.execute(insert(user_roles).values(user_id=user_id, role_id=role_id))

    async def create(self, actor: AccessContext, *, full_name: str, email: str, cpf: str, password: str,
                     phone: Optional[str], role: str, professional_id=None, patient_id=None, sector=None,
                     is_demo: bool = False) -> AccountView:
        _require_admin_authority(actor, role)
        email = normalize_email(email)
        errors = password_policy_errors(password, email)
        if errors:
            raise AuthError(400, " ".join(errors))
        try:
            User(full_name=full_name, email=email, cpf=cpf, password_hash="!", phone=phone)
        except ValueError as exc:
            raise AuthError(400, str(exc)) from exc
        if await self.session.scalar(select(UserModel.id).where(func.lower(UserModel.email) == email)):
            raise AuthError(409, "Já existe um usuário com este e-mail.")
        if await self.session.scalar(select(UserModel.id).where(UserModel.cpf == cpf)):
            raise AuthError(409, "Já existe um usuário com este CPF.")
        sector = await self.validate_links(role, professional_id, patient_id, sector)
        user = UserModel(email=email, password_hash=hash_password(password), full_name=full_name, cpf=cpf,
                         phone=phone, is_active=True)
        self.session.add(user)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise AuthError(409, "Usuário duplicado.") from exc
        self.session.add(UserAccessProfileModel(user_id=user.id, professional_id=professional_id,
                                                patient_id=patient_id, sector=sector, is_demo=is_demo))
        await self._set_role(user.id, role)
        await self.session.flush()
        await self._publish(EventType.USER_CREATED, user.id, f"Usuário criado com o perfil {role}.",
                            {"perfil": role, "demonstracao": is_demo})
        return await self.view(user)

    async def assign_role(self, actor: AccessContext, user_id: uuid.UUID, role: str, professional_id=None,
                          patient_id=None, sector=None) -> AccountView:
        if user_id == actor.user_id:
            raise AuthError(403, "Ninguém altera o próprio perfil.")
        user = await self._get(user_id)
        profile = await self._profile(user_id)
        if profile is not None and profile.is_demo:
            raise AuthError(403, "Contas provisionadas pelo ambiente não têm o perfil alterado nem são promovidas.")
        current = await self._role_of(user_id)
        _require_admin_authority(actor, role, current)
        if current == ADMIN_ROLE and role != ADMIN_ROLE and user.is_active and await self._active_admins() <= 1:
            raise AuthError(409, "Não é possível remover o último administrador ativo.")
        sector = await self.validate_links(role, professional_id, patient_id, sector, user_id=user_id)
        if profile is None:
            profile = UserAccessProfileModel(user_id=user_id)
            self.session.add(profile)
        profile.professional_id, profile.patient_id, profile.sector = professional_id, patient_id, sector
        await self._set_role(user_id, role)
        await self.revoke_all(user_id, "PERFIL_ALTERADO")  # as permissões mudaram
        await self.session.flush()
        await self._publish(EventType.ROLE_ASSIGNED, user_id, f"Perfil atribuído: {role}.",
                            {"perfil_anterior": current, "perfil": role})
        return await self.view(user)

    async def update(self, actor: AccessContext, user_id: uuid.UUID, *, full_name=None, phone=None,
                     is_active=None) -> AccountView:
        user = await self._get(user_id)
        if full_name is not None:
            if len(full_name.strip()) < 3:
                raise AuthError(400, "O nome completo deve ter pelo menos 3 caracteres.")
            user.full_name = full_name.strip()
        if phone is not None:
            user.phone = phone
        if is_active is False and user.is_active:
            await self._deactivate(actor, user)
        elif is_active is True and not user.is_active:
            user.is_active = True
            await self._publish(EventType.USER_REACTIVATED, user.id, "Usuário reativado.")
        await self.session.flush()
        return await self.view(user)

    async def deactivate(self, actor: AccessContext, user_id: uuid.UUID) -> None:
        user = await self._get(user_id)
        if user.is_active:
            await self._deactivate(actor, user)

    async def _deactivate(self, actor: AccessContext, user: UserModel) -> None:
        if user.id == actor.user_id:
            raise AuthError(403, "Ninguém desativa a própria conta.")
        if await self._role_of(user.id) == ADMIN_ROLE and await self._active_admins() <= 1:
            raise AuthError(409, "Não é possível desativar o último administrador ativo.")
        user.is_active = False
        await self.revoke_all(user.id, "USUARIO_DESATIVADO")
        await self._publish(EventType.USER_DEACTIVATED, user.id, "Usuário desativado.")
