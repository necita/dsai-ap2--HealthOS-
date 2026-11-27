"""Cadastro público de Paciente ou Médico, com aprovação do administrador (SPEC 2026-11-27).

- A conta nasce inativa, sem perfil e sem vínculo. Nenhuma permissão é concedida no cadastro.
- Só PACIENTE e MEDICO podem ser pedidos; o perfil efetivo só é atribuído na aprovação, pelo
  `AccountService.assign_role` (que já impede promover a ADMIN_SISTEMA e confere o vínculo).
- E-mail ou CPF já cadastrado: a resposta é a mesma do caso normal (não revela contas existentes).
- Só e-mails de domínios reservados para testes (ambiente de demonstração com dados fictícios).
"""
from dataclasses import dataclass
from datetime import datetime
import re
from typing import Optional
import uuid

from sqlalchemy import func, select

from app.application.services.access_context import AccessContext
from app.domain.entities.professional import ProfessionalType
from app.domain.entities.user import User
from app.domain.events import EventType
from app.infrastructure.mail import is_test_address
from app.infrastructure.persistence.models.auth_model import AccountRequestModel
from app.infrastructure.persistence.models.professional_model import ProfessionalModel
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.security import request_limits
from app.infrastructure.security.auth_service import (
    AccountService, AuthError, _Base, keyed_digest, normalize_email,
)
from app.infrastructure.security.passwords import hash_password, password_policy_errors
from app.infrastructure.seed.fake_data import is_valid_cpf
from config.settings import settings

SIGNUP_ROLES = {"PACIENTE": "Paciente", "MEDICO": "Médico"}
PENDING, APPROVED, REJECTED = "PENDENTE", "APROVADA", "RECUSADA"
SIGNUP_RECEIVED = ("Solicitação recebida. Se os dados estiverem corretos, a conta aguarda a aprovação "
                   "de um administrador.")
SIGNUP_DISABLED = "Cadastro indisponível neste ambiente."
# Registro profissional do médico: exatamente "CRM-<UF> <número>" (UF em maiúsculas, um espaço, só
# dígitos), sem nada antes nem depois. Usado com `fullmatch` (o "$" aceitaria uma quebra de linha final).
UFS = ("AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE",
       "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO")
CRM_PATTERN = re.compile(r"CRM-(" + "|".join(UFS) + r") [0-9]{1,10}")


def is_valid_crm(registry: Optional[str]) -> bool:
    return CRM_PATTERN.fullmatch(registry or "") is not None


def normalize_digits(value: Optional[str]) -> str:
    return re.sub(r"\D", "", value or "")


@dataclass(frozen=True)
class AccountRequestView:
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    requested_role: str
    status: str
    created_at: datetime


class RegistrationService(_Base):

    async def request_account(self, *, full_name: str, email: str, cpf: str, phone: str, account_type: str,
                              password: str, password_confirmation: str, fictitious_data: bool,
                              website: str = "") -> None:
        """Registra a solicitação. Devolve sem erro também quando o e-mail ou o CPF já existem."""
        if not settings.PUBLIC_SIGNUP_ENABLED:
            raise AuthError(403, SIGNUP_DISABLED)
        if account_type not in SIGNUP_ROLES:
            raise AuthError(400, "Tipo de cadastro não permitido: escolha Paciente ou Médico.")
        if not fictitious_data:
            raise AuthError(400, "Confirme que todos os dados informados são fictícios.")
        email = normalize_email(email)
        cpf, phone = normalize_digits(cpf), normalize_digits(phone)
        full_name = " ".join((full_name or "").split())
        try:
            User(full_name=full_name, email=email, cpf=cpf, password_hash="!", phone=phone)
        except ValueError as exc:
            raise AuthError(400, _field_message(str(exc))) from None
        if not is_test_address(email):
            raise AuthError(400, "Use um e-mail fictício de teste: example.com, example.org, example.net, "
                                 "ou um domínio terminado em .example ou .test.")
        if not is_valid_cpf(cpf):
            raise AuthError(400, "CPF inválido: confira os dígitos verificadores.")
        if len(phone) not in (10, 11) or phone[:2].startswith("0"):
            raise AuthError(400, "Telefone inválido: informe DDD e número (10 ou 11 dígitos).")
        if password != password_confirmation:
            raise AuthError(400, "As senhas não conferem.")
        errors = password_policy_errors(password, email)
        if errors:
            raise AuthError(400, " ".join(errors))

        now = self.clock()
        email_hash = keyed_digest("signup:" + email)
        if await request_limits.over_limit(self.session, request_limits.SIGNUP, now, email_hash):
            raise AuthError(429, "Muitas solicitações de cadastro. Tente novamente mais tarde.")
        request_limits.record(self.session, request_limits.SIGNUP, now, email_hash)
        password_hash = hash_password(password)  # sempre: o tempo de resposta não revela duplicidade
        failure_entity = uuid.uuid5(uuid.NAMESPACE_URL, f"healthos/signup/{email_hash}")
        if website.strip():  # campo-armadilha invisível: só robôs preenchem
            await self._publish(EventType.ACCOUNT_REQUESTED, failure_entity, "Cadastro público descartado.",
                                {"tipo": account_type, "resultado": "descartado"})
            return
        duplicate = await self.session.scalar(select(UserModel.id).where(
            (func.lower(UserModel.email) == email) | (UserModel.cpf == cpf)).limit(1))
        if duplicate is not None:
            await self._publish(EventType.ACCOUNT_REQUESTED, failure_entity,
                                "Cadastro público não criado: dados já cadastrados.",
                                {"tipo": account_type, "resultado": "duplicado"})
            return
        user = UserModel(email=email, password_hash=password_hash, full_name=full_name, cpf=cpf,
                         phone=phone, is_active=False)
        self.session.add(user)
        await self.session.flush()
        self.session.add(AccountRequestModel(user_id=user.id, requested_role=account_type, status=PENDING,
                                             created_at=now))
        await self.session.flush()
        await self._publish(EventType.ACCOUNT_REQUESTED, user.id,
                            f"Cadastro público solicitado ({SIGNUP_ROLES[account_type]}), aguardando aprovação.",
                            {"tipo": account_type, "resultado": "pendente"})

    async def _views(self, status: Optional[str]) -> list[AccountRequestView]:
        query = (select(AccountRequestModel, UserModel).join(UserModel, UserModel.id == AccountRequestModel.user_id)
                 .order_by(AccountRequestModel.created_at))
        if status:
            query = query.where(AccountRequestModel.status == status)
        rows = (await self.session.execute(query)).all()
        return [AccountRequestView(id=r.id, user_id=r.user_id, full_name=u.full_name, email=u.email,
                                   requested_role=r.requested_role, status=r.status, created_at=r.created_at)
                for r, u in rows]

    async def list_requests(self, status: Optional[str] = PENDING) -> list[AccountRequestView]:
        return await self._views(status)

    async def _pending(self, request_id: uuid.UUID) -> AccountRequestModel:
        request = await self.session.get(AccountRequestModel, request_id)
        if request is None:
            raise AuthError(404, "Solicitação não encontrada.")
        if request.status != PENDING:
            raise AuthError(409, "A solicitação já foi decidida.")
        return request

    async def _check_doctor(self, professional_id: Optional[uuid.UUID]) -> None:
        """Médico: profissional ativo do tipo MEDICO, com especialidade, departamento e CRM-UF."""
        professional = await self.session.get(ProfessionalModel, professional_id) if professional_id else None
        if professional is None:
            raise AuthError(400, "A aprovação de médico exige o vínculo com um profissional cadastrado.")
        problems = []
        if professional.professional_type != ProfessionalType.DOCTOR.value:
            problems.append("o profissional não é médico")
        if professional.status != "ATIVO":
            problems.append("o profissional não está ativo")
        if professional.specialty_id is None or professional.department_id is None:
            problems.append("faltam especialidade ou departamento")
        if not is_valid_crm(professional.registry_number):
            problems.append("o registro não está exatamente no formato CRM-UF número (ex.: CRM-PA 12345)")
        if problems:
            raise AuthError(400, "Vínculo profissional inválido: " + "; ".join(problems) + ".")

    async def approve(self, actor: AccessContext, request_id: uuid.UUID, *, patient_id: Optional[uuid.UUID] = None,
                      professional_id: Optional[uuid.UUID] = None) -> AccountRequestView:
        request = await self._pending(request_id)
        role = request.requested_role
        if role not in SIGNUP_ROLES:  # defesa: só os perfis do cadastro público
            raise AuthError(400, "Perfil da solicitação não permitido.")
        if role == "MEDICO":
            await self._check_doctor(professional_id)
        accounts = AccountService(self.session, self.clock)
        await accounts.assign_role(actor, request.user_id, role, professional_id=professional_id,
                                   patient_id=patient_id)
        user = await self.session.get(UserModel, request.user_id)
        user.is_active = True
        request.status, request.decided_at, request.decided_by = APPROVED, self.clock(), actor.user_id
        await self.session.flush()
        await self._publish(EventType.ACCOUNT_APPROVED, request.user_id,
                            f"Cadastro público aprovado ({SIGNUP_ROLES[role]}).", {"tipo": role})
        return AccountRequestView(id=request.id, user_id=user.id, full_name=user.full_name, email=user.email,
                                  requested_role=role, status=request.status, created_at=request.created_at)

    async def reject(self, actor: AccessContext, request_id: uuid.UUID, note: Optional[str] = None) -> None:
        request = await self._pending(request_id)
        request.status, request.decided_at, request.decided_by = REJECTED, self.clock(), actor.user_id
        request.decision_note = (note or "").strip()[:200] or None
        await self.session.flush()
        await self._publish(EventType.ACCOUNT_REJECTED, request.user_id, "Cadastro público recusado.",
                            {"tipo": request.requested_role})


async def pending_request(session, user_id: uuid.UUID) -> bool:
    return await session.scalar(select(AccountRequestModel.id).where(
        AccountRequestModel.user_id == user_id, AccountRequestModel.status == PENDING)) is not None


def _field_message(raw: str) -> str:
    """Mensagem da entidade sem repetir o valor informado (o CPF e o e-mail não voltam na resposta)."""
    if raw.startswith("E-mail inválido"):
        return "E-mail inválido."
    if raw.startswith("CPF inválido"):
        return "CPF inválido: confira os dígitos verificadores."
    return raw
