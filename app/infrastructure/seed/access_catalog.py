"""Catálogo de perfis no banco e contas fictícias de demonstração (ADR-031). Idempotente.

- `ensure_access_catalog`: sincroniza `permissions`, `roles` e `role_permissions` com o catálogo do
  código (fonte da verdade; não há edição pela API).
- `ensure_demo_accounts`: cria uma conta fictícia por perfil só quando DEMO_ACCOUNTS_PASSWORD existe;
  o administrador só com DEMO_ADMIN_PASSWORD. Nenhuma senha fica no repositório.
"""
from datetime import datetime
import logging
from typing import Optional
import uuid

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.permission_catalog import ADMIN_ROLE, PERMISSIONS, ROLES
from app.infrastructure.persistence.models.auth_model import AuthSessionModel, UserAccessProfileModel
from app.infrastructure.persistence.models.patient_model import PatientModel
from app.infrastructure.persistence.models.professional_model import ProfessionalModel
from app.infrastructure.persistence.models.role_models import (
    PermissionModel, RoleModel, role_permissions, user_roles,
)
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.security.passwords import hash_password, password_policy_errors, verify_password

logger = logging.getLogger("healthos.access")
DEMO_DOMAIN = "healthos.example"


async def ensure_access_catalog(session: AsyncSession) -> None:
    existing = {p.code: p for p in (await session.scalars(select(PermissionModel))).all()}
    for code, description in PERMISSIONS.items():
        if code not in existing:
            existing[code] = PermissionModel(code=code, description=description)
            session.add(existing[code])
        elif existing[code].description != description:
            existing[code].description = description
    await session.flush()
    for definition in ROLES.values():
        role = await session.scalar(select(RoleModel).where(RoleModel.name == definition.code))
        if role is None:
            role = RoleModel(name=definition.code, description=definition.label)
            session.add(role)
            await session.flush()
        role.description = definition.label
        await session.execute(delete(role_permissions).where(role_permissions.c.role_id == role.id))
        for code in sorted(definition.permissions):
            await session.execute(insert(role_permissions).values(role_id=role.id,
                                                                  permission_id=existing[code].id))
    await session.flush()


def _cpf(base: int) -> str:
    """CPF fictício com dígitos verificadores válidos, a partir de 9 dígitos de base."""
    digits = [int(d) for d in f"{base:09d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


async def _first_professional(session, types: set[str]) -> Optional[uuid.UUID]:
    linked = select(UserAccessProfileModel.professional_id).where(UserAccessProfileModel.professional_id.is_not(None))
    return await session.scalar(
        select(ProfessionalModel.id).where(ProfessionalModel.professional_type.in_(types),
                                           ProfessionalModel.status == "ATIVO", ProfessionalModel.id.not_in(linked))
        .order_by(ProfessionalModel.full_name, ProfessionalModel.id).limit(1))


async def _first_patient(session) -> Optional[uuid.UUID]:
    linked = select(UserAccessProfileModel.patient_id).where(UserAccessProfileModel.patient_id.is_not(None))
    return await session.scalar(select(PatientModel.id).where(PatientModel.id.not_in(linked))
                                .order_by(PatientModel.full_name, PatientModel.id).limit(1))


# (perfil, apelido do e-mail, nome, base do CPF, tipos de profissional ou None, setor, paciente?)
_DEMO_ACCOUNTS = [
    ("MEDICO", "medico", "Conta Demonstração Médico", 900000101, {"MEDICO"}, None, False),
    ("PROFISSIONAL_SAUDE", "profissional", "Conta Demonstração Profissional de Saúde", 900000102,
     {"PSICOLOGO", "NUTRICIONISTA", "FISIOTERAPEUTA"}, None, False),
    ("ENFERMAGEM", "enfermagem", "Conta Demonstração Enfermagem", 900000103, {"ENFERMEIRO"}, "ENFERMAGEM", False),
    ("LABORATORIO", "laboratorio", "Conta Demonstração Laboratório", 900000104, None, "LABORATORIO", False),
    ("FARMACIA", "farmacia", "Conta Demonstração Farmácia", 900000105, None, "FARMACIA", False),
    ("ADMINISTRATIVO", "administrativo", "Conta Demonstração Administrativo", 900000106, None, "ADMINISTRACAO",
     False),
    ("PACIENTE", "paciente", "Conta Demonstração Paciente", 900000107, None, None, True),
]
_DEMO_ADMIN = (ADMIN_ROLE, "admin", "Conta Demonstração Administrador", 900000108, None, None, False)


async def _ensure_account(session, password: str, role: str, alias: str, name: str, cpf_base: int,
                          professional_types, sector, wants_patient) -> str:
    email = f"{alias}.demo@{DEMO_DOMAIN}"
    user = await session.scalar(select(UserModel).where(func.lower(UserModel.email) == email))
    if user is not None:
        profile = await session.get(UserAccessProfileModel, user.id)
        if profile is None or not profile.is_demo:
            logger.warning("Conta %s existe e não é de demonstração; mantida sem alteração.", email)
            return "ignorada"
        if not verify_password(password, user.password_hash):  # senha do ambiente trocada
            user.password_hash = hash_password(password)
            await session.execute(AuthSessionModel.__table__.update()
                                  .where(AuthSessionModel.user_id == user.id, AuthSessionModel.revoked_at.is_(None))
                                  .values(revoked_at=datetime.now(), revoked_reason="SENHA_DEMO_ATUALIZADA"))
            return "senha atualizada"
        return "existente"

    professional_id = await _first_professional(session, professional_types) if professional_types else None
    patient_id = await _first_patient(session) if wants_patient else None
    if (professional_types and professional_id is None and role != "FARMACIA") or (wants_patient and patient_id is None):
        logger.warning("Conta de demonstração %s não criada: falta profissional ou paciente fictício.", email)
        return "sem vínculo"
    if role == "FARMACIA":
        professional_id = await _first_professional(session, {"FARMACEUTICO"})
    role_id = await session.scalar(select(RoleModel.id).where(RoleModel.name == role))
    user = UserModel(email=email, password_hash=hash_password(password), full_name=name, cpf=_cpf(cpf_base),
                     phone=None, is_active=True)
    session.add(user)
    await session.flush()
    session.add(UserAccessProfileModel(user_id=user.id, professional_id=professional_id, patient_id=patient_id,
                                       sector=sector, is_demo=True))
    await session.execute(insert(user_roles).values(user_id=user.id, role_id=role_id))
    await session.flush()
    return "criada"


async def ensure_demo_accounts(session: AsyncSession, accounts_password: Optional[str],
                               admin_password: Optional[str]) -> dict[str, str]:
    report: dict[str, str] = {}
    for password, accounts in ((accounts_password, _DEMO_ACCOUNTS), (admin_password, [_DEMO_ADMIN])):
        if not password:
            continue
        errors = password_policy_errors(password)
        if errors:
            logger.error("Senha de demonstração recusada pela política (%s); contas não criadas.", " ".join(errors))
            continue
        for account in accounts:
            report[account[0]] = await _ensure_account(session, password, *account)
    return report
