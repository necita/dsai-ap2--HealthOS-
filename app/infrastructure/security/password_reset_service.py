"""Recuperação de senha por e-mail (SPEC 2026-11-27, cadastro e recuperação de senha).

- O pedido sempre tem a mesma resposta; só contas elegíveis recebem e-mail: ativas, com perfil,
  que não são de demonstração (compartilhadas) nem cadastros pendentes.
- Token de 256 bits (`secrets.token_urlsafe(32)`); o banco guarda só o SHA-256. Vale
  PASSWORD_RESET_MINUTES (30) e uma única vez; pedir de novo invalida os anteriores.
- O link leva o token depois do "#", que o navegador não envia ao servidor (não aparece em logs).
- O e-mail sai depois da resposta (tarefa em segundo plano): o tempo de resposta não revela se a
  conta existe. Falha no envio invalida o token e registra só o motivo.
- Redefinir a senha revoga todas as sessões da conta.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import secrets
from typing import Optional
import uuid

from sqlalchemy import func, select, update

from app.application.services.permission_catalog import ROLES
from app.domain.events import EventType
from app.infrastructure.mail import MailDeliveryError, MailMessage, deliver, mail_enabled
from app.infrastructure.persistence.database import AsyncSessionLocal
from app.infrastructure.persistence.models.auth_model import PasswordResetTokenModel
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.security import request_limits
from app.infrastructure.security.auth_service import AuthError, _Base, keyed_digest, normalize_email, token_digest
from app.infrastructure.security.passwords import hash_password, password_policy_errors, verify_password
from app.infrastructure.security.registration_service import pending_request
from config.settings import settings

logger = logging.getLogger("healthos.auth")

RESET_REQUESTED = ("Se houver uma conta elegível com este e-mail, enviaremos um link para redefinir a "
                   "senha. Confira a caixa de entrada.")
INVALID_LINK = "Link de recuperação inválido ou expirado. Solicite um novo."
RESET_UNAVAILABLE = "Recuperação de senha indisponível neste ambiente."


@dataclass(frozen=True)
class ResetMail:
    """O que a tarefa em segundo plano precisa para enviar (e, se falhar, invalidar o token)."""
    token_id: uuid.UUID
    message: MailMessage


def account_for_update(email: str):
    """Conta pelo e-mail, com bloqueio da linha até o fim da transação (SELECT ... FOR UPDATE no
    PostgreSQL). O SQLite não tem FOR UPDATE (o SQLAlchemy omite a cláusula), mas serializa as
    escritas: o primeiro pedido segura o banco até o commit, e o seguinte só continua depois."""
    return select(UserModel).where(func.lower(UserModel.email) == email).with_for_update()


def reset_link(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/redefinir-senha#token={token}"


def reset_message(to: str, link: str, minutes: int) -> MailMessage:
    text = (
        "Olá,\n\n"
        "Recebemos um pedido para redefinir a senha da sua conta no HealthOS AP2 "
        "(ambiente didático de demonstração, com dados fictícios).\n\n"
        f"Para criar uma nova senha, abra o link abaixo em até {minutes} minutos. Ele vale uma única vez:\n"
        f"{link}\n\n"
        "Se você não fez este pedido, ignore esta mensagem: a senha atual continua valendo.\n"
    )
    return MailMessage(to=to, subject="HealthOS AP2: redefinição de senha", text=text)


class PasswordResetService(_Base):

    async def _eligible(self, user: Optional[UserModel]) -> bool:
        if user is None or not user.is_active:
            return False
        profile = await self._profile(user.id)
        if profile is None or profile.is_demo:  # contas de demonstração são compartilhadas
            return False
        if await self._role_of(user.id) not in ROLES:
            return False
        return not await pending_request(self.session, user.id)

    async def _invalidate_open_tokens(self, user_id: uuid.UUID, now: datetime) -> None:
        await self.session.execute(
            update(PasswordResetTokenModel)
            .where(PasswordResetTokenModel.user_id == user_id, PasswordResetTokenModel.used_at.is_(None),
                   PasswordResetTokenModel.invalidated_at.is_(None))
            .values(invalidated_at=now))

    async def _consume(self, token_id: uuid.UUID, now: datetime) -> bool:
        """Consumo atômico: um único UPDATE condicionado ao token ainda livre e dentro da validade.
        Só uma requisição altera a linha. No PostgreSQL, a segunda espera o bloqueio da linha e, depois
        do commit da primeira, reavalia a condição e não altera nada; no SQLite, as escritas já são
        serializadas pelo próprio banco. Nos dois, o número de linhas alteradas decide."""
        result = await self.session.execute(
            update(PasswordResetTokenModel)
            .where(PasswordResetTokenModel.id == token_id, PasswordResetTokenModel.used_at.is_(None),
                   PasswordResetTokenModel.invalidated_at.is_(None), PasswordResetTokenModel.expires_at > now)
            .values(used_at=now)
            .execution_options(synchronize_session=False))
        return result.rowcount == 1

    async def request_reset(self, email: str, base_url: str) -> Optional[ResetMail]:
        """Prepara o e-mail quando a conta é elegível. A resposta da API é sempre a mesma."""
        if not mail_enabled():
            raise AuthError(403, RESET_UNAVAILABLE)
        email = normalize_email(email)
        now = self.clock()
        email_hash = keyed_digest("reset:" + email)
        limited = await request_limits.over_limit(self.session, request_limits.RESET_REQUEST, now, email_hash)
        request_limits.record(self.session, request_limits.RESET_REQUEST, now, email_hash)
        if limited:
            return None
        user = await self.session.scalar(account_for_update(email))
        if not await self._eligible(user):
            return None
        # Com a linha da conta bloqueada, pedidos simultâneos passam um de cada vez: cada um invalida
        # os tokens já gravados (inclusive o do pedido anterior, já confirmado) e grava o seu. Ao fim,
        # só o token mais recente fica válido.
        # Data tomada depois do bloqueio: a ordem dos tokens é a ordem em que foram gravados, e o mais
        # recente é sempre o único válido (o pedido pode ter esperado a vez de outro).
        issued = self.clock()
        await self._invalidate_open_tokens(user.id, issued)
        token = secrets.token_urlsafe(32)
        model = PasswordResetTokenModel(user_id=user.id, token_hash=token_digest(token), created_at=issued,
                                        expires_at=issued + timedelta(minutes=settings.PASSWORD_RESET_MINUTES))
        self.session.add(model)
        await self.session.flush()
        await self._publish(EventType.PASSWORD_RESET_REQUESTED, user.id, "Recuperação de senha solicitada.")
        return ResetMail(token_id=model.id, message=reset_message(
            user.email, reset_link(base_url, token), settings.PASSWORD_RESET_MINUTES))

    async def confirm(self, token: str, new_password: str) -> None:
        now = self.clock()
        if await request_limits.over_limit(self.session, request_limits.RESET_CONFIRM_FAILURE, now):
            raise AuthError(429, "Muitas tentativas com links inválidos. Tente novamente mais tarde.")
        model = None
        if token and len(token) <= 200:
            model = await self.session.scalar(select(PasswordResetTokenModel).where(
                PasswordResetTokenModel.token_hash == token_digest(token)))
        user = await self.session.get(UserModel, model.user_id) if model else None
        usable = (model is not None and model.used_at is None and model.invalidated_at is None
                  and now < model.expires_at and await self._eligible(user))
        if not usable:
            request_limits.record(self.session, request_limits.RESET_CONFIRM_FAILURE, now)
            await self.session.commit()  # a falha conta para o limite mesmo com a resposta de erro
            raise AuthError(400, INVALID_LINK)
        errors = password_policy_errors(new_password, user.email)
        if errors:  # o token continua válido: a pessoa só precisa escolher outra senha
            raise AuthError(400, " ".join(errors))
        if verify_password(new_password, user.password_hash):
            raise AuthError(400, "A nova senha deve ser diferente da atual.")
        new_hash = hash_password(new_password)  # antes do consumo: a escrita fica o mais curta possível
        if not await self._consume(model.id, now):
            # Outra requisição consumiu (ou invalidou) o mesmo token entre a leitura e aqui.
            request_limits.record(self.session, request_limits.RESET_CONFIRM_FAILURE, now)
            await self.session.commit()
            raise AuthError(400, INVALID_LINK)
        # Consumo, nova senha, invalidação dos demais tokens e revogação das sessões: mesma transação
        # (o commit é feito por quem chama; qualquer erro desfaz tudo, inclusive o consumo).
        user.password_hash = new_hash
        await self._invalidate_open_tokens(user.id, now)
        profile = await self._profile(user.id)
        if profile:
            profile.must_change_password = False
        await self.revoke_all(user.id, "SENHA_REDEFINIDA")
        await self._publish(EventType.PASSWORD_RESET_COMPLETED, user.id,
                            "Senha redefinida pelo link de recuperação.")


async def send_reset_mail(mail: ResetMail, backend=None) -> bool:
    """Tarefa em segundo plano: envia; se falhar, invalida o token e registra só o motivo."""
    try:
        await deliver(mail.message, backend)
        return True
    except MailDeliveryError as error:
        logger.warning("Recuperação de senha: e-mail não enviado (%s); o link foi invalidado.", error)
        async with AsyncSessionLocal() as session:
            await session.execute(update(PasswordResetTokenModel)
                                  .where(PasswordResetTokenModel.id == mail.token_id)
                                  .values(invalidated_at=datetime.now()))
            await session.commit()
        return False
