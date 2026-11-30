"""Preparação da publicação: produção atrás do proxy HTTPS do Render (origem, cookie, IP, /docs)."""
import os
import shlex
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
import uvicorn
from uvicorn.main import main as uvicorn_cli

import main
from app.infrastructure.security.auth_service import (MAX_FAILURES_PER_ACCOUNT, MAX_FAILURES_PER_IP,
                                                      ip_limit_enabled, keyed_digest)
from app.presentation.api.security import (KNOWN_SECRET_KEYS, SECRET_KEY_MIN_LENGTH,
                                           production_config_problems, secret_key_problem)
from config.settings import settings

LOGIN = "/api/v1/auth/login"
PUBLIC_ORIGIN = "https://healthos-ap2.example"
ROOT = Path(__file__).resolve().parents[2]
# Chave de produção gerada a cada execução: nenhuma chave aceita em produção fica no repositório.
STRONG_KEY = secrets.token_urlsafe(48)


def _render_start_command() -> str:
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    match = re.search(r"^\s*startCommand:\s*(.+?)\s*$", text, re.MULTILINE)
    assert match
    return match.group(1)


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", PUBLIC_ORIGIN)
    monkeypatch.setattr(settings, "COOKIE_SECURE", "true")


def _behind_proxy(app, peer: str):
    """Simula a conexão TCP vinda do balanceador (`peer`) com o uvicorn em --no-proxy-headers:
    nenhum cabeçalho X-Forwarded-* altera o endereço nem o esquema vistos pela aplicação."""
    async def asgi(scope, receive, send):
        if scope["type"] != "lifespan":
            scope = {**scope, "client": (peer, 40000)}
        await app(scope, receive, send)
    return asgi


def _config(**values):
    base = {"ALLOWED_ORIGINS": PUBLIC_ORIGIN, "COOKIE_SECURE": "true", "SECRET_KEY": STRONG_KEY}
    return SimpleNamespace(**{**base, **values})


def _problems(proxies=None, **values):
    return production_config_problems(_config(**values), proxies)


def test_production_requires_https_origin_and_secure_cookie():
    assert _problems() == []
    assert _problems(ALLOWED_ORIGINS="") != []
    assert _problems(ALLOWED_ORIGINS="*") != []
    assert _problems(ALLOWED_ORIGINS="http://healthos-ap2.example") != []
    assert _problems(ALLOWED_ORIGINS=f"{PUBLIC_ORIGIN},http://outro.example") != []
    assert _problems(COOKIE_SECURE="auto") != []
    assert _problems(COOKIE_SECURE="false") != []


@pytest.mark.parametrize("proxies", [None, "", "  "])
def test_production_accepts_forwarded_allow_ips_unset(proxies):
    assert _problems(proxies) == []


@pytest.mark.parametrize("proxies", ["10.0.0.0/8", "*", "127.0.0.1", "10.0.0.0/8,172.16.0.0/12", " , "])
def test_production_refuses_any_trusted_proxy_list(proxies):
    problems = _problems(proxies)
    assert len(problems) == 1 and "FORWARDED_ALLOW_IPS" in problems[0]


# O Render injeta FORWARDED_ALLOW_IPS=* em todo serviço Python (variável padrão, fora do painel).
RENDER_INJECTED = {"FORWARDED_ALLOW_IPS": "*"}
ENV_PREFIX = ["env", "-u", "FORWARDED_ALLOW_IPS"]


def _split_env_prefix(command: list[str]) -> tuple[list[str], set[str]]:
    """Separa o prefixo `env -u VAR ...` do comando; devolve o resto e as variáveis removidas."""
    removed = set()
    if command[:1] == ["env"]:
        command = command[1:]
        while command[:1] == ["-u"]:
            removed.add(command[1])
            command = command[2:]
    return command, removed


def test_render_start_command_never_reads_forwarded_headers():
    """O comando publicado no render.yaml, interpretado pelo próprio uvicorn (versão fixada)."""
    command = shlex.split(_render_start_command().replace("$PORT", "10000"))
    assert command[:3] == ENV_PREFIX
    uvicorn_args, removed = _split_env_prefix(command)
    assert removed == {"FORWARDED_ALLOW_IPS"} and uvicorn_args[0] == "uvicorn"
    params = uvicorn_cli.make_context("uvicorn", uvicorn_args[1:]).params
    assert params["proxy_headers"] is False
    assert params["forwarded_allow_ips"] is None
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert not re.search(r"key:\s*FORWARDED_ALLOW_IPS", text)  # variável não publicada no Blueprint


def test_uvicorn_never_inherits_the_wildcard_injected_by_render(monkeypatch):
    """Mesmo que o --no-proxy-headers fosse retirado, sem a variável o uvicorn confiaria só no loopback."""
    command, removed = _split_env_prefix(shlex.split(_render_start_command().replace("$PORT", "10000")))
    without_flag = [arg for arg in command[1:] if arg != "--no-proxy-headers"]
    params = uvicorn_cli.make_context("uvicorn", without_flag).params
    assert params["proxy_headers"] is True and params["forwarded_allow_ips"] is None

    def trusted() -> str:  # o uvicorn lê FORWARDED_ALLOW_IPS ao montar a Config (versão fixada)
        return uvicorn.Config("main:app", forwarded_allow_ips=params["forwarded_allow_ips"]).forwarded_allow_ips

    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "*")
    assert trusted() == "*"  # ambiente do Render sem o env -u
    for name in removed:
        monkeypatch.delenv(name)
    assert trusted() == "127.0.0.1,::1"  # com o env -u do comando publicado


@pytest.mark.skipif(shutil.which("env") is None, reason="utilitário env indisponível neste sistema")
def test_env_utility_removes_the_variable_for_the_process():
    """O `env -u` real (coreutils, o mesmo da imagem Linux do Render) tira a variável só do processo filho."""
    probe = [sys.executable, "-c", "import os; print(os.environ.get('FORWARDED_ALLOW_IPS'))"]
    result = subprocess.run([*ENV_PREFIX, *probe], env={**os.environ, **RENDER_INJECTED},
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and result.stdout.strip() == "None"


def test_ip_limit_is_disabled_only_in_production(monkeypatch):
    assert settings.ENVIRONMENT == "development" and ip_limit_enabled()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert not ip_limit_enabled()


# --- SECRET_KEY em produção -------------------------------------------------------------------

def _repository_secret_keys() -> set[str]:
    """Valores de SECRET_KEY escritos no repositório (modelos, exemplos e testes)."""
    files = [ROOT / ".env.example", ROOT / "README.md", ROOT / "Dockerfile", *sorted((ROOT / "tests").rglob("*.py"))]
    pattern = re.compile(r"""SECRET_KEY["']?\s*[=,:]\s*["']?([A-Za-z0-9_.\-]+)""")
    found = set()
    for path in files:
        found |= set(pattern.findall(path.read_text(encoding="utf-8")))
    return found - {"None"}


@pytest.mark.parametrize("value", [None, "", " ", "\t \n"])
def test_production_rejects_absent_or_empty_secret_key(value):
    problems = _problems(SECRET_KEY=value)
    assert problems == ["SECRET_KEY não pode ser vazia."]


@pytest.mark.parametrize("length", [1, 16, SECRET_KEY_MIN_LENGTH - 1])
def test_production_rejects_short_secret_key(length):
    problems = _problems(SECRET_KEY=secrets.token_urlsafe(64)[:length])
    assert len(problems) == 1 and "32 caracteres" in problems[0]


def test_production_accepts_random_secret_key_of_minimum_length():
    assert _problems(SECRET_KEY=secrets.token_urlsafe(64)[:SECRET_KEY_MIN_LENGTH]) == []
    assert _problems(SECRET_KEY=STRONG_KEY) == []


@pytest.mark.parametrize("value", sorted(KNOWN_SECRET_KEYS))
def test_production_rejects_known_secret_keys(value):
    for variant in (value, value.upper(), f"  {value}  "):
        problem = secret_key_problem(variant)
        assert problem is not None and value not in problem.lower()
        assert _problems(SECRET_KEY=variant) == [problem]


def test_known_value_long_enough_is_still_rejected():
    """A chave fictícia dos testes tem 40 caracteres: passaria no tamanho, mas é pública."""
    value = "chave-ficticia-somente-testes-0000000000"
    assert len(value) >= SECRET_KEY_MIN_LENGTH
    assert "publicado no repositório" in secret_key_problem(value)


def test_every_secret_key_written_in_the_repository_is_rejected():
    """Qualquer SECRET_KEY escrita em modelo, exemplo ou teste é recusada em produção."""
    found = _repository_secret_keys()
    assert {"troque-por-um-valor-qualquer", "dev", "test-only-secret",
            "chave-ficticia-somente-testes-0000000000"} <= found
    accepted = sorted(value for value in found if secret_key_problem(value) is None)
    assert accepted == []


def test_login_over_https_behind_the_proxy(client, production, accounts):
    """O HTTPS termina no proxy e o X-Forwarded-Proto é ignorado: a origem pública vale, o cookie
    sai Secure e a origem interna não vale."""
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


def _wrong_logins(client, prefix: str, count: int, headers: dict) -> None:
    for n in range(count):
        wrong = {"email": f"{prefix}.{n}@healthos.example", "password": "Senha-Errada-2026"}
        assert client.post(LOGIN, json=wrong, headers=headers).status_code == 401


PROD_HEADERS = {"X-HealthOS-Request": "1", "Origin": PUBLIC_ORIGIN}


def test_production_ignores_forwarded_for_written_by_the_client(client, production, db_rows):
    """O cliente não escolhe o IP: o X-Forwarded-For enviado não muda o endereço registrado."""
    before = _attempt_ip_hashes(db_rows)
    via_proxy = TestClient(_behind_proxy(main.app, "10.64.0.1"))
    headers = {**PROD_HEADERS, "X-Forwarded-Proto": "https", "X-Forwarded-For": "198.51.100.66, 203.0.113.9"}
    wrong = {"email": "ninguem.proxy@healthos.example", "password": "Senha-Errada-2026"}
    assert via_proxy.post(LOGIN, json=wrong, headers=headers).status_code == 401
    assert _attempt_ip_hashes(db_rows) - before == {keyed_digest("ip:10.64.0.1")}


def test_visitors_behind_render_do_not_share_a_login_limit(client, production, accounts):
    """Mais falhas que o limite por IP, todas vindas do mesmo endereço interno: outro visitante
    continua entrando (sem o limite por IP desligado, receberia 429)."""
    balancer = TestClient(_behind_proxy(main.app, "10.61.0.1"))
    _wrong_logins(balancer, "visitante.render", MAX_FAILURES_PER_IP + 2, PROD_HEADERS)
    other_visitor = TestClient(_behind_proxy(main.app, "10.61.0.1"))
    response = other_visitor.post(LOGIN, json={"email": accounts.make(), "password": accounts.password},
                                  headers=PROD_HEADERS)
    assert response.status_code == 200, response.text


def test_production_keeps_the_account_limit(client, production, accounts):
    via_proxy = TestClient(_behind_proxy(main.app, "10.62.0.1"))
    email = accounts.make()
    for _ in range(MAX_FAILURES_PER_ACCOUNT):
        wrong = via_proxy.post(LOGIN, json={"email": email, "password": "Senha-Errada-2026"}, headers=PROD_HEADERS)
        assert wrong.status_code == 401
    blocked = via_proxy.post(LOGIN, json={"email": email, "password": accounts.password}, headers=PROD_HEADERS)
    assert blocked.status_code == 429  # mesmo com a senha certa, durante o bloqueio


def test_development_keeps_the_ip_limit(client, accounts):
    assert settings.ENVIRONMENT == "development"
    same_ip = TestClient(_behind_proxy(main.app, "10.63.0.1"))
    headers = {"X-HealthOS-Request": "1"}
    _wrong_logins(same_ip, "visitante.dev", MAX_FAILURES_PER_IP, headers)
    response = same_ip.post(LOGIN, json={"email": accounts.make(), "password": accounts.password}, headers=headers)
    assert response.status_code == 429


def _import_main(tmp_path, **env) -> subprocess.CompletedProcess:
    script = ("import main\n"
              "paths = {getattr(r, 'path', '') for r in main.app.routes}\n"
              "print(main.app.docs_url, main.app.redoc_url, main.app.openapi_url,\n"
              "      sorted(p for p in paths if p in {'/docs', '/redoc', '/openapi.json', '/docs-link'}))\n")
    removed = {"ALLOWED_ORIGINS", "COOKIE_SECURE", "ENVIRONMENT", "FORWARDED_ALLOW_IPS", "SECRET_KEY"}
    clean = {k: v for k, v in os.environ.items() if k.upper() not in removed}
    clean.update({"SECRET_KEY": STRONG_KEY, "PYTHONIOENCODING": "utf-8",
                  "DATABASE_URL": "sqlite:///" + (tmp_path / "nao-usado.db").as_posix(), **env})
    clean = {k: v for k, v in clean.items() if v is not None}  # None: variável ausente
    return subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=clean, capture_output=True,
                          text=True, encoding="utf-8", timeout=120)


PRODUCTION_ENV = {"ENVIRONMENT": "production", "ALLOWED_ORIGINS": PUBLIC_ORIGIN, "COOKIE_SECURE": "true"}


def test_production_replaces_the_open_docs_with_protected_routes(tmp_path):
    """Em produção as rotas padrão do FastAPI (abertas) não existem; só as protegidas por RS-14."""
    result = _import_main(tmp_path, **PRODUCTION_ENV)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "None None None ['/docs', '/openapi.json', '/redoc']"
    assert not (tmp_path / "nao-usado.db").exists()  # só importa: nenhum banco é criado


DOC_PAGES = ("/docs", "/redoc")


def test_production_docs_send_anonymous_visitors_to_login(production, anonymous):
    for path in DOC_PAGES:
        response = anonymous.get(path, follow_redirects=False)
        assert response.status_code == 303, path
        assert response.headers["location"] == "/login"
    schema = anonymous.get("/openapi.json")
    assert schema.status_code == 401
    assert "paths" not in schema.text


def _enable_production(monkeypatch):
    """Liga a produção depois do login: o cookie Secure de produção não volta pelo http do TestClient."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")


@pytest.mark.parametrize("role, links", [("ADMINISTRATIVO", {"sector": "ADMINISTRACAO"}),
                                         ("FARMACIA", {"sector": "FARMACIA"})])
def test_production_docs_refuse_profiles_without_system_admin(monkeypatch, client_as, role, links):
    profile = client_as(role, is_demo=False, **links)
    _enable_production(monkeypatch)
    for path in (*DOC_PAGES, "/openapi.json"):
        response = profile.get(path, follow_redirects=False)
        assert response.status_code == 403, (role, path)
        assert "paths" not in response.text


def test_production_docs_open_for_the_administrator(monkeypatch, admin_client):
    _enable_production(monkeypatch)
    schema = admin_client.get("/openapi.json")
    assert schema.status_code == 200
    body = schema.json()
    assert "/api/v1/auth/login" in body["paths"] and body["components"]["schemas"]
    assert schema.headers["cache-control"] == "no-store"
    swagger = admin_client.get("/docs")
    assert swagger.status_code == 200 and "swagger-ui" in swagger.text and "/openapi.json" in swagger.text
    redoc = admin_client.get("/redoc")
    assert redoc.status_code == 200 and "redoc@2.5.0" in redoc.text and "redoc@next" not in redoc.text


def test_production_docs_schema_carries_no_secret(monkeypatch, admin_client):
    _enable_production(monkeypatch)
    response = admin_client.get("/openapi.json")
    assert response.status_code == 200
    text = response.text
    for secret in (settings.SECRET_KEY, settings.DATABASE_URL):
        assert secret and secret not in text


def test_development_keeps_the_docs_open(anonymous):
    assert settings.ENVIRONMENT == "development"
    assert anonymous.get("/openapi.json").status_code == 200
    for path in DOC_PAGES:
        assert anonymous.get(path).status_code == 200, path


def test_production_starts_on_render_through_the_published_command(tmp_path):
    """Ambiente do Render (FORWARDED_ALLOW_IPS=* injetada): o env -u do comando publicado remove a
    variável e a aplicação inicia; sem o prefixo, a checagem de produção continua recusando."""
    _, removed = _split_env_prefix(shlex.split(_render_start_command()))
    render_env = {**PRODUCTION_ENV, **RENDER_INJECTED}
    through_command = {**render_env, **{name: None for name in removed}}
    result = _import_main(tmp_path, **through_command)
    assert result.returncode == 0, result.stderr
    refused = _import_main(tmp_path, **render_env)
    assert refused.returncode != 0 and "FORWARDED_ALLOW_IPS" in refused.stderr


@pytest.mark.parametrize("change, expected", [
    ({"ALLOWED_ORIGINS": None}, "ALLOWED_ORIGINS"),
    ({"COOKIE_SECURE": None}, "COOKIE_SECURE"),
    ({"FORWARDED_ALLOW_IPS": "10.0.0.0/8"}, "FORWARDED_ALLOW_IPS"),
    ({"FORWARDED_ALLOW_IPS": "*"}, "FORWARDED_ALLOW_IPS"),
    ({"SECRET_KEY": None}, "SECRET_KEY"),
    ({"SECRET_KEY": ""}, "SECRET_KEY não pode ser vazia"),
    ({"SECRET_KEY": "curta-demais-0123456789"}, "pelo menos 32 caracteres"),
    ({"SECRET_KEY": "chave-ficticia-somente-testes-0000000000"}, "publicado no repositório"),
    ({"SECRET_KEY": "troque-por-um-valor-qualquer"}, "publicado no repositório"),
])
def test_production_refuses_to_start_with_incomplete_configuration(tmp_path, change, expected):
    result = _import_main(tmp_path, **{**PRODUCTION_ENV, **change})
    assert result.returncode != 0 and expected in result.stderr
    assert not (tmp_path / "nao-usado.db").exists()
    key = change.get("SECRET_KEY")
    if key:  # a mensagem de erro nunca repete a chave
        assert key not in result.stderr
