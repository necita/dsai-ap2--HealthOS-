"""Preparação da publicação: produção atrás do proxy HTTPS do Render (origem, cookie, IP, /docs)."""
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

import main
from app.infrastructure.security.auth_service import keyed_digest
from app.presentation.api.security import production_config_problems
from config.settings import settings

LOGIN = "/api/v1/auth/login"
PUBLIC_ORIGIN = "https://healthos-ap2.example"
RENDER_PROXY = "10.0.0.0/8"  # rede fictícia do proxy nos testes; a real é conferida no serviço
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", PUBLIC_ORIGIN)
    monkeypatch.setattr(settings, "COOKIE_SECURE", "true")


def _behind_proxy(app, peer: str):
    """Simula a conexão TCP vinda do proxy (`peer`) e o uvicorn com --proxy-headers."""
    proxied = ProxyHeadersMiddleware(app, trusted_hosts=RENDER_PROXY)

    async def asgi(scope, receive, send):
        if scope["type"] != "lifespan":
            scope = {**scope, "client": (peer, 40000)}
        await proxied(scope, receive, send)
    return asgi


def _config(**values):
    base = {"ALLOWED_ORIGINS": PUBLIC_ORIGIN, "COOKIE_SECURE": "true"}
    return SimpleNamespace(**{**base, **values})


def test_production_requires_https_origin_and_secure_cookie():
    assert production_config_problems(_config()) == []
    assert production_config_problems(_config(ALLOWED_ORIGINS="")) != []
    assert production_config_problems(_config(ALLOWED_ORIGINS="*")) != []
    assert production_config_problems(_config(ALLOWED_ORIGINS="http://healthos-ap2.example")) != []
    assert production_config_problems(_config(ALLOWED_ORIGINS=f"{PUBLIC_ORIGIN},http://outro.example")) != []
    assert production_config_problems(_config(COOKIE_SECURE="auto")) != []
    assert production_config_problems(_config(COOKIE_SECURE="false")) != []


def test_login_over_https_behind_the_proxy(client, production, accounts):
    """O HTTPS termina no proxy: a origem pública vale, o cookie sai Secure e a origem interna não vale."""
    secure = TestClient(_behind_proxy(main.app, "10.1.2.3"))
    headers = {"X-HealthOS-Request": "1", "Origin": PUBLIC_ORIGIN, "X-Forwarded-Proto": "https"}
    response = secure.post(LOGIN, json={"email": accounts.make(), "password": accounts.password}, headers=headers)
    assert response.status_code == 200, response.text
    cookie = response.headers["set-cookie"].lower()
    assert "hos_session=" in cookie and "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie

    body = {"email": accounts.make(), "password": accounts.password}
    for origin in ("http://testserver", "https://testserver", "https://atacante.example"):
        denied = secure.post(LOGIN, json=body, headers={**headers, "Origin": origin})
        assert denied.status_code == 403, origin


def test_secure_cookie_does_not_depend_on_the_forwarded_scheme(client, production, accounts):
    plain = TestClient(main.app)  # proxy não confiável: esquema visto pela aplicação é http
    response = plain.post(LOGIN, json={"email": accounts.make(), "password": accounts.password},
                          headers={"X-HealthOS-Request": "1", "Origin": PUBLIC_ORIGIN})
    assert response.status_code == 200, response.text
    assert "secure" in response.headers["set-cookie"].lower()


def test_development_keeps_the_own_origin(client, accounts):
    assert settings.ENVIRONMENT == "development"
    plain = TestClient(main.app)
    response = plain.post(LOGIN, json={"email": accounts.make(), "password": accounts.password},
                          headers={"X-HealthOS-Request": "1", "Origin": "http://testserver"})
    assert response.status_code == 200, response.text


def _attempt_ip_hashes(db_rows) -> set[str]:
    return {row[0] for row in db_rows("SELECT ip_hash FROM auth_login_attempts")}


def test_login_limit_uses_the_address_seen_by_the_trusted_proxy(client, production, db_rows):
    """O cliente escreve o que quiser à esquerda do X-Forwarded-For; vale o que o proxy acrescentou."""
    before = _attempt_ip_hashes(db_rows)
    via_proxy = TestClient(_behind_proxy(main.app, "10.1.2.3"))
    headers = {"X-HealthOS-Request": "1", "Origin": PUBLIC_ORIGIN, "X-Forwarded-Proto": "https",
               "X-Forwarded-For": "198.51.100.66, 203.0.113.9"}
    wrong = {"email": "ninguem.proxy@healthos.example", "password": "Senha-Errada-2026"}
    assert via_proxy.post(LOGIN, json=wrong, headers=headers).status_code == 401
    new = _attempt_ip_hashes(db_rows) - before
    assert new == {keyed_digest("ip:203.0.113.9")}

    # Conexão que não vem do proxy confiável: o cabeçalho é ignorado e vale o endereço da conexão.
    before = _attempt_ip_hashes(db_rows)
    direct = TestClient(_behind_proxy(main.app, "192.0.2.50"))
    assert direct.post(LOGIN, json=wrong, headers=headers).status_code == 401
    assert _attempt_ip_hashes(db_rows) - before == {keyed_digest("ip:192.0.2.50")}


def test_wildcard_trust_would_let_the_client_choose_its_address():
    """Justifica não usar --forwarded-allow-ips=*: com "*" vale o primeiro endereço, escrito pelo cliente."""
    seen = {}

    async def app(scope, receive, send):
        seen["client"] = scope["client"][0]

    async def call(trusted):
        scope = {"type": "http", "client": ("10.1.2.3", 40000),
                 "headers": [(b"x-forwarded-for", b"198.51.100.66, 203.0.113.9")]}
        await ProxyHeadersMiddleware(app, trusted_hosts=trusted)(scope, None, None)
        return seen["client"]

    import asyncio
    assert asyncio.run(call("*")) == "198.51.100.66"
    assert asyncio.run(call(RENDER_PROXY)) == "203.0.113.9"
    assert asyncio.run(call("127.0.0.1")) == "10.1.2.3"  # padrão do uvicorn: cabeçalho ignorado


def _import_main(tmp_path, **env) -> subprocess.CompletedProcess:
    script = ("import main\n"
              "paths = {getattr(r, 'path', '') for r in main.app.routes}\n"
              "print(main.app.docs_url, main.app.redoc_url, main.app.openapi_url,\n"
              "      sorted(p for p in paths if p in {'/docs', '/redoc', '/openapi.json', '/docs-link'}))\n")
    clean = {k: v for k, v in os.environ.items() if k not in {"ALLOWED_ORIGINS", "COOKIE_SECURE", "ENVIRONMENT"}}
    clean.update({"SECRET_KEY": "chave-ficticia-somente-testes-0000000000", "PYTHONIOENCODING": "utf-8",
                  "DATABASE_URL": "sqlite:///" + (tmp_path / "nao-usado.db").as_posix(), **env})
    return subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=clean, capture_output=True,
                          text=True, encoding="utf-8", timeout=120)


def test_production_disables_interactive_docs(tmp_path):
    result = _import_main(tmp_path, ENVIRONMENT="production", ALLOWED_ORIGINS=PUBLIC_ORIGIN, COOKIE_SECURE="true")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "None None None []"
    assert not (tmp_path / "nao-usado.db").exists()  # só importa: nenhum banco é criado


def test_production_refuses_to_start_without_public_origin(tmp_path):
    result = _import_main(tmp_path, ENVIRONMENT="production", COOKIE_SECURE="true")
    assert result.returncode != 0 and "ALLOWED_ORIGINS" in result.stderr
    result = _import_main(tmp_path, ENVIRONMENT="production", ALLOWED_ORIGINS=PUBLIC_ORIGIN)
    assert result.returncode != 0 and "COOKIE_SECURE" in result.stderr
