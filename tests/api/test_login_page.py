"""Login no frontend (ADR-031): página /login, contrato do cabeçalho CSRF e checagem de sessão nas páginas."""
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest

import main
from app.presentation.api.security import CSRF_HEADER

ROOT = Path(__file__).resolve().parents[2]
STATIC_JS = ROOT / "static" / "js"
PAGES = [ROOT / "index.html", *sorted((ROOT / "static" / "pages").glob("*.html"))]
IMPORT = re.compile(r"""(?:import|export)\s[^'"]*?from\s+['"](\.{1,2}/[^'"]+)['"]|import\(\s*['"](\.{1,2}/[^'"]+)['"]""")


def _module_graph(entry: Path) -> set[Path]:
    """Módulos JS alcançados a partir de `entry` pelos imports relativos."""
    seen, pending = set(), [entry.resolve()]
    while pending:
        module = pending.pop()
        if module in seen or not module.exists():
            continue
        seen.add(module)
        for match in IMPORT.finditer(module.read_text(encoding="utf-8")):
            pending.append((module.parent / (match.group(1) or match.group(2))).resolve())
    return seen


def _page_scripts(page: Path) -> list[Path]:
    html = page.read_text(encoding="utf-8")
    sources = re.findall(r'<script[^>]+type="module"[^>]+src="/static/js/([^"]+)"', html)
    return [STATIC_JS / source for source in sources]


@pytest.fixture
def anonymous():
    return TestClient(main.app)


def test_login_page_is_public_and_has_only_the_form(anonymous):
    response = anonymous.get("/login")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert 'id="login-form"' in html and 'type="password"' in html and 'autocomplete="current-password"' in html
    assert '/static/js/pages/login.js' in html
    # Nenhuma credencial na página (as senhas de demonstração ficam só no painel do Render).
    assert "healthos.example" not in html and "demo-only" not in html and "value=" not in html


def test_login_page_is_served_in_production(anonymous, monkeypatch):
    from config.settings import settings
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert anonymous.get("/login").status_code == 200


def test_frontend_sends_the_header_the_backend_requires():
    """O nome e o valor do cabeçalho no cliente são os que `check_csrf` confere."""
    api = (STATIC_JS / "core" / "api.js").read_text(encoding="utf-8")
    header = re.search(r"CSRF_HEADER\s*=\s*\{\s*'([^']+)':\s*'([^']+)'", api)
    assert header and header.group(1).lower() == CSRF_HEADER and header.group(2) == "1"
    assert "credentials: 'same-origin'" in api
    assert re.search(r"response\.status === 401", api) and "redirectToLogin()" in api


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_page_checks_the_session_before_mounting(page):
    """Toda página carrega components/profile.js, que confere /auth/me e leva ao login sem sessão."""
    scripts = _page_scripts(page)
    assert scripts, page.name
    reached = set().union(*(_module_graph(script) for script in scripts))
    assert (STATIC_JS / "components" / "profile.js").resolve() in reached, page.name


def test_login_page_does_not_load_the_session_guard():
    reached = _module_graph(STATIC_JS / "pages" / "login.js")
    assert (STATIC_JS / "components" / "profile.js").resolve() not in reached  # evitaria laço de redirecionamento


def test_existing_pages_are_still_served(anonymous):
    assert anonymous.get("/").status_code == 200
    for page in sorted((ROOT / "static" / "pages").glob("*.html")):
        assert anonymous.get(f"/app/{page.stem}").status_code == 200, page.stem


def test_profile_is_not_chosen_in_the_browser():
    """O seletor livre de perfil saiu; só a sessão grava o perfil exibido."""
    sources = {path: path.read_text(encoding="utf-8") for path in STATIC_JS.rglob("*.js")}
    assert not any("profile-picker" in text or "openPicker" in text for text in sources.values())
    writers = sorted(path.relative_to(STATIC_JS).as_posix() for path, text in sources.items()
                     if re.search(r"localStorage\.setItem\(\s*(PROFILE_STORAGE_KEY|'healthos\.profile')", text))
    assert writers == ["core/session.js"]


def test_session_identity_comes_from_the_backend(client):
    """/auth/me (fonte do perfil no frontend) responde pela sessão; sem cookie, 401."""
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200 and {"role", "professional_id", "patient_id", "sector", "is_demo"} <= me.json().keys()
    assert TestClient(main.app).get("/api/v1/auth/me").status_code == 401


# --- Cadastro público e recuperação de senha (SPEC 2026-11-27) ----------------------------------

PUBLIC_AUTH_PAGES = {"/cadastro": "register.js", "/recuperar-senha": "forgot-password.js",
                     "/redefinir-senha": "reset-password.js"}


def test_login_page_has_no_public_signup(anonymous):
    """Decisão de 2026-11-27: login só com e-mail e senha; a recuperação aparece se estiver configurada."""
    html = anonymous.get("/login").text
    assert 'href="/cadastro"' not in html and "Criar conta" not in html
    assert '<p id="forgot-area" hidden' in html and 'href="/recuperar-senha"' in html


@pytest.mark.parametrize("path, script", PUBLIC_AUTH_PAGES.items())
def test_public_auth_pages_are_served_without_session(anonymous, path, script):
    response = anonymous.get(path)
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    html = response.text
    assert f"/static/js/pages/{script}" in html
    # Produção: só o cadastro público (desligado por padrão) mantém o aviso de dados sintéticos.
    assert ('id="demo-notice"' in html) == (path == "/cadastro")
    assert "Ambiente de demonstração" not in html or path == "/cadastro"
    assert "width=device-width" in html  # responsiva
    assert "value=" not in html.replace('value="PACIENTE"', "").replace('value="MEDICO"', "")


@pytest.mark.parametrize("script", PUBLIC_AUTH_PAGES.values())
def test_public_auth_pages_do_not_load_the_session_guard(script):
    reached = _module_graph(STATIC_JS / "pages" / script)
    assert (STATIC_JS / "components" / "profile.js").resolve() not in reached
