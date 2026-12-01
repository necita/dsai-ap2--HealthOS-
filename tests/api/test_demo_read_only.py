"""Demonstração somente leitura (DEMO_READ_ONLY): contas de demonstração não alteram dados.

O bloqueio fica em `authorize` (ponto único de autorização de /api/v1) e usa `is_demo` da sessão
validada no backend. Contas operacionais não são afetadas pela variável.
"""
import itertools
import re

from fastapi import Depends
from fastapi.routing import APIRoute
import pytest

import main
from app.application.services.permission_catalog import ROLES
from app.presentation.api import route_permissions
from app.presentation.api.route_permissions import AUTHENTICATED, PUBLIC, ROUTE_RULES, RouteRule
from app.presentation.api.security import (DEMO_READ_ONLY_DETAIL, DEMO_WRITES_ALLOWED, UNSAFE_METHODS,
                                           authorize)
from config.settings import settings

API = "/api/v1"
LOGIN = ("POST", f"{API}/auth/login")
LOGOUT = ("POST", f"{API}/auth/logout")
ZERO = "00000000-0000-0000-0000-000000000000"
REAL_ROLES = sorted(name for name in ROLES if not name.startswith("TESTE_"))  # perfis só de testes ficam fora
_cpf = itertools.count(1)


def _cpf_ficticio() -> str:
    """CPF fictício válido com prefixo 7 (fora do seed e do gerador do conftest, que usa 8)."""
    digits = [int(d) for d in f"7{next(_cpf):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append((total * 10 % 11) % 10)
    return "".join(map(str, digits))


def _catalog_writes() -> set[tuple[str, str]]:
    return {(m, p) for (m, p) in ROUTE_RULES if m in UNSAFE_METHODS}


def _app_writes() -> list[tuple[str, str]]:
    found = set()
    for route in main.app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods & UNSAFE_METHODS:
                found.add((method, route.path))
    return sorted(found)


# Escritas públicas (sem sessão; o modo somente leitura, que vale para contas autenticadas, não se
# aplica): o login e, desde a SPEC 2026-11-27, o cadastro público e a recuperação de senha.
PUBLIC_WRITES = {(m, p) for (m, p), rule in ROUTE_RULES.items() if m in UNSAFE_METHODS and rule.permission == PUBLIC}
BLOCKED = sorted(_catalog_writes() - PUBLIC_WRITES - set(DEMO_WRITES_ALLOWED))


def _call(test_client, method: str, path: str):
    return test_client.request(method, re.sub(r"\{[^}]+\}", ZERO, path), json={})


def _detail(response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    return body.get("detail", "") if isinstance(body, dict) else ""


@pytest.fixture
def read_only(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_READ_ONLY", True)


@pytest.fixture(scope="module")
def links(client):
    def professional(kind, registry):
        response = client.post(f"{API}/professionals", json={
            "full_name": f"Profissional Leitura {registry} (fictício)", "professional_type": kind,
            "registry_number": registry})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def patient(tag):
        response = client.post(f"{API}/admin/patients/", json={
            "full_name": f"Paciente Leitura {tag} (fictício)", "cpf": _cpf_ficticio(), "birth_date": "1980-02-02",
            "gender": "Outro"})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    # Tudo criado aqui, antes de qualquer teste ligar o modo somente leitura. Cada profissional e cada
    # paciente tem no máximo uma conta: vínculos separados para a conta de demonstração e a operacional.
    created = {}
    for demo, tag in ((True, "D"), (False, "R")):
        created.update({
            ("MEDICO", demo): {"professional_id": professional("MEDICO", f"CRM-LEI {tag}")},
            ("PROFISSIONAL_SAUDE", demo): {"professional_id": professional("PSICOLOGO", f"CRP-LEI {tag}")},
            ("ENFERMAGEM", demo): {"professional_id": professional("ENFERMEIRO", f"COREN-LEI {tag}"),
                                   "sector": "ENFERMAGEM"},
            ("FARMACIA", demo): {"professional_id": professional("FARMACEUTICO", f"CRF-LEI {tag}"),
                                 "sector": "FARMACIA"},
            ("LABORATORIO", demo): {"sector": "LABORATORIO"},
            ("ADMINISTRATIVO", demo): {"sector": "ADMINISTRACAO"},
            ("PACIENTE", demo): {"patient_id": patient(tag)},
            ("ADMIN_SISTEMA", demo): {},
        })
    return lambda role, demo: created[(role, demo)]


@pytest.fixture(scope="module")
def as_role(client_as, links):
    return lambda role, demo: client_as(role, is_demo=demo, **links(role, demo))


def test_catalog_has_the_90_write_routes_and_the_app_matches_it():
    """Toda rota de escrita da aplicação está no catálogo (rota nova sem regra já é negada)."""
    assert len(_catalog_writes()) == 90  # 89 + POST /me/appointments (ADR-033)
    assert set(_app_writes()) == _catalog_writes()
    assert set(DEMO_WRITES_ALLOWED) == {LOGOUT}
    assert PUBLIC_WRITES == {LOGIN, ("POST", f"{API}/auth/register"), ("POST", f"{API}/auth/password-reset/request"),
                             ("POST", f"{API}/auth/password-reset/confirm")}


def test_every_write_route_goes_through_the_central_authorization():
    """Rota nova de escrita fora do `authorize` (ou fora de /api/v1) faz este teste falhar."""
    missing = []
    for route in main.app.routes:
        if isinstance(route, APIRoute) and route.methods & UNSAFE_METHODS:
            if not route.path.startswith(f"{API}/") or not any(d.dependency is authorize for d in route.dependencies):
                missing.append(route.path)
    assert missing == []


@pytest.mark.parametrize("role", REAL_ROLES + ["TESTE_INTEGRAL"])
def test_demo_accounts_are_blocked_on_every_write_route(read_only, as_role, client_as, role):
    demo = client_as() if role == "TESTE_INTEGRAL" else as_role(role, True)
    wrong = {}
    for method, path in BLOCKED:
        response = _call(demo, method, path)
        if response.status_code != 403 or _detail(response) != DEMO_READ_ONLY_DETAIL:
            wrong[f"{method} {path}"] = (response.status_code, _detail(response))
    assert len(BLOCKED) == 85 and wrong == {}  # 90 menos 4 públicas e o logout (liberado); 90 com POST /me/appointments (ADR-033)


@pytest.mark.parametrize("role", REAL_ROLES + ["TESTE_INTEGRAL"])
def test_operational_accounts_are_not_blocked_by_the_variable(read_only, as_role, client_as, role):
    real = client_as(is_demo=False) if role == "TESTE_INTEGRAL" else as_role(role, False)
    hit = [f"{m} {p}" for m, p in BLOCKED if _detail(_call(real, m, p)) == DEMO_READ_ONLY_DETAIL]
    assert hit == []


def test_the_variable_alone_decides_for_demo_accounts(monkeypatch, as_role):
    """Mesma conta e mesma escrita: bloqueada com a variável ligada, aceita com ela desligada."""
    demo = as_role("FARMACIA", True)
    monkeypatch.setattr(settings, "DEMO_READ_ONLY", True)
    blocked = demo.post(f"{API}/medication-categories", json={"name": "Categoria Leitura Demo"})
    assert blocked.status_code == 403 and _detail(blocked) == DEMO_READ_ONLY_DETAIL
    monkeypatch.setattr(settings, "DEMO_READ_ONLY", False)
    assert demo.post(f"{API}/medication-categories", json={"name": "Categoria Leitura Demo"}).status_code == 201


def test_operational_account_writes_with_read_only_on(read_only, as_role):
    real = as_role("FARMACIA", False)
    assert real.post(f"{API}/medication-categories", json={"name": "Categoria Leitura Operacional"}).status_code == 201


def test_demo_accounts_keep_reading(read_only, as_role, client_as):
    demo = client_as()
    assert demo.get(f"{API}/auth/me").json()["is_demo"] is True
    wrong = {}
    for route in main.app.routes:
        if isinstance(route, APIRoute) and "GET" in route.methods and route.path.startswith(f"{API}/"):
            response = _call(demo, "GET", route.path)
            if _detail(response) == DEMO_READ_ONLY_DETAIL:
                wrong[route.path] = response.status_code
    assert wrong == {}
    assert demo.get(f"{API}/admin/patients/").status_code == 200
    assert as_role("FARMACIA", True).get(f"{API}/medication-categories").status_code == 200


def test_demo_login_and_logout_still_work(read_only, accounts):
    email = accounts.make(is_demo=True)
    session = accounts.login(accounts.new_client(), email)  # login (público) continua funcionando
    assert session.get(f"{API}/auth/me").status_code == 200
    assert session.post(f"{API}/auth/logout").status_code == 204
    assert session.get(f"{API}/auth/me").status_code == 401  # a sessão foi encerrada


def test_demo_flag_comes_from_the_backend_session(read_only, as_role):
    """Nada enviado pelo cliente muda a decisão: corpo, cabeçalhos ou parâmetros com is_demo=false."""
    demo = as_role("ADMINISTRATIVO", True)
    response = demo.post(f"{API}/admin/patients/?is_demo=false",
                         headers={"X-Demo": "false", "X-HealthOS-Demo": "false"},
                         json={"full_name": "Paciente Forjado", "cpf": _cpf_ficticio(), "birth_date": "1990-01-01",
                               "gender": "Outro", "is_demo": False})
    assert response.status_code == 403 and _detail(response) == DEMO_READ_ONLY_DETAIL


def test_a_route_added_later_is_blocked_without_extra_code(read_only, monkeypatch, as_role):
    """Regressão: uma rota nova de escrita, só com a regra do catálogo, já nasce bloqueada para demonstração."""
    path = f"{API}/regressao-somente-leitura"

    async def nova_escrita():
        return {"ok": True}

    main.app.router.add_api_route(path, nova_escrita, methods=["POST"], dependencies=[Depends(authorize)])
    monkeypatch.setitem(route_permissions.ROUTE_RULES, ("POST", path), RouteRule(AUTHENTICATED))
    try:
        blocked = as_role("ADMINISTRATIVO", True).post(path, json={})
        assert blocked.status_code == 403 and _detail(blocked) == DEMO_READ_ONLY_DETAIL
        assert as_role("ADMINISTRATIVO", False).post(path, json={}).status_code == 200
    finally:
        main.app.router.routes[:] = [r for r in main.app.router.routes if getattr(r, "path", None) != path]
