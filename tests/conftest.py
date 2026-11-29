"""Fixtures compartilhadas pelos testes.

O banco é configurado ANTES de importar a aplicação, porque config.settings e o
engine global são criados no momento do import. Assim os testes nunca tocam no
app.db usado na demonstração.

Autenticação (ADR-031): a API exige sessão. O cliente padrão entra com o perfil TESTE_INTEGRAL,
que existe só aqui (todas as permissões, sem regra de vínculo) para os testes de regra de negócio
herdados. Os testes de controle de acesso usam os perfis reais do catálogo (`client_as`).
"""
import itertools
import os
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TEST_DB_DIR = tempfile.mkdtemp(prefix="healthos-tests-")
TEST_DB_PATH = Path(_TEST_DB_DIR, "api.db")
os.environ["DATABASE_URL"] = "sqlite:///" + TEST_DB_PATH.as_posix()
os.environ.setdefault("SECRET_KEY", "test-only-secret")
# Sem avaliação periódica nos testes: os alertas são avaliados explicitamente.
os.environ["ALERT_EVALUATION_INTERVAL_MINUTES"] = "0"
# Administrador fictício criado na inicialização (valor só dos testes).
TEST_ADMIN_EMAIL = "admin.demo@healthos.example"
TEST_ADMIN_PASSWORD = "Admin-Testes-2026"
os.environ["DEMO_ADMIN_PASSWORD"] = TEST_ADMIN_PASSWORD
os.environ.pop("DEMO_ACCOUNTS_PASSWORD", None)
# Os testes herdados escrevem com contas de demonstração; o modo somente leitura é ligado nos
# próprios testes (tests/api/test_demo_read_only.py).
os.environ["DEMO_READ_ONLY"] = "False"

import pytest
from sqlalchemy import create_engine, insert, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.services import permission_catalog as _catalog

TEST_ROLE = "TESTE_INTEGRAL"
_catalog.ROLES[TEST_ROLE] = _catalog.RoleDefinition(
    TEST_ROLE, "Perfil integral (só testes automatizados)", frozenset(_catalog.PERMISSIONS),
    clinical=True, link_rule="any")
# Auditor sem conteúdo clínico (só testes): nenhum perfil real lê a auditoria sem acesso clínico hoje,
# mas a generalização dos eventos continua no código (audit_redaction) e precisa de cobertura.
AUDITOR_ROLE = "TESTE_AUDITOR"
_catalog.ROLES[AUDITOR_ROLE] = _catalog.RoleDefinition(
    AUDITOR_ROLE, "Auditor sem conteúdo clínico (só testes)", frozenset({"audit:read", "report:read"}))

from app.infrastructure.persistence.models.user_model import Base
import main  # noqa: F401 - registra todos os modelos no metadata
from app.infrastructure.persistence.models.auth_model import UserAccessProfileModel
from app.infrastructure.persistence.models.role_models import RoleModel, user_roles
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.security.passwords import hash_password

CSRF = {"X-HealthOS-Request": "1"}
TEST_PASSWORD = "Senha-Testes-2026"
_PASSWORD_HASH = hash_password(TEST_PASSWORD)
_cpf_counter = itertools.count(1)


@pytest.fixture
async def db_session():
    """Sessão em um banco SQLite em memória, recriado a cada teste."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


def _fake_cpf() -> str:
    """CPF fictício com dígitos verificadores válidos (prefixo 8, fora do seed)."""
    digits = [int(d) for d in f"8{next(_cpf_counter):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


def make_account(role: str = TEST_ROLE, *, professional_id=None, patient_id=None, sector=None,
                 is_demo: bool = True, password_hash: str = _PASSWORD_HASH, active: bool = True) -> str:
    """Cria uma conta direto no banco descartável dos testes e devolve o e-mail."""
    as_uuid = lambda value: uuid.UUID(str(value)) if value is not None else None
    professional_id, patient_id = as_uuid(professional_id), as_uuid(patient_id)
    email = f"teste-{uuid.uuid4().hex[:10]}@healthos.example"
    engine = create_engine("sqlite:///" + TEST_DB_PATH.as_posix())
    with engine.begin() as conn:
        user_id = uuid.uuid4()
        conn.execute(insert(UserModel.__table__).values(
            id=user_id, email=email, password_hash=password_hash, full_name=f"Conta de teste {role}",
            cpf=_fake_cpf(), is_active=active))
        role_id = conn.scalar(select(RoleModel.__table__.c.id).where(RoleModel.__table__.c.name == role))
        assert role_id is not None, f"perfil {role} não sincronizado"
        conn.execute(insert(user_roles).values(user_id=user_id, role_id=role_id))
        conn.execute(insert(UserAccessProfileModel.__table__).values(
            user_id=user_id, professional_id=professional_id, patient_id=patient_id, sector=sector,
            is_demo=is_demo, must_change_password=False))
    engine.dispose()
    return email


def enable_login(email: str, role: str = TEST_ROLE) -> str:
    """Só nos testes: dá senha e perfil a uma conta já existente no banco descartável (ex.: o
    "Médico da Demonstração", dono da agenda legada, que em produção não faz login)."""
    engine = create_engine("sqlite:///" + TEST_DB_PATH.as_posix())
    users = UserModel.__table__
    with engine.begin() as conn:
        user_id = conn.scalar(select(users.c.id).where(users.c.email == email))
        assert user_id is not None, email
        conn.execute(users.update().where(users.c.id == user_id).values(password_hash=_PASSWORD_HASH))
        role_id = conn.scalar(select(RoleModel.__table__.c.id).where(RoleModel.__table__.c.name == role))
        conn.execute(user_roles.delete().where(user_roles.c.user_id == user_id))
        conn.execute(insert(user_roles).values(user_id=user_id, role_id=role_id))
        profiles = UserAccessProfileModel.__table__
        if conn.scalar(select(profiles.c.user_id).where(profiles.c.user_id == user_id)) is None:
            conn.execute(insert(profiles).values(user_id=user_id, is_demo=True, must_change_password=False))
    engine.dispose()
    return email


def login(test_client, email: str, password: str = TEST_PASSWORD):
    test_client.headers.update(CSRF)
    response = test_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return test_client


def new_client():
    from fastapi.testclient import TestClient
    test_client = TestClient(main.app)
    test_client.headers.update(CSRF)
    return test_client


@pytest.fixture(scope="session")
def client():
    """Cliente HTTP da aplicação completa, autenticado com o perfil TESTE_INTEGRAL."""
    from fastapi.testclient import TestClient

    with TestClient(main.app) as test_client:
        login(test_client, make_account())
        yield test_client


@pytest.fixture(scope="session")
def client_as(client):
    """Fábrica de clientes autenticados: perfil e vínculos. Reaproveita a conta por combinação."""
    cache = {}

    def factory(role: str = TEST_ROLE, *, professional_id=None, patient_id=None, sector=None, is_demo: bool = True):
        key = (role, str(professional_id), str(patient_id), sector, is_demo)
        if key not in cache:
            email = make_account(role, professional_id=professional_id, patient_id=patient_id, sector=sector,
                                 is_demo=is_demo)
            cache[key] = login(new_client(), email)
        return cache[key]
    return factory


@pytest.fixture(scope="session")
def login_existing(client):
    """Cliente autenticado como uma conta já existente, habilitada só no banco dos testes."""
    return lambda email, role=TEST_ROLE: login(new_client(), enable_login(email, role))


@pytest.fixture(scope="session")
def admin_client(client):
    return login(new_client(), TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD)


@pytest.fixture
def fake_cpf():
    return _fake_cpf


@pytest.fixture
def accounts():
    """Utilitários de contas para os testes de autenticação."""
    from types import SimpleNamespace
    return SimpleNamespace(make=make_account, password=TEST_PASSWORD, admin_email=TEST_ADMIN_EMAIL,
                           admin_password=TEST_ADMIN_PASSWORD, new_client=new_client, login=login)


@pytest.fixture
def db_rows():
    """Leitura direta do banco descartável dos testes (para conferir o que foi gravado)."""
    from sqlalchemy import text

    def query(sql: str, **params):
        engine = create_engine("sqlite:///" + TEST_DB_PATH.as_posix())
        with engine.connect() as conn:
            rows = conn.execute(text(sql), params).all()
        engine.dispose()
        return rows
    return query


@pytest.fixture
def anonymous(client):
    """Cliente sem sessão (com o cabeçalho próprio, para isolar o teste de autenticação)."""
    return new_client()
