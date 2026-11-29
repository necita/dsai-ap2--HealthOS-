"""Sessões, limite de tentativas, proteções da administração e contas de demonstração
(SPEC autenticação: CA-AC-07, 08, 09, 19, 24 e "Restrições de publicação"). Banco em memória."""
from datetime import datetime, timedelta
import uuid

import pytest
from sqlalchemy import select

from app.application.services.access_context import AccessContext
from app.infrastructure.persistence.models.auth_model import AuthSessionModel
from app.infrastructure.persistence.models.patient_model import PatientModel
from app.infrastructure.persistence.models.professional_model import ProfessionalModel
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.security.auth_service import AccountService, AuthError, AuthService
from app.infrastructure.seed.access_catalog import ensure_access_catalog, ensure_demo_accounts

PASSWORD = "Senha-Integracao-2026"
T0 = datetime(2026, 11, 26, 9, 0)


class Clock:
    def __init__(self, now=T0):
        self.now = now

    def __call__(self):
        return self.now


ADMIN_PERMISSIONS = frozenset({"user:write", "role:assign", "system:admin"})


def system_actor() -> AccessContext:
    return AccessContext(user_id=uuid.uuid4(), session_id=uuid.uuid4(), full_name="Ator", email="ator@x.example",
                         role="ADMIN_SISTEMA", permissions=ADMIN_PERMISSIONS)


async def create(session, role="ADMINISTRATIVO", *, actor=None, is_demo=False, **links):
    view = await AccountService(session).create(
        actor or system_actor(), full_name=f"Conta {role}", email=f"{uuid.uuid4().hex[:8]}@healthos.example",
        cpf=f"{uuid.uuid4().int % 10 ** 11:011d}", password=PASSWORD, phone=None, role=role, is_demo=is_demo,
        **links)
    await session.commit()
    return view


def actor_for(view) -> AccessContext:
    return AccessContext(user_id=view.id, session_id=uuid.uuid4(), full_name=view.full_name, email=view.email,
                         role=view.role, permissions=ADMIN_PERMISSIONS)


@pytest.fixture
async def session(db_session):
    await ensure_access_catalog(db_session)
    await db_session.commit()
    return db_session


async def test_session_expires_after_idle_time_and_after_eight_hours(session):
    account = await create(session, sector="ADMINISTRACAO")
    clock = Clock()
    token, _ = await AuthService(session, clock).login(account.email, PASSWORD, "10.0.0.1", "pytest")
    await session.commit()

    clock.now = T0 + timedelta(minutes=29)
    assert await AuthService(session, clock).authenticate(token) is not None
    clock.now = T0 + timedelta(minutes=29 + 31)  # 31 min sem uso desde o último acesso
    assert await AuthService(session, clock).authenticate(token) is None
    stored = await session.scalar(select(AuthSessionModel).where(AuthSessionModel.user_id == account.id))
    assert stored.revoked_reason == "EXPIRADA_INATIVIDADE"

    # Uso contínuo não passa das 8 h totais.
    clock.now = T0
    token, _ = await AuthService(session, clock).login(account.email, PASSWORD, "10.0.0.1", "pytest")
    await session.commit()
    for minutes in range(20, 8 * 60, 20):
        clock.now = T0 + timedelta(minutes=minutes)
        assert await AuthService(session, clock).authenticate(token) is not None, minutes
        await session.commit()
    clock.now = T0 + timedelta(hours=8)
    assert await AuthService(session, clock).authenticate(token) is None


async def test_deactivation_revokes_sessions(session):
    account = await create(session, sector="ADMINISTRACAO")
    token, _ = await AuthService(session).login(account.email, PASSWORD, "10.0.0.2", None)
    await session.commit()
    await AccountService(session).deactivate(system_actor(), account.id)
    await session.commit()
    assert await AuthService(session).authenticate(token) is None
    with pytest.raises(AuthError) as denied:
        await AuthService(session).login(account.email, PASSWORD, "10.0.0.2", None)
    assert denied.value.status == 401


async def test_ip_is_blocked_after_twenty_failures(session):
    clock = Clock()
    for n in range(20):
        with pytest.raises(AuthError):
            await AuthService(session, clock).login(f"x{n}@healthos.example", "errada", "203.0.113.9", None)
    account = await create(session, sector="ADMINISTRACAO")
    with pytest.raises(AuthError) as blocked:
        await AuthService(session, clock).login(account.email, PASSWORD, "203.0.113.9", None)
    assert blocked.value.status == 429
    # Outro IP não é afetado; depois de 15 min o IP volta a entrar.
    await AuthService(session, clock).login(account.email, PASSWORD, "203.0.113.10", None)
    clock.now = T0 + timedelta(minutes=16)
    await AuthService(session, clock).login(account.email, PASSWORD, "203.0.113.9", None)


async def test_privilege_protections(session):
    first = await create(session, "ADMIN_SISTEMA")
    second = await create(session, "ADMIN_SISTEMA")
    service = AccountService(session)
    with pytest.raises(AuthError) as own_role:
        await service.assign_role(actor_for(second), second.id, "MEDICO")
    assert own_role.value.status == 403
    with pytest.raises(AuthError) as own_account:
        await service.deactivate(actor_for(second), second.id)
    assert own_account.value.status == 403

    await service.deactivate(actor_for(second), first.id)  # ainda resta um administrador ativo
    await session.commit()
    with pytest.raises(AuthError) as last_admin:
        await service.deactivate(system_actor(), second.id)
    assert last_admin.value.status == 409
    with pytest.raises(AuthError) as demote_last:
        await service.assign_role(system_actor(), second.id, "ADMINISTRATIVO", sector="ADMINISTRACAO")
    assert demote_last.value.status == 409

    demo = await create(session, "ADMINISTRATIVO", is_demo=True, sector="ADMINISTRACAO")
    with pytest.raises(AuthError) as promote_demo:
        await service.assign_role(actor_for(second), demo.id, "ADMIN_SISTEMA")
    assert promote_demo.value.status == 403


async def test_only_system_admin_authority_creates_or_changes_administrators(session):
    # Perfil hipotético com user:write e role:assign, mas sem system:admin.
    manager = AccessContext(user_id=uuid.uuid4(), session_id=uuid.uuid4(), full_name="Gestor",
                            email="gestor@x.example", role="ADMINISTRATIVO",
                            permissions=frozenset({"user:write", "role:assign"}))
    with pytest.raises(AuthError) as create_admin:
        await create(session, "ADMIN_SISTEMA", actor=manager)
    assert create_admin.value.status == 403
    account = await create(session, sector="ADMINISTRACAO", actor=manager)  # perfis comuns continuam
    service = AccountService(session)
    with pytest.raises(AuthError) as promote:
        await service.assign_role(manager, account.id, "ADMIN_SISTEMA")
    assert promote.value.status == 403
    admin = await create(session, "ADMIN_SISTEMA")
    await create(session, "ADMIN_SISTEMA")  # não é o último: o 403 vem da autoridade, não do 409
    with pytest.raises(AuthError) as demote:
        await service.assign_role(manager, admin.id, "LABORATORIO")
    assert demote.value.status == 403
    assert (await service.view(await service._get(account.id))).role == "ADMINISTRATIVO"
    await service.assign_role(system_actor(), account.id, "ADMIN_SISTEMA")  # com system:admin, permitido


async def test_role_change_revokes_the_target_sessions(session):
    admin = await create(session, "ADMIN_SISTEMA")
    account = await create(session, sector="ADMINISTRACAO")
    token, _ = await AuthService(session).login(account.email, PASSWORD, "10.0.0.3", None)
    await session.commit()
    await AccountService(session).assign_role(actor_for(admin), account.id, "LABORATORIO")
    await session.commit()
    assert await AuthService(session).authenticate(token) is None


async def test_demo_accounts_need_the_environment_password(session):
    assert await ensure_demo_accounts(session, None, None) == {}
    assert await ensure_demo_accounts(session, "1234567890", None) == {}  # recusada pela política
    assert await session.scalar(select(UserModel).where(UserModel.email.like("%.demo@healthos.example"))) is None

    report = await ensure_demo_accounts(session, "Demo-Integracao-2026", "Admin-Integracao-2026")
    await session.commit()
    # Sem profissionais e pacientes fictícios no banco, as contas que exigem vínculo não são criadas.
    # A Farmácia também exige o farmacêutico: antes ela era criada sem vínculo e não conseguia dispensar
    # (provável origem da divergência observada na produção).
    assert report["MEDICO"] == report["PROFISSIONAL_SAUDE"] == report["ENFERMAGEM"] == report["PACIENTE"] == "sem vínculo"
    assert report["FARMACIA"] == "sem vínculo"
    assert report["LABORATORIO"] == report["ADMINISTRATIVO"] == report["ADMIN_SISTEMA"] == "criada"

    for kind, registry in (("MEDICO", "CRM-DEMO 1"), ("PSICOLOGO", "CRP-DEMO 1"), ("ENFERMEIRO", "COREN-DEMO 1"),
                           ("FARMACEUTICO", "CRF-DEMO 1")):
        session.add(ProfessionalModel(full_name=f"Prof {kind}", professional_type=kind, registry_number=registry,
                                      status="ATIVO"))
    session.add(PatientModel(full_name="Paciente Demo", birth_date=datetime(1980, 1, 1).date(), cpf="52998224725",
                             gender="Outro"))
    await session.flush()
    report = await ensure_demo_accounts(session, "Demo-Integracao-2026", "Admin-Integracao-2026")
    await session.commit()
    assert report["MEDICO"] == report["PROFISSIONAL_SAUDE"] == report["PACIENTE"] == report["FARMACIA"] == "criada"
    assert report["ADMIN_SISTEMA"] == "existente"  # idempotente

    _, context = await AuthService(session).login("profissional.demo@healthos.example", "Demo-Integracao-2026",
                                                  "10.0.0.4", None)
    assert context.role == "PROFISSIONAL_SAUDE" and context.is_demo and context.professional_id is not None
    report = await ensure_demo_accounts(session, "Demo-Nova-Senha-2026", None)  # senha do ambiente trocada
    await session.commit()
    assert report["PROFISSIONAL_SAUDE"] == "senha atualizada"
    with pytest.raises(AuthError):
        await AuthService(session).login("profissional.demo@healthos.example", "Demo-Integracao-2026", "10.0.0.4", None)


async def test_legacy_plaintext_password_is_refused_and_left_untouched(session):
    session.add(UserModel(email="legado@healthos.example", password_hash="senha-antiga", full_name="Conta Legada",
                          cpf="39053344705", is_active=True))
    await session.commit()
    with pytest.raises(AuthError) as refused:
        await AuthService(session).login("legado@healthos.example", "senha-antiga", "10.0.0.5", None)
    assert refused.value.status == 401
    # Sem migração automática: o valor gravado não é alterado (decisão de 2026-11-25).
    stored = await session.scalar(select(UserModel.password_hash).where(UserModel.email == "legado@healthos.example"))
    assert stored == "senha-antiga"
