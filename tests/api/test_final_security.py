"""Correções finais de segurança (2026-11-27): ADMIN total, agendamento sem vínculo automático, conversas
com dono, Farmácia com dados mínimos, painel da farmácia, cadastro público, gestão de usuários,
contas provisionadas em produção e limite de tentativas de login."""
import itertools
from types import SimpleNamespace

import pytest

from app.infrastructure.security import auth_service
from app.presentation.api import security
from config.settings import settings

API = "/api/v1"
ALL_DAY = [{"weekday": d, "start_time": "00:00", "end_time": "23:59"} for d in range(7)]
_cpf = itertools.count(1)


def _cpf_ficticio():
    digits = [int(d) for d in f"1{next(_cpf):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


@pytest.fixture(scope="module")
def world(client):
    def professional(name, kind, registry):
        r = client.post(f"{API}/professionals", json={"full_name": name, "professional_type": kind,
                                                      "registry_number": registry, "working_hours": ALL_DAY})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def patient(name):
        r = client.post(f"{API}/admin/patients/", json={"full_name": name, "cpf": _cpf_ficticio(),
                                                        "birth_date": "1966-06-06", "gender": "Outro"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    w = {"doctor": professional("Dr. Final", "MEDICO", "CRM-FIN 1"),
         "doctor2": professional("Dra. Final Dois", "MEDICO", "CRM-FIN 2"),
         "nurse": professional("Enf. Final", "ENFERMEIRO", "COREN-FIN 1"),
         "pharmacist": professional("Farm. Final", "FARMACEUTICO", "CRF-FIN 1"),
         "prescriber": professional("Dr. Prescritor Final", "MEDICO", "CRM-FIN 3"),
         "stranger": patient("Paciente Estranho Final"), "with_rx": patient("Paciente Com Receita Final"),
         "no_rx": patient("Paciente Sem Receita Final")}
    w["medication"] = client.post(f"{API}/pharmacy/medications", json={
        "name": "Losartana Final", "generic_name": "Losartana", "dosage": "50mg", "unit": "COMPRIMIDO"}).json()["id"]
    from fastapi.testclient import TestClient  # noqa: F401  (o cliente integral cria a prescrição)
    return w


@pytest.fixture(scope="module")
def accounts(client_as, world):
    return {
        "MEDICO": client_as("MEDICO", professional_id=world["doctor"], is_demo=False),
        "MEDICO2": client_as("MEDICO", professional_id=world["doctor2"], is_demo=False),
        "ENFERMAGEM": client_as("ENFERMAGEM", professional_id=world["nurse"], sector="ENFERMAGEM", is_demo=False),
        "FARMACIA": client_as("FARMACIA", professional_id=world["pharmacist"], sector="FARMACIA", is_demo=False),
        "ADMINISTRATIVO": client_as("ADMINISTRATIVO", sector="ADMINISTRACAO", is_demo=False),
        "ADMIN": client_as("ADMIN_SISTEMA", is_demo=False),
    }


# --------------------------------------------------------------- 4. agendamento sem vínculo automático

def test_doctor_cannot_create_a_link_by_scheduling(accounts, world):
    doctor, pid = accounts["MEDICO"], world["stranger"]
    booked = doctor.post(f"{API}/appointments", json={"patient_id": pid, "professional_id": world["doctor"],
                                                      "start_time": "2030-07-01T09:00:00"})
    assert booked.status_code == 403
    # Continua sem escrita clínica (a tentativa não deixou consulta nem vínculo).
    assert doctor.post(f"{API}/patients/{pid}/evolutions",
                       json={"professional_id": world["doctor"], "content": "Tentativa sem vínculo."}).status_code == 403
    assert doctor.get(f"{API}/patients/{pid}/record").status_code == 200  # leitura continua ampla
    # O setor administrativo marca o primeiro atendimento: a partir daí há vínculo legítimo.
    first = accounts["ADMINISTRATIVO"].post(f"{API}/appointments", json={
        "patient_id": pid, "professional_id": world["doctor"], "start_time": "2030-07-02T09:00:00"})
    assert first.status_code == 201, first.text
    world["appointment"] = first.json()["id"]
    assert doctor.post(f"{API}/patients/{pid}/evolutions",
                       json={"professional_id": world["doctor"], "content": "Evolução com vínculo."}).status_code == 201
    # Retorno na própria agenda, para paciente já vinculado: permitido.
    follow_up = doctor.post(f"{API}/appointments", json={"patient_id": pid, "professional_id": world["doctor"],
                                                         "start_time": "2030-07-09T09:00:00"})
    assert follow_up.status_code == 201, follow_up.text


def test_doctor_cannot_use_another_agenda(accounts, world):
    doctor2 = accounts["MEDICO2"]
    # Marcar na agenda de outro médico ou mexer numa consulta de outra agenda: recusado.
    assert accounts["MEDICO"].post(f"{API}/appointments", json={
        "patient_id": world["stranger"], "professional_id": world["doctor2"],
        "start_time": "2030-07-03T09:00:00"}).status_code == 403
    assert doctor2.post(f"{API}/appointments/{world['appointment']}/confirm").status_code == 403
    assert accounts["MEDICO"].post(f"{API}/appointments/{world['appointment']}/confirm").status_code == 200


# --------------------------------------------------------------------------- 5. conversas com dono

def test_conversations_belong_to_their_author(accounts, world):
    mine = accounts["MEDICO"].post(f"{API}/conversations", json={"title": "Dúvida do Dr. Final"})
    assert mine.status_code == 201, mine.text
    cid = mine.json()["id"]
    other = accounts["MEDICO2"]
    assert other.get(f"{API}/conversations/{cid}").status_code == 403
    assert other.post(f"{API}/conversations/{cid}/messages", json={"content": "Olá"}).status_code == 403
    assert cid not in {c["id"] for c in other.get(f"{API}/conversations", params={"limit": 100}).json()["items"]}
    assert cid in {c["id"] for c in accounts["MEDICO"].get(f"{API}/conversations", params={"limit": 100}).json()["items"]}
    # ADMIN: todas as conversas.
    assert accounts["ADMIN"].get(f"{API}/conversations/{cid}").status_code == 200
    assert cid in {c["id"] for c in accounts["ADMIN"].get(f"{API}/conversations", params={"limit": 100}).json()["items"]}


# ---------------------------------------------------------------------- 6. Farmácia com dados mínimos

@pytest.fixture(scope="module")
def prescription(client_as, world):
    prescriber = client_as(professional_id=world["prescriber"])
    r = prescriber.post(f"{API}/prescriptions", json={"patient_id": world["with_rx"], "prescriber_id": world["prescriber"],
                                                      "items": [{"medication_id": world["medication"], "dose": "1",
                                                                 "frequency": "1x", "duration_days": 30, "quantity": 30}]})
    assert r.status_code == 201, r.text
    return r.json()


def test_pharmacy_reads_only_what_dispensing_needs(accounts, world, prescription, client):
    pharmacy = accounts["FARMACIA"]
    for path in ("/patients", "/admin/patients/", f"/admin/patients/{world['with_rx']}",
                 f"/patients/{world['with_rx']}/record", "/search?q=Final", f"/patients/{world['with_rx']}/evolutions",
                 f"/admin/alerts/patient/{world['with_rx']}/active"):
        assert pharmacy.get(API + path).status_code == 403, path
    assert pharmacy.get(f"{API}/prescriptions").status_code == 200
    assert pharmacy.get(f"{API}/prescriptions/{prescription['id']}").status_code == 200
    assert pharmacy.get(f"{API}/patients/{world['with_rx']}/allergies").status_code == 200
    assert pharmacy.get(f"{API}/patients/{world['with_rx']}/medications").status_code == 200
    assert pharmacy.get(f"{API}/patients/{world['no_rx']}/allergies").status_code == 403
    alerts = pharmacy.get(f"{API}/alerts", params={"limit": 200, "category": "CLINICO"})
    assert alerts.status_code == 200
    assert {a["category"] for a in alerts.json()["items"]} <= {"ESTOQUE", "MEDICAMENTO"}
    # Dispensação: o autor é o farmacêutico da sessão.
    lot = pharmacy.post(f"{API}/stock/lots", json={"medication_id": world["medication"], "location": "FARMACIA_FINAL",
                                                   "lot_number": "FIN-1", "expiration_date": "2031-03-31", "quantity": 100})
    assert lot.status_code == 201, lot.text
    item = prescription["items"][0]["id"]
    body = {"prescription_id": prescription["id"], "location": "FARMACIA_FINAL",
            "items": [{"prescription_item_id": item, "quantity": 10}]}
    assert pharmacy.post(f"{API}/dispensations", json={**body, "pharmacist_id": world["prescriber"]}).status_code == 403
    done = pharmacy.post(f"{API}/dispensations", json={**body, "pharmacist_id": world["pharmacist"]})
    assert done.status_code == 201, done.text


def test_pharmacy_without_professional_link_cannot_dispense(client_as, world, prescription):
    """Divergência da produção: conta Farmácia sem farmacêutico vinculado não tem autor válido."""
    unlinked = client_as("FARMACIA", sector="FARMACIA", is_demo=False)
    response = unlinked.post(f"{API}/dispensations", json={
        "prescription_id": prescription["id"], "pharmacist_id": world["pharmacist"], "location": "FARMACIA_FINAL",
        "items": [{"prescription_item_id": prescription["items"][0]["id"], "quantity": 1}]})
    assert response.status_code == 403 and "autor" in response.json()["detail"]


@pytest.mark.parametrize("role, expected", [("MEDICO", 403), ("ENFERMAGEM", 403), ("ADMINISTRATIVO", 403),
                                            ("FARMACIA", 200), ("ADMIN", 200)])
def test_pharmacy_dashboard_only_for_pharmacy_and_admin(accounts, role, expected):
    assert accounts[role].get(f"{API}/dashboards/pharmacy").status_code == expected


# ------------------------------------------------------------- 3. cadastro público e gestão de usuários

def test_public_signup_is_disabled(anonymous):
    assert settings.PUBLIC_SIGNUP_ENABLED is False
    assert anonymous.get(f"{API}/auth/features").json()["signup_enabled"] is False
    password = "Senha-Forte-Cadastro-2026!"
    response = anonymous.post(f"{API}/auth/register", headers={"X-HealthOS-Request": "1"}, json={
        "account_type": "PACIENTE", "full_name": "Pessoa de Teste", "email": "pessoa.final@clinica.test",
        "cpf": _cpf_ficticio(), "phone": "(91) 98888-7777", "password": password,
        "password_confirmation": password, "fictitious_data": True})
    assert response.status_code == 403  # formulário válido, mas o cadastro público está desligado


def test_only_admin_creates_and_manages_users(accounts, world):
    body = {"full_name": "Farmacêutico Individual", "email": "farm.individual@healthos.example",
            "cpf": _cpf_ficticio(), "password": "Farmacia-Forte-2026!", "role": "FARMACIA",
            "professional_id": world["pharmacist"], "sector": "FARMACIA"}
    for role in ("MEDICO", "ADMINISTRATIVO", "FARMACIA", "ENFERMAGEM"):
        assert accounts[role].post(f"{API}/admin/users/", json=body).status_code == 403, role
    # Conta individual da farmácia criada pelo ADMIN, vinculada ao farmacêutico (correção segura proposta).
    created = accounts["ADMIN"].post(f"{API}/admin/users/", json={**body, "professional_id": None})
    assert created.status_code == 201, created.text
    uid = created.json()["id"]
    assert accounts["MEDICO"].put(f"{API}/admin/users/{uid}/role", json={"role": "ADMIN_SISTEMA"}).status_code == 403
    assert accounts["ADMIN"].patch(f"{API}/admin/users/{uid}", json={"is_active": False}).status_code == 200
    assert accounts["ADMIN"].patch(f"{API}/admin/users/{uid}", json={"is_active": True}).status_code == 200


# ---------------------------------------------------------------- provisionamento em produção

async def test_production_provisioning_creates_no_shared_accounts(client):
    from sqlalchemy import select

    from app.infrastructure.persistence.database import AsyncSessionLocal
    from app.infrastructure.persistence.models.user_model import UserModel
    async with AsyncSessionLocal() as session:
        await _provisioning_checks(session, select, UserModel)


async def _provisioning_checks(session, select, UserModel):
    from app.infrastructure.seed.access_catalog import ensure_demo_accounts
    report = await ensure_demo_accounts(session, "Compartilhada-2026-Forte", "Admin-Producao-2026", production=True)
    # Já existe ADMIN ativo no banco dos testes: nada é criado nem regravado; a senha compartilhada é ignorada.
    assert report == {}
    before = await session.scalar(select(UserModel.password_hash).where(UserModel.email == "admin.demo@healthos.example"))
    await ensure_demo_accounts(session, None, "Outra-Senha-Admin-2026", production=True)
    after = await session.scalar(select(UserModel.password_hash).where(UserModel.email == "admin.demo@healthos.example"))
    assert before == after  # a senha do ambiente não regrava a conta em produção


# --------------------------------------------------------------------- 7. limite de tentativas

def _request(xff, host="10.0.0.1"):
    return SimpleNamespace(client=SimpleNamespace(host=host), headers={"x-forwarded-for": xff} if xff else {})


def test_client_ip_uses_only_the_trusted_end_of_the_chain(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 0)
    assert security.client_ip(_request("1.2.3.4")) == "10.0.0.1"  # sem proxy confiável: ignora o cabeçalho
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    assert security.client_ip(_request("6.6.6.6, 203.0.113.7")) == "203.0.113.7"  # o cliente só inventa o começo
    assert security.client_ip(_request("lixo")) == "10.0.0.1"
    assert security.client_ip(_request(None)) == "10.0.0.1"
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert auth_service.ip_limit_enabled() is True
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 0)
    assert auth_service.ip_limit_enabled() is False
    problems = security.production_config_problems(SimpleNamespace(
        SECRET_KEY="k" * 40, ALLOWED_ORIGINS="https://x.example", COOKIE_SECURE="true", TRUSTED_PROXY_COUNT=9,
        MAIL_PROVIDER="disabled"), None)
    assert any("TRUSTED_PROXY_COUNT" in p for p in problems)


_ip = itertools.count(10)


@pytest.fixture
def own_ips(monkeypatch):
    """Cada cliente destes testes com IP próprio (proxy confiável declarado, como em produção): as
    falhas provocadas aqui não enchem o contador por IP compartilhado pelos demais testes."""
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)


def _client():
    from fastapi.testclient import TestClient

    import main
    c = TestClient(main.app)
    c.headers["X-Forwarded-For"] = f"198.51.100.{next(_ip)}"
    return c


def _login(c, email, password):
    return c.post(f"{API}/auth/login", json={"email": email, "password": password},
                  headers={"X-HealthOS-Request": "1"})


def test_known_device_is_not_locked_out_by_an_attacker(admin_client, client, own_ips):
    email, password = "usuario.limite@healthos.example", "Limite-Forte-2026!"
    created = admin_client.post(f"{API}/admin/users/", json={"full_name": "Usuário do Limite", "email": email,
                                "cpf": _cpf_ficticio(), "password": password, "role": "ADMINISTRATIVO",
                                "sector": "ADMINISTRACAO"})
    assert created.status_code == 201, created.text
    legit, attacker = _client(), _client()
    first = _login(legit, email, password)
    assert first.status_code == 200 and auth_service.DEVICE_COOKIE in first.cookies
    for _ in range(auth_service.MAX_FAILURES_PER_ACCOUNT):
        assert _login(attacker, email, "senha-errada-123").status_code == 401
    blocked = _login(attacker, email, password)  # mesmo com a senha certa: conta bloqueada para desconhecidos
    assert blocked.status_code == 429 and "Muitas tentativas" in blocked.json()["detail"]
    assert _login(legit, email, password).status_code == 200  # dispositivo conhecido: entra
    for _ in range(auth_service.MAX_FAILURES_PER_DEVICE):
        _login(legit, email, "senha-errada-123")
    assert _login(legit, email, password).status_code == 429  # e tem limite próprio


def test_lockout_message_does_not_reveal_the_email(client, own_ips):
    probe = _client()
    for email in ("nao.existe.final@healthos.example",):
        for _ in range(auth_service.MAX_FAILURES_PER_ACCOUNT):
            assert _login(probe, email, "qualquer-senha-1").json()["detail"] == auth_service.GENERIC_LOGIN_ERROR
        assert _login(probe, email, "qualquer-senha-1").json()["detail"].startswith("Muitas tentativas")
