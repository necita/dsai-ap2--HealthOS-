"""Escopo do próprio paciente (adendo de 2026-11-27 à SPEC de autenticação; CA-AC-13 para o Paciente).

Paciente A × paciente B, com dados fictícios no banco descartável dos testes. Percorre todas as rotas
de PATIENT_SELF_ROUTES: A lê os próprios dados; o dado de B é recusado pela URL, pela query string e
pelo identificador do recurso; listas sem o próprio patient_id, rotas fora da lista e escritas
continuam fechadas; exames não liberados não expõem resultados; a auditoria não leva dados pessoais.
"""
from datetime import date, datetime, timedelta
import itertools
import re

import pytest

from app.presentation.api.patient_scope import DENIED, NO_LINK, NOT_FOR_PATIENTS
from app.presentation.api.route_permissions import PATIENT_SELF_ROUTES, ROUTE_RULES

API = "/api/v1"
ZERO = "00000000-0000-0000-0000-000000000000"
ALL_DAY = [{"weekday": d, "start_time": "00:00", "end_time": "23:59"} for d in range(7)]
_cpf = itertools.count(1)


def _cpf_ficticio() -> str:
    digits = [int(d) for d in f"4{next(_cpf):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


def _detail(response):
    try:
        return response.json().get("detail")
    except ValueError:
        return None


@pytest.fixture(scope="module")
def world(client, client_as):
    def patient(name):
        r = client.post(f"{API}/admin/patients/", json={"full_name": f"{name} (fictício)", "cpf": _cpf_ficticio(),
                                                        "birth_date": "1985-04-04", "gender": "Outro"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    doctor = client.post(f"{API}/professionals", json={
        "full_name": "Dr. Isolamento", "professional_type": "MEDICO", "registry_number": "CRM-ISO 1",
        "working_hours": ALL_DAY}).json()["id"]
    validator = client.post(f"{API}/professionals", json={
        "full_name": "Validador Isolamento", "professional_type": "OUTRO", "registry_number": "CRBM-ISO 1"}).json()["id"]
    medication = client.post(f"{API}/pharmacy/medications", json={
        "name": "Dipirona Isolamento", "generic_name": "Dipirona", "dosage": "500mg", "unit": "COMPRIMIDO"}).json()["id"]
    tsh = next(t for t in client.get(f"{API}/exam-types").json() if t["code"] == "TSH")
    as_doctor = client_as(professional_id=doctor)
    as_validator = client_as(professional_id=validator)
    data = {"doctor": doctor}
    for offset, name in enumerate(("A", "B", "C")):
        pid = patient(f"Paciente Isolamento {name}")
        start = datetime.combine(date.today() + timedelta(days=3 + offset), datetime.min.time()).replace(hour=10)
        appointment = client.post(f"{API}/appointments", json={
            "patient_id": pid, "professional_id": doctor, "start_time": start.isoformat()})
        assert appointment.status_code == 201, appointment.text

        def exam(release):
            eid = client.post(f"{API}/exam-requests", json={"patient_id": pid, "exam_type_id": tsh["id"]}).json()["id"]
            client.post(f"{API}/exam-requests/{eid}/collect")
            client.post(f"{API}/exam-requests/{eid}/start-processing")
            assert client.post(f"{API}/exam-requests/{eid}/results", json={"values": {"TSH": 7.5}}).status_code == 200
            if release:
                as_validator.post(f"{API}/exam-requests/{eid}/validate", json={"professional_id": validator})
                assert client.post(f"{API}/exam-requests/{eid}/release").json()["status"] == "LIBERADO"
            return eid

        prescription = as_doctor.post(f"{API}/prescriptions", json={
            "patient_id": pid, "prescriber_id": doctor,
            "items": [{"medication_id": medication, "dose": "1", "frequency": "1x", "duration_days": 1, "quantity": 1}]})
        assert prescription.status_code == 201, prescription.text
        invoice = client.post(f"{API}/billing/invoices", json={"patient_id": pid, "invoice_number": f"ISO-{name}-1"})
        assert invoice.status_code == 201, invoice.text
        data[name] = {"patient": pid, "appointment": appointment.json()["id"], "released": exam(True),
                      "pending": exam(False), "prescription": prescription.json()["id"], "invoice": invoice.json()["id"]}
    return data


@pytest.fixture(scope="module")
def patient_a(client_as, world):
    return client_as("PACIENTE", patient_id=world["A"]["patient"], is_demo=True)


RESOURCE_KEY = {"appointment": "appointment", "exam_request": "released", "prescription": "prescription",
                "invoice": "invoice"}


def _url(path, scope, owner):
    """URL da rota para os dados de `owner` (dicionário do world)."""
    url = path.replace("{patient_id}", owner["patient"]).replace("{analyte_code}", "TSH")
    if isinstance(scope, tuple):
        url = re.sub(r"\{[^}]+\}", owner[RESOURCE_KEY[scope[1]]], url)
    return url


SELF_ROUTES = sorted(PATIENT_SELF_ROUTES.items(), key=lambda item: str(item[0]))


def _params(scope, owner):
    return {"patient_id": owner["patient"]} if scope == "query" else None


# ------------------------------------------------------------------ lista fechada

def test_self_routes_are_existing_patient_data_reads():
    for (method, path), scope in PATIENT_SELF_ROUTES.items():
        rule = ROUTE_RULES[(method, path)]
        assert method == "GET" and rule.patient_data, path
        assert scope in ("path", "query") or (scope[0] == "resource" and scope[1] in RESOURCE_KEY), path
        assert (scope == "path") == ("{patient_id}" in path), path
    blocked = {"evolutions", "clinical/patients/{patient_id}/history", "timeline", "/ai/", "conversations", "alerts",
               "unbilled", "audit-events", "/search"}
    assert not [p for _, p in PATIENT_SELF_ROUTES if any(b in p for b in blocked)]


# ------------------------------------------------------------------ positivos

@pytest.mark.parametrize("route, scope", SELF_ROUTES, ids=[f"{m} {p}" for (m, p), _ in SELF_ROUTES])
def test_patient_reads_own_data(patient_a, world, route, scope):
    method, path = route
    response = patient_a.get(_url(path, scope, world["A"]), params=_params(scope, world["A"]))
    assert response.status_code == 200, (path, response.text)


def test_lists_only_return_own_records(patient_a, world):
    own = world["A"]["patient"]
    for path in ("/appointments", "/exam-requests", "/prescriptions", "/billing/invoices"):
        page = patient_a.get(f"{API}{path}", params={"patient_id": own}).json()
        items = page["items"] if isinstance(page, dict) else page
        assert items and {str(i["patient_id"]) for i in items} == {own}, path


def test_operational_patient_account_has_the_same_policy(client_as, world):
    """Contas Paciente que não são de demonstração (ex.: aprovadas pelo cadastro): mesma política."""
    patient_c = client_as("PACIENTE", patient_id=world["C"]["patient"], is_demo=False)
    assert patient_c.get(f"{API}/patients/{world['C']['patient']}/record").status_code == 200
    denied = patient_c.get(f"{API}/patients/{world['A']['patient']}/record")
    assert denied.status_code == 403 and _detail(denied) == DENIED


# ------------------------------------------------------------------ negativos: outro paciente

@pytest.mark.parametrize("route, scope", SELF_ROUTES, ids=[f"{m} {p}" for (m, p), _ in SELF_ROUTES])
def test_patient_cannot_read_another_patient(patient_a, world, route, scope):
    method, path = route
    response = patient_a.get(_url(path, scope, world["B"]), params=_params(scope, world["B"]))
    assert response.status_code == 403 and _detail(response) == DENIED, (path, response.text)


@pytest.mark.parametrize("path", sorted(p for (_, p), s in PATIENT_SELF_ROUTES.items() if s == "query"))
def test_lists_require_the_own_patient_id_exactly_once(patient_a, world, path):
    own, other = world["A"]["patient"], world["B"]["patient"]
    assert patient_a.get(f"{API}{path[len(API):]}").status_code == 403  # sem patient_id
    assert patient_a.get(path, params=[("patient_id", own), ("patient_id", other)]).status_code == 403
    assert patient_a.get(path, params=[("patient_id", other), ("patient_id", own)]).status_code == 403
    assert patient_a.get(path, params={"patient_id": "nao-e-uuid"}).status_code == 403


@pytest.mark.parametrize("path", sorted(p for (_, p), s in PATIENT_SELF_ROUTES.items() if isinstance(s, tuple)))
def test_unknown_resource_is_denied_without_revealing_existence(patient_a, path):
    response = patient_a.get(re.sub(r"\{[^}]+\}", ZERO, path))
    assert response.status_code == 403 and _detail(response) == DENIED


def test_patient_without_link_is_denied(accounts, world):
    unlinked = accounts.login(accounts.new_client(), accounts.make("PACIENTE", is_demo=False))
    response = unlinked.get(f"{API}/patients/{world['A']['patient']}/record")
    assert response.status_code == 403 and _detail(response) == NO_LINK


# ------------------------------------------------------------------ exames

def test_unreleased_exams_do_not_expose_results(patient_a, client, client_as, world):
    own = world["A"]
    listed = {e["id"]: e for e in patient_a.get(f"{API}/exam-requests", params={"patient_id": own["patient"]}).json()["items"]}
    pending, released = listed[own["pending"]], listed[own["released"]]
    assert pending["status"] != "LIBERADO"
    assert pending["results"] == [] and pending["has_abnormal_results"] is False and pending["result_notes"] is None
    assert pending["allowed_transitions"] == []
    assert released["status"] == "LIBERADO" and released["results"]
    single = patient_a.get(f"{API}/exam-requests/{own['pending']}").json()
    assert single["results"] == [] and single["has_critical_results"] is False
    # Os profissionais continuam vendo o resultado registrado (nada muda para os demais perfis).
    other = client.post(f"{API}/professionals", json={"full_name": "Dra. Isolamento 2", "professional_type": "MEDICO",
                                                      "registry_number": "CRM-ISO 2"}).json()["id"]
    doctor = client_as("MEDICO", professional_id=other, is_demo=True)
    assert doctor.get(f"{API}/exam-requests/{own['pending']}").json()["results"]


# ------------------------------------------------------------------ fora da lista e escritas

@pytest.mark.parametrize("path", [
    "/patients/{A}/evolutions", "/clinical/patients/{A}/history", "/patients/{A}/timeline",
    "/patients", "/admin/patients/", "/search?q=Isolamento", "/billing/patients/{A}/unbilled",
    "/audit-events?patient_id={A}", "/admin/alerts/patient/{A}/active", "/alerts?patient_id={A}",
    "/conversations?patient_id={A}", "/dashboards/professional/{doctor}",
])
def test_routes_outside_the_scope_stay_closed(patient_a, world, path):
    url = API + path.format(A=world["A"]["patient"], doctor=world["doctor"])
    assert patient_a.get(url).status_code == 403, path


@pytest.mark.parametrize("method, path, body", [
    ("POST", "/appointments", {}),
    ("POST", "/patients/{A}/allergies", {"substance": "Teste", "category": "OUTRO", "severity": "LEVE"}),
    ("PATCH", "/admin/patients/{A}", {"phone": "(91) 90000-0000"}),
    ("PUT", "/patients/{A}/profile", {}),
    ("POST", "/patients/{A}/emergency-contacts", {}),
    ("POST", "/appointments/{appointment}/cancel", {"reason": "teste"}),
    ("POST", "/ai/patients/{A}/summary", {}),
    ("POST", "/conversations", {}),
    ("POST", "/billing/patients/{A}/invoices", {}),
])
def test_writes_stay_blocked_for_patients(client_as, world, method, path, body):
    """Mesmo sem o modo somente leitura (contas operacionais), o Paciente não escreve."""
    patient_c = client_as("PACIENTE", patient_id=world["C"]["patient"], is_demo=False)
    url = API + path.format(A=world["C"]["patient"], appointment=world["C"]["appointment"])
    response = patient_c.request(method, url, json=body)
    assert response.status_code == 403, (path, response.text)


# ------------------------------------------------------------------ auditoria

def test_audit_records_denials_and_record_reads_without_personal_data(patient_a, world, db_rows):
    before = {row[0] for row in db_rows("SELECT id FROM audit_events")}
    patient_a.get(f"{API}/patients/{world['B']['patient']}/record")           # negado
    patient_a.get(f"{API}/patients/{world['A']['patient']}/allergies")        # leitura clínica
    patient_a.get(f"{API}/patients/{world['A']['patient']}/evolutions")       # fora da lista
    rows = [r for r in db_rows("SELECT id, event_type, summary, data, patient_id FROM audit_events") if r[0] not in before]
    kinds = [r[1] for r in rows]
    assert kinds.count("ACESSO_NEGADO") == 2 and kinds.count("PRONTUARIO_CONSULTADO") == 1
    text = " ".join(str(v) for r in rows for v in r[2:4])
    assert "outro_paciente" in text and "rota_nao_disponivel" in text and "{patient_id}" in text
    for leaked in (world["B"]["patient"], world["A"]["patient"], "Isolamento", "fictício"):
        assert leaked not in text  # rota sem identificadores, sem nomes
    viewed = next(r for r in rows if r[1] == "PRONTUARIO_CONSULTADO")
    assert str(viewed[4]).replace("-", "") == world["A"]["patient"].replace("-", "")


# ------------------------------------------------------------------ painel do paciente: contagem

def test_upcoming_appointments_count_is_the_real_total(client, client_as, world):
    """O quadro "Próximas consultas" mostra o total de consultas futuras ativas, e não o tamanho da
    lista (as 5 mais próximas). Canceladas e passadas não contam."""
    r = client.post(f"{API}/admin/patients/", json={"full_name": "Paciente Agenda Cheia (fictício)",
                                                    "cpf": _cpf_ficticio(), "birth_date": "1990-01-01", "gender": "Outro"})
    pid = r.json()["id"]
    base = datetime.combine(date.today() + timedelta(days=20), datetime.min.time())
    ids = []
    for day in range(7):
        booked = client.post(f"{API}/appointments", json={"patient_id": pid, "professional_id": world["doctor"],
                                                          "start_time": (base + timedelta(days=day, hours=9)).isoformat()})
        assert booked.status_code == 201, booked.text
        ids.append(booked.json()["id"])
    own = client_as("PACIENTE", patient_id=pid, is_demo=True)
    board = own.get(f"{API}/dashboards/patient/{pid}").json()
    assert board["upcoming_appointments_total"] == 7 and len(board["upcoming_appointments"]) == 5
    assert client.post(f"{API}/appointments/{ids[-1]}/cancel", json={"reason": "Teste de contagem (fictício)"}).status_code == 200
    assert own.get(f"{API}/dashboards/patient/{pid}").json()["upcoming_appointments_total"] == 6
