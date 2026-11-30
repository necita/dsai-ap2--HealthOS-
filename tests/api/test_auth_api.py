"""Autenticação pela API (SPEC autenticação: CA-AC-02, 04 a 11, 20, 22, 23)."""
import hashlib
import re

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import pytest

import main
from app.presentation.api.route_permissions import PUBLIC, ROUTE_RULES

API = "/api/v1"
LOGIN = f"{API}/auth/login"
WRONG = "Senha-Errada-2026"
ZERO = "00000000-0000-0000-0000-000000000000"


# Públicas (lista fechada conferida em tests/unit/test_route_permissions.py): login, cadastro e
# recuperação de senha. Todas as demais exigem sessão.
_PUBLIC = {key for key, rule in ROUTE_RULES.items() if rule.permission == PUBLIC}


def _routes():
    for route in main.app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1/"):
            for method in sorted(route.methods - {"HEAD"}):
                if (method, route.path) not in _PUBLIC:
                    yield method, route.path


@pytest.mark.parametrize("method, path", list(_routes()))
def test_every_api_route_rejects_anonymous_access(anonymous, method, path):
    response = anonymous.request(method, re.sub(r"\{[^}]+\}", ZERO, path), json=None if method == "GET" else {})
    assert response.status_code == 401, (method, path, response.status_code)


def test_login_requires_the_csrf_header_and_same_origin(client):
    plain = TestClient(main.app)  # sem o cabeçalho próprio
    body = {"email": "ninguem@healthos.example", "password": WRONG}
    assert plain.post(LOGIN, json=body).status_code == 403
    headers = {"X-HealthOS-Request": "1"}
    assert plain.post(LOGIN, json=body, headers={**headers, "Origin": "https://atacante.example"}).status_code == 403
    assert plain.post(LOGIN, json=body, headers={**headers, "Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_state_changes_require_the_csrf_header(client):
    plain = TestClient(main.app)
    plain.cookies.update(client.cookies)  # mesma sessão válida, sem o cabeçalho
    assert plain.post(f"{API}/auth/logout").status_code == 403
    assert client.get(f"{API}/auth/me").status_code == 200  # a sessão continua válida


def test_unknown_email_and_wrong_password_get_the_same_answer(anonymous, accounts):
    unknown = anonymous.post(LOGIN, json={"email": "nao-existe@healthos.example", "password": WRONG})
    wrong = anonymous.post(LOGIN, json={"email": accounts.make(), "password": WRONG})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json() == {"detail": "E-mail ou senha inválidos."}


def test_cookie_flags_and_token_stored_only_as_hash(anonymous, accounts, db_rows):
    email = accounts.make("ADMINISTRATIVO", sector="ADMINISTRACAO")
    response = anonymous.post(LOGIN, json={"email": email, "password": accounts.password})
    assert response.status_code == 200 and response.json()["role"] == "ADMINISTRATIVO"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/" in cookie
    assert "Secure" not in cookie  # HTTP do TestClient
    token = anonymous.cookies["hos_session"]
    stored = {row[0] for row in db_rows("SELECT token_hash FROM auth_sessions")}
    assert hashlib.sha256(token.encode()).hexdigest() in stored and token not in stored


def test_cookie_is_secure_over_https(client, accounts):
    secure = TestClient(main.app, base_url="https://testserver")
    secure.headers.update({"X-HealthOS-Request": "1"})
    response = secure.post(LOGIN, json={"email": accounts.make(), "password": accounts.password})
    assert response.status_code == 200 and "Secure" in response.headers["set-cookie"]


def test_each_login_creates_a_new_token(anonymous, accounts):
    email = accounts.make()
    anonymous.post(LOGIN, json={"email": email, "password": accounts.password})
    first = anonymous.cookies["hos_session"]
    anonymous.post(LOGIN, json={"email": email, "password": accounts.password})
    assert anonymous.cookies["hos_session"] != first


def test_logout_revokes_the_session(anonymous, accounts):
    anonymous.post(LOGIN, json={"email": accounts.make(), "password": accounts.password})
    stolen = dict(anonymous.cookies)
    assert anonymous.post(f"{API}/auth/logout").status_code == 204
    replay = TestClient(main.app)
    replay.cookies.update(stolen)
    assert replay.get(f"{API}/auth/me").status_code == 401
    forged = TestClient(main.app)
    forged.cookies.set("hos_session", "token-inventado")
    assert forged.get(f"{API}/auth/me").status_code == 401


def test_plaintext_and_unusable_passwords_never_authenticate(anonymous, accounts):
    legacy = accounts.make(password_hash="demo-only")
    assert anonymous.post(LOGIN, json={"email": legacy, "password": "demo-only"}).status_code == 401
    # A conta dona da agenda legada não faz login (criada com hash inutilizável em banco novo).
    assert anonymous.post(LOGIN, json={"email": "medico.demo@healthos.local", "password": "demo-only"}).status_code == 401


def test_inactive_account_cannot_log_in(anonymous, accounts):
    inactive = accounts.make(active=False)
    assert anonymous.post(LOGIN, json={"email": inactive, "password": accounts.password}).status_code == 401


def test_account_lockout_after_five_failures(anonymous, accounts, db_rows):
    email = accounts.make()
    for _ in range(5):
        assert anonymous.post(LOGIN, json={"email": email, "password": WRONG}).status_code == 401
    blocked = anonymous.post(LOGIN, json={"email": email, "password": accounts.password})
    assert blocked.status_code == 429  # mesmo com a senha certa, durante o bloqueio
    events = {row[0] for row in db_rows("SELECT event_type FROM audit_events")}
    assert {"LOGIN_RECUSADO", "LOGIN_BLOQUEADO"} <= events
    recorded = " ".join(str(v) for row in db_rows("SELECT summary, data FROM audit_events") for v in row)
    assert email not in recorded and WRONG not in recorded and accounts.password not in recorded
    hashes = " ".join(row[0] + row[1] for row in db_rows("SELECT email_hash, ip_hash FROM auth_login_attempts"))
    assert email not in hashes and "testclient" not in hashes


def test_me_returns_identity_from_the_session(client):
    me = client.get(f"{API}/auth/me").json()
    assert me["role"] == "TESTE_INTEGRAL" and "record:read" in me["permissions"] and me["is_demo"] is True


def test_password_change(anonymous, accounts):
    anonymous.post(LOGIN, json={"email": accounts.make(is_demo=True), "password": accounts.password})
    assert anonymous.post(f"{API}/auth/password", json={"current_password": accounts.password,
                                                        "new_password": "Outra-Senha-Forte-1"}).status_code == 403

    email = accounts.make(is_demo=False)
    real = accounts.login(accounts.new_client(), email)
    other_device = accounts.login(accounts.new_client(), email)
    change = lambda current, new: real.post(f"{API}/auth/password",
                                           json={"current_password": current, "new_password": new}).status_code
    assert change(WRONG, "Outra-Senha-Forte-1") == 400
    assert change(accounts.password, "curta") == 400
    assert change(accounts.password, "Outra-Senha-Forte-1") == 204
    assert other_device.get(f"{API}/auth/me").status_code == 401  # todas as sessões revogadas
    assert real.get(f"{API}/auth/me").status_code == 401
    assert accounts.new_client().post(LOGIN, json={"email": email, "password": "Outra-Senha-Forte-1"}).status_code == 200


def test_no_wildcard_cors_and_security_headers(client):
    response = client.get(f"{API}/auth/me", headers={"Origin": "https://atacante.example"})
    assert "access-control-allow-origin" not in response.headers
    for name, value in (("x-content-type-options", "nosniff"), ("x-frame-options", "DENY"),
                        ("referrer-policy", "same-origin"), ("cache-control", "no-store")):
        assert response.headers.get(name) == value, name


def test_metrics_and_status_details_are_admin_only(anonymous, client_as, admin_client):
    assert anonymous.get("/metrics").status_code == 401
    assert client_as("ADMINISTRATIVO", sector="ADMINISTRACAO").get("/metrics").status_code == 403
    assert admin_client.get("/metrics").status_code == 200
    assert set(anonymous.get("/status").json()) == {"status", "version"}
    assert "database" in admin_client.get("/status").json()
    assert anonymous.get("/health").json() == {"status": "ok"}


def test_production_does_not_depend_on_demo_settings():
    """Adequação para produção: escopos sempre ativos, sem a variável da antiga Fase 2."""
    assert not hasattr(main.settings, "PATIENT_SCOPE_ENFORCED")
    assert main.settings.DEMO_READ_ONLY is False


def test_documentation_follows_the_environment():
    # As rotas padrão do FastAPI ficam desligadas; /docs, /redoc e /openapi.json são rotas próprias,
    # abertas em "development" (os testes) e só para `system:admin` em produção (RS-14).
    paths = {getattr(route, "path", "") for route in main.app.routes}
    assert main._PRODUCTION is False and main.app.docs_url is None and main.app.openapi_url is None
    assert {"/docs", "/redoc", "/openapi.json"} <= paths


def test_actions_are_audited_with_the_session_author(client, db_rows, fake_cpf):
    created = client.post(f"{API}/admin/patients/", json={
        "full_name": "Paciente Autoria (fictício)", "cpf": fake_cpf(), "birth_date": "1990-01-01", "gender": "Outro"})
    assert created.status_code == 201, created.text
    me = client.get(f"{API}/auth/me").json()
    rows = db_rows("SELECT a.user_id, a.role FROM audit_events e JOIN audit_event_actors a "
                   "ON a.audit_event_id = e.id WHERE e.event_type = 'PACIENTE_CRIADO' AND e.patient_id = :pid",
                   pid=created.json()["id"].replace("-", ""))
    assert rows and rows[0][0].replace("-", "") == me["user_id"].replace("-", "") and rows[0][1] == "TESTE_INTEGRAL"
