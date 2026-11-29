"""Cadastro público e aprovação administrativa (SPEC 2026-11-27). Só dados fictícios.

Banco descartável dos testes; e-mails em domínios reservados (.test/.example) e CPFs gerados com
dígitos verificadores válidos e prefixo 6 (fora do seed, do conftest e dos demais testes).
"""
import itertools
from types import SimpleNamespace
import uuid

from sqlalchemy import create_engine, text
import pytest

from app.infrastructure.security import request_limits
from app.infrastructure.security.auth_service import PENDING_APPROVAL_MESSAGE
from app.infrastructure.security.registration_service import SIGNUP_DISABLED, SIGNUP_RECEIVED
from app.presentation.api.security import DEMO_READ_ONLY_DETAIL, production_config_problems
from config.settings import settings

API = "/api/v1"
REGISTER = f"{API}/auth/register"
LOGIN = f"{API}/auth/login"
PASSWORD = "Cadastro-Ficticio-2026"
_cpf_counter = itertools.count(1)


def fictitious_cpf() -> str:
    digits = [int(d) for d in f"6{next(_cpf_counter):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


def form(**changes) -> dict:
    data = {"full_name": "Pessoa Fictícia de Teste", "email": f"pessoa-{uuid.uuid4().hex[:8]}@clinica.test",
            "cpf": fictitious_cpf(), "phone": "(91) 98888-7777", "account_type": "PACIENTE",
            "password": PASSWORD, "password_confirmation": PASSWORD, "fictitious_data": True}
    return {**data, **changes}


def _sql(statement: str, **params):
    """Banco descartável dos testes (o mesmo da aplicação: DATABASE_URL definida no conftest)."""
    assert settings.DATABASE_URL.startswith("sqlite:///") and "healthos-tests-" in settings.DATABASE_URL
    engine = create_engine(settings.DATABASE_URL)
    with engine.begin() as conn:
        rows = conn.execute(text(statement), params).all() if statement.lstrip().upper().startswith("SELECT") \
            else conn.execute(text(statement), params)
    engine.dispose()
    return rows


def request_of(email: str):
    rows = _sql("SELECT r.id, r.status, r.requested_role, u.is_active, u.password_hash FROM account_requests r "
                "JOIN users u ON u.id = r.user_id WHERE u.email = :email", email=email.lower())
    return rows[0] if rows else None


@pytest.fixture
def signup(client, monkeypatch):  # `client` garante a inicialização (tabelas criadas)
    monkeypatch.setattr(settings, "PUBLIC_SIGNUP_ENABLED", True)
    _sql("DELETE FROM auth_request_events")  # limites zerados a cada teste (banco descartável)


@pytest.fixture
def operational_admin(accounts):
    """Administrador operacional (não é de demonstração): só ele aprova no ambiente local."""
    return accounts.login(accounts.new_client(), accounts.make("ADMIN_SISTEMA", is_demo=False))


@pytest.fixture
def links(client):
    def patient():
        response = client.post(f"{API}/admin/patients/", json={
            "full_name": "Paciente Fictício do Cadastro", "cpf": fictitious_cpf(), "birth_date": "1990-03-03",
            "gender": "Outro"})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def doctor(registry=None, *, with_catalog=True, kind="MEDICO"):
        body = {"full_name": "Dr(a). Fictício do Cadastro", "professional_type": kind,
                "registry_number": registry or f"CRM-PA {uuid.uuid4().int % 10**9}"}
        if with_catalog:
            tag = uuid.uuid4().hex[:6]
            body["department_id"] = client.post(f"{API}/departments", json={"name": f"Departamento {tag}"}).json()["id"]
            body["specialty_id"] = client.post(f"{API}/specialties", json={"name": f"Especialidade {tag}"}).json()["id"]
        response = client.post(f"{API}/professionals", json=body)
        assert response.status_code == 201, response.text
        return response.json()["id"]
    return SimpleNamespace(patient=patient, doctor=doctor)


def _pending_id(admin, email):
    listed = admin.get(f"{API}/admin/account-requests/").json()
    return next(item["id"] for item in listed if item["email"] == email.lower())


# --- solicitação -----------------------------------------------------------------------------

@pytest.mark.parametrize("account_type", ["PACIENTE", "MEDICO"])
def test_valid_signup_creates_a_pending_account_without_permissions(signup, anonymous, account_type, db_rows):
    data = form(account_type=account_type)
    response = anonymous.post(REGISTER, json=data)
    assert response.status_code == 202 and response.json()["detail"] == SIGNUP_RECEIVED
    request_id, status, role, active, password_hash = request_of(data["email"])
    assert (status, role, active) == ("PENDENTE", account_type, 0)
    assert password_hash.startswith("scrypt$") and PASSWORD not in password_hash
    user_id = db_rows("SELECT id FROM users WHERE email = :e", e=data["email"])[0][0]
    assert db_rows("SELECT count(*) FROM user_roles WHERE user_id = :u", u=user_id)[0][0] == 0
    assert db_rows("SELECT count(*) FROM user_access_profiles WHERE user_id = :u", u=user_id)[0][0] == 0


@pytest.mark.parametrize("account_type", ["ADMIN_SISTEMA", "ADMINISTRATIVO", "FARMACIA", "TESTE_INTEGRAL", "admin"])
def test_only_patient_or_doctor_can_be_requested(signup, anonymous, account_type):
    data = form(account_type=account_type)
    assert anonymous.post(REGISTER, json=data).status_code == 422
    assert request_of(data["email"]) is None


@pytest.mark.parametrize("extra", [{"role": "ADMIN_SISTEMA"}, {"permissions": ["system:admin"]}, {"is_demo": True},
                                   {"professional_id": str(uuid.uuid4())}, {"is_active": True}])
def test_privileged_fields_are_refused(signup, anonymous, extra):
    data = form(**extra)
    assert anonymous.post(REGISTER, json=data).status_code == 422
    assert request_of(data["email"]) is None


@pytest.mark.parametrize("changes, message", [
    ({"cpf": "123.456.789-00"}, "CPF inválido"),
    ({"cpf": "111.111.111-11"}, "CPF inválido"),
    ({"email": "sem-arroba.test"}, "E-mail inválido"),
    ({"email": "pessoa@gmail.com"}, "e-mail fictício de teste"),
    ({"email": "pessoa@hospital.com.br"}, "e-mail fictício de teste"),
    ({"phone": "1234"}, "Telefone inválido"),
    ({"phone": "(01) 98888-7777"}, "Telefone inválido"),
    ({"password_confirmation": "Outra-Senha-Ficticia-1"}, "As senhas não conferem"),
    ({"password": "curta", "password_confirmation": "curta"}, "pelo menos"),
    ({"password": "senha12345", "password_confirmation": "senha12345"}, "muito comum"),
    ({"fictitious_data": False}, "dados informados são fictícios"),
])
def test_invalid_signup_is_refused_without_creating_anything(signup, anonymous, changes, message):
    data = form(**changes)
    response = anonymous.post(REGISTER, json=data)
    assert response.status_code == 400 and message in response.json()["detail"], response.text
    assert request_of(data["email"]) is None
    assert data["cpf"] not in response.text  # a resposta não repete o CPF


@pytest.mark.parametrize("field", ["email", "cpf"])
def test_duplicates_get_the_same_answer_and_create_nothing(signup, anonymous, field, db_rows):
    first = form()
    assert anonymous.post(REGISTER, json=first).status_code == 202
    again = form(**{field: first[field].upper() if field == "email" else first[field]})
    response = anonymous.post(REGISTER, json=again)
    assert response.status_code == 202 and response.json()["detail"] == SIGNUP_RECEIVED
    total = db_rows("SELECT count(*) FROM users WHERE email = :e OR cpf = :c", e=again["email"].lower(),
                    c=again["cpf"])[0][0]
    assert total == 1


def test_existing_accounts_are_not_revealed(signup, anonymous, accounts):
    """E-mail de uma conta que já existe (inclusive de demonstração): mesma resposta, nada muda."""
    existing = accounts.make()
    response = anonymous.post(REGISTER, json=form(email=existing))
    assert response.status_code == 202 and response.json()["detail"] == SIGNUP_RECEIVED


def test_honeypot_submission_is_silently_discarded(signup, anonymous):
    data = form(website="https://spam.example")
    response = anonymous.post(REGISTER, json=data)
    assert response.status_code == 202 and response.json()["detail"] == SIGNUP_RECEIVED
    assert request_of(data["email"]) is None


def test_signup_disabled_is_blocked_by_the_backend(anonymous, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_SIGNUP_ENABLED", False)
    data = form()
    response = anonymous.post(REGISTER, json=data)
    assert response.status_code == 403 and response.json()["detail"] == SIGNUP_DISABLED
    assert request_of(data["email"]) is None
    assert anonymous.get(f"{API}/auth/features").json()["signup_enabled"] is False


def test_default_is_disabled():
    from config.settings import Settings
    assert Settings.model_fields["PUBLIC_SIGNUP_ENABLED"].default is False
    assert Settings.model_fields["MAIL_PROVIDER"].default == "disabled"


def test_production_configuration_rules():
    """Produção: sem modo de demonstração e sem dados criados no startup; o cadastro público é uma
    decisão independente (desligado por padrão); o e-mail só pode ser o sandbox ou nenhum."""
    base = dict(SECRET_KEY="k" * 8 + uuid.uuid4().hex * 2, ALLOWED_ORIGINS="https://healthos-ap2.example",
                COOKIE_SECURE="true", PUBLIC_SIGNUP_ENABLED=False, DEMO_READ_ONLY=False, SEED_DEMO_DATA=False,
                MAIL_PROVIDER="disabled")
    ok = lambda **c: production_config_problems(SimpleNamespace(**{**base, **c}), None)
    assert ok() == []
    assert ok(PUBLIC_SIGNUP_ENABLED=True) == []
    assert any("DEMO_READ_ONLY" in p for p in ok(DEMO_READ_ONLY=True))
    assert any("SEED_DEMO_DATA" in p for p in ok(SEED_DEMO_DATA=True))
    assert any("memory" in p for p in ok(MAIL_PROVIDER="memory"))
    assert any("MAILTRAP" in p for p in ok(MAIL_PROVIDER="mailtrap_sandbox"))
    assert any("MAILTRAP" in p for p in ok(MAIL_PROVIDER="mailtrap_sandbox", MAILTRAP_API_TOKEN="x",
                                         MAILTRAP_INBOX_ID="abc"))
    assert ok(MAIL_PROVIDER="mailtrap_sandbox", MAILTRAP_API_TOKEN="token-de-teste", MAILTRAP_INBOX_ID="12345") == []


def test_signup_requires_the_csrf_header(signup, client):
    from fastapi.testclient import TestClient
    import main
    bare = TestClient(main.app)
    data = form()
    assert bare.post(REGISTER, json=data).status_code == 403
    assert bare.post(REGISTER, json=data, headers={"X-HealthOS-Request": "1", "Origin": "https://atacante.example"}).status_code == 403
    assert request_of(data["email"]) is None


def test_signup_limits_per_email_and_global(signup, anonymous, monkeypatch):
    monkeypatch.setitem(request_limits.LIMITS, request_limits.SIGNUP, (2, 4))
    same = form()
    for _ in range(2):
        assert anonymous.post(REGISTER, json={**same, "cpf": fictitious_cpf()}).status_code == 202
    assert anonymous.post(REGISTER, json={**same, "cpf": fictitious_cpf()}).status_code == 429
    for _ in range(2):
        assert anonymous.post(REGISTER, json=form()).status_code == 202
    assert anonymous.post(REGISTER, json=form()).status_code == 429  # teto global


# --- login de conta pendente ----------------------------------------------------------------

def test_pending_account_cannot_log_in(signup, anonymous, db_rows):
    data = form()
    anonymous.post(REGISTER, json=data)
    response = anonymous.post(LOGIN, json={"email": data["email"], "password": PASSWORD})
    assert response.status_code == 403 and response.json()["detail"] == PENDING_APPROVAL_MESSAGE
    assert "hos_session" not in response.headers.get("set-cookie", "")
    wrong = anonymous.post(LOGIN, json={"email": data["email"], "password": "Senha-Errada-Ficticia"})
    assert wrong.status_code == 401  # sem a senha, nada revela a pendência
    assert anonymous.get(f"{API}/auth/me").status_code == 401
    user_id = db_rows("SELECT id FROM users WHERE email = :e", e=data["email"])[0][0]
    assert db_rows("SELECT count(*) FROM auth_sessions WHERE user_id = :u", u=user_id)[0][0] == 0


# --- aprovação e recusa ---------------------------------------------------------------------

def test_admin_approves_a_patient_with_a_patient_record(signup, anonymous, operational_admin, links, accounts):
    data = form(account_type="PACIENTE")
    anonymous.post(REGISTER, json=data)
    request_id = _pending_id(operational_admin, data["email"])
    approved = operational_admin.post(f"{API}/admin/account-requests/{request_id}/approve",
                                      json={"patient_id": links.patient()})
    assert approved.status_code == 200 and approved.json()["status"] == "APROVADA", approved.text
    me = accounts.login(accounts.new_client(), data["email"], PASSWORD).get(f"{API}/auth/me").json()
    assert me["role"] == "PACIENTE" and me["is_demo"] is False and "user:write" not in me["permissions"]


def test_admin_approves_a_doctor_only_with_a_valid_professional(signup, anonymous, operational_admin, links, accounts):
    data = form(account_type="MEDICO")
    anonymous.post(REGISTER, json=data)
    request_id = _pending_id(operational_admin, data["email"])
    approve = lambda body: operational_admin.post(f"{API}/admin/account-requests/{request_id}/approve", json=body)
    assert approve({}).status_code == 400
    assert "não é médico" in approve({"professional_id": links.doctor(kind="ENFERMEIRO",
                                                                      registry=f"COREN-PA {uuid.uuid4().int % 10**6}")}).text
    assert "especialidade ou departamento" in approve({"professional_id": links.doctor(with_catalog=False)}).text
    assert "CRM-UF" in approve({"professional_id": links.doctor(registry=f"CRM-XX {uuid.uuid4().int % 10**6}")}).text
    # Correspondência integral: nada depois do número (nem o sufixo "(fictício)" dos cadastros do seed).
    # (Espaço no fim não entra aqui: o cadastro de profissional já o remove ao gravar; o caso está
    # coberto em tests/unit/test_crm_validation.py.)
    for suffix in (" (fictício)", "abc", "-7"):
        refused = approve({"professional_id": links.doctor(registry=f"CRM-PA {uuid.uuid4().int % 10**6}{suffix}")})
        assert refused.status_code == 400 and "CRM-UF" in refused.text, suffix
    assert approve({"patient_id": links.patient(), "professional_id": links.doctor()}).status_code == 400
    assert request_of(data["email"])[1] == "PENDENTE"
    approved = approve({"professional_id": links.doctor()})
    assert approved.status_code == 200, approved.text
    me = accounts.login(accounts.new_client(), data["email"], PASSWORD).get(f"{API}/auth/me").json()
    assert me["role"] == "MEDICO" and me["professional_id"] and me["is_demo"] is False


def test_approval_never_grants_admin_or_another_role(signup, anonymous, operational_admin, links):
    data = form(account_type="PACIENTE")
    anonymous.post(REGISTER, json=data)
    request_id = _pending_id(operational_admin, data["email"])
    sneaky = operational_admin.post(f"{API}/admin/account-requests/{request_id}/approve",
                                    json={"patient_id": links.patient(), "role": "ADMIN_SISTEMA"})
    assert sneaky.status_code == 422 and request_of(data["email"])[1] == "PENDENTE"


def test_admin_rejects_a_request(signup, anonymous, operational_admin):
    data = form()
    anonymous.post(REGISTER, json=data)
    request_id = _pending_id(operational_admin, data["email"])
    assert operational_admin.post(f"{API}/admin/account-requests/{request_id}/reject",
                                  json={"note": "Dados incompletos."}).status_code == 204
    assert request_of(data["email"])[1:4] == ("RECUSADA", "PACIENTE", 0)
    login = anonymous.post(LOGIN, json={"email": data["email"], "password": PASSWORD})
    assert login.status_code == 401  # recusado: resposta genérica, sem sessão
    again = operational_admin.post(f"{API}/admin/account-requests/{request_id}/approve", json={})
    assert again.status_code == 409


@pytest.mark.parametrize("role", ["ADMINISTRATIVO", "MEDICO", "PACIENTE"])
def test_users_without_permission_cannot_list_or_decide(signup, anonymous, operational_admin, client_as, links, role):
    data = form()
    anonymous.post(REGISTER, json=data)
    request_id = _pending_id(operational_admin, data["email"])
    other = {"ADMINISTRATIVO": {"sector": "ADMINISTRACAO"}, "MEDICO": {"professional_id": links.doctor()},
             "PACIENTE": {"patient_id": links.patient()}}[role]
    intruder = client_as(role, is_demo=False, **other)
    assert intruder.get(f"{API}/admin/account-requests/").status_code == 403
    assert intruder.post(f"{API}/admin/account-requests/{request_id}/approve", json={}).status_code == 403
    assert intruder.post(f"{API}/admin/account-requests/{request_id}/reject", json={}).status_code == 403
    assert anonymous.get(f"{API}/admin/account-requests/").status_code == 401
    assert request_of(data["email"])[1] == "PENDENTE"


def test_demo_admin_cannot_approve_in_read_only_mode(signup, anonymous, admin_client, operational_admin, monkeypatch):
    """No Render público só há contas de demonstração: com DEMO_READ_ONLY as solicitações ficam pendentes."""
    data = form()
    anonymous.post(REGISTER, json=data)
    request_id = _pending_id(operational_admin, data["email"])
    monkeypatch.setattr(settings, "DEMO_READ_ONLY", True)
    response = admin_client.post(f"{API}/admin/account-requests/{request_id}/approve", json={})
    assert response.status_code == 403 and response.json()["detail"] == DEMO_READ_ONLY_DETAIL
    assert request_of(data["email"])[1] == "PENDENTE"


def test_signup_still_works_with_demo_read_only_on(signup, anonymous, monkeypatch):
    """A proteção global continua ligada: ela vale para contas autenticadas, não para o cadastro."""
    monkeypatch.setattr(settings, "DEMO_READ_ONLY", True)
    data = form()
    assert anonymous.post(REGISTER, json=data).status_code == 202
    assert request_of(data["email"])[1] == "PENDENTE"


def test_audit_has_no_personal_data(signup, anonymous, operational_admin, links, db_rows):
    data = form()
    anonymous.post(REGISTER, json=data)
    anonymous.post(REGISTER, json={**data, "email": data["email"].upper()})  # duplicado
    request_id = _pending_id(operational_admin, data["email"])
    operational_admin.post(f"{API}/admin/account-requests/{request_id}/approve", json={"patient_id": links.patient()})
    rows = db_rows("SELECT event_type, summary, data FROM audit_events WHERE event_type LIKE 'CADASTRO_%'")
    assert {r[0] for r in rows} >= {"CADASTRO_SOLICITADO", "CADASTRO_APROVADO"}
    recorded = " ".join(str(v) for row in rows for v in row).lower()
    for secret in (data["email"], data["cpf"], "98888", PASSWORD.lower(), data["full_name"].lower()):
        assert secret.lower() not in recorded


def test_render_blueprint_keeps_signup_and_mail_disabled_and_no_credentials():
    """O Blueprint não ativa nada: cadastro desligado, e-mail desligado e credenciais só no painel."""
    from pathlib import Path
    import re
    text = (Path(__file__).resolve().parents[2] / "render.yaml").read_text(encoding="utf-8")
    value = lambda key: re.search(rf"-\s*key:\s*{key}\s*\n\s*(value:\s*\"?([^\"\n]*)\"?|sync:\s*false)", text)
    assert value("PUBLIC_SIGNUP_ENABLED").group(2) == "false"
    assert value("MAIL_PROVIDER").group(2) == "disabled"
    for secret in ("MAILTRAP_API_TOKEN", "MAILTRAP_INBOX_ID"):
        assert value(secret).group(1) == "sync: false"
    assert value("DEMO_READ_ONLY").group(2) == "false"  # produção sem modo de demonstração
