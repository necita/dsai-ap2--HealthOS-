"""Operação de produção (adequação de 2026-11-27): contas comuns, sem modo de demonstração.

Cada perfil inclui, altera e exclui só o que a função permite; o resto é 403. Nada depende de
DEMO_READ_ONLY (desligado por padrão e recusado em produção) nem da flag de conta provisionada.
"""
import itertools

import pytest

from config.settings import settings

API = "/api/v1"
ALL_DAY = [{"weekday": d, "start_time": "00:00", "end_time": "23:59"} for d in range(7)]
_cpf = itertools.count(1)


def _cpf_ficticio():
    digits = [int(d) for d in f"2{next(_cpf):08d}"]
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
                                                        "birth_date": "1970-07-07", "gender": "Outro"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    w = {"doctor": professional("Dra. Produção", "MEDICO", "CRM-PROD 1"),
         "nurse": professional("Enf. Produção", "ENFERMEIRO", "COREN-PROD 1"),
         "physio": professional("Fisio. Produção", "FISIOTERAPEUTA", "CREFITO-PROD 1"),
         "pharmacist": professional("Farm. Produção", "FARMACEUTICO", "CRF-PROD 1"),
         "linked": patient("Paciente Vinculado Produção"), "other": patient("Paciente Outro Produção")}
    for day, prof in enumerate(("doctor", "nurse", "physio")):
        r = client.post(f"{API}/appointments", json={"patient_id": w["linked"], "professional_id": w[prof],
                                                     "start_time": f"2030-05-{10 + day:02d}T09:00:00"})
        assert r.status_code == 201, r.text
    w["medication"] = client.post(f"{API}/pharmacy/medications", json={
        "name": "Amoxicilina Produção", "generic_name": "Amoxicilina", "dosage": "500mg", "unit": "COMPRIMIDO"}).json()["id"]
    w["tsh"] = next(t for t in client.get(f"{API}/exam-types").json() if t["code"] == "TSH")["id"]
    return w


@pytest.fixture(scope="module")
def ops(client_as, world):
    """Contas comuns (is_demo=False): como as criadas pelo administrador ou aprovadas no cadastro."""
    return {
        "MEDICO": client_as("MEDICO", professional_id=world["doctor"], is_demo=False),
        "ENFERMAGEM": client_as("ENFERMAGEM", professional_id=world["nurse"], sector="ENFERMAGEM", is_demo=False),
        "PROFISSIONAL_SAUDE": client_as("PROFISSIONAL_SAUDE", professional_id=world["physio"], is_demo=False),
        "FARMACIA": client_as("FARMACIA", professional_id=world["pharmacist"], sector="FARMACIA", is_demo=False),
        "LABORATORIO": client_as("LABORATORIO", sector="LABORATORIO", is_demo=False),
        "ADMINISTRATIVO": client_as("ADMINISTRATIVO", sector="ADMINISTRACAO", is_demo=False),
        "ADMIN_SISTEMA": client_as("ADMIN_SISTEMA", is_demo=False),
        "PACIENTE": client_as("PACIENTE", patient_id=world["linked"], is_demo=False),
    }


def test_no_global_read_only_mode():
    assert settings.DEMO_READ_ONLY is False


def test_doctor_clinical_workflow(ops, world):
    doctor, me, pid = ops["MEDICO"], world["doctor"], world["linked"]
    assert doctor.get(f"{API}/patients/{world['other']}/record").status_code == 200  # lê qualquer paciente
    evolution = doctor.post(f"{API}/patients/{pid}/evolutions", json={"professional_id": me, "content": "Evolução de rotina."})
    assert evolution.status_code == 201, evolution.text
    eid = evolution.json()["id"]
    assert doctor.patch(f"{API}/patients/{pid}/evolutions/{eid}", json={"content": "Evolução de rotina revisada."}).status_code == 200
    assert doctor.post(f"{API}/patients/{pid}/evolutions/{eid}/sign", json={"professional_id": me}).status_code == 200
    assert doctor.post(f"{API}/patients/{pid}/diagnoses", json={"description": "Hipótese", "professional_id": me}).status_code == 201
    rx = doctor.post(f"{API}/prescriptions", json={"patient_id": pid, "prescriber_id": me, "items": [
        {"medication_id": world["medication"], "dose": "1", "frequency": "8/8h", "duration_days": 7, "quantity": 21}]})
    assert rx.status_code == 201, rx.text
    world["rx"] = rx.json()["id"]
    exam = doctor.post(f"{API}/exam-requests", json={"patient_id": pid, "exam_type_id": world["tsh"], "requested_by": me})
    assert exam.status_code == 201, exam.text
    world["exam"] = exam.json()["id"]
    # Sem vínculo: leitura sim, escrita não.
    assert doctor.post(f"{API}/patients/{world['other']}/evolutions",
                       json={"professional_id": me, "content": "Sem vínculo."}).status_code == 403


def test_nursing_and_health_professional_write_within_scope(ops, world):
    nurse, physio = ops["ENFERMAGEM"], ops["PROFISSIONAL_SAUDE"]
    assert nurse.post(f"{API}/patients/{world['linked']}/vital-signs",
                      json={"professional_id": world["nurse"], "weight_kg": 68}).status_code == 201
    assert physio.post(f"{API}/patients/{world['linked']}/procedures",
                       json={"name": "Sessão de fisioterapia", "performed_at": "2026-11-20T10:00:00", "professional_id": world["physio"]}).status_code == 201
    for account, me in ((nurse, world["nurse"]), (physio, world["physio"])):
        assert account.post(f"{API}/patients/{world['other']}/evolutions",
                            json={"professional_id": me, "content": "Fora do escopo."}).status_code == 403
        assert account.get(f"{API}/patients/{world['other']}/record").status_code == 403
    # Operações de outra categoria: prescrever e solicitar exame.
    assert nurse.post(f"{API}/prescriptions", json={"patient_id": world["linked"], "prescriber_id": world["nurse"],
                                                    "items": []}).status_code == 403
    assert physio.post(f"{API}/exam-requests", json={"patient_id": world["linked"], "exam_type_id": world["tsh"]}).status_code == 403


def test_lab_runs_the_exam_flow(ops, world, client_as):
    lab = ops["LABORATORIO"]
    eid = world["exam"]
    assert lab.post(f"{API}/exam-requests/{eid}/collect").status_code == 200
    assert lab.post(f"{API}/exam-requests/{eid}/start-processing").status_code == 200
    assert lab.post(f"{API}/exam-requests/{eid}/results", json={"values": {"TSH": 2.1}}).status_code == 200
    assert lab.get(f"{API}/patients/{world['linked']}/record").status_code == 403
    assert lab.post(f"{API}/prescriptions", json={}).status_code == 403


def test_pharmacy_operates_stock_and_dispensing(ops, world):
    pharmacy = ops["FARMACIA"]
    lot = pharmacy.post(f"{API}/stock/lots", json={"medication_id": world["medication"], "lot_number": "LOTE-PROD-1",
                                                   "expiration_date": "2031-01-31", "quantity": 100, "location": "FARMACIA_PROD"})
    assert lot.status_code == 201, lot.text
    assert pharmacy.get(f"{API}/prescriptions/{world['rx']}").status_code == 200
    assert pharmacy.get(f"{API}/dashboards/admin").status_code == 403
    assert pharmacy.get(f"{API}/patients/{world['linked']}/record").status_code == 403
    assert pharmacy.post(f"{API}/billing/invoices", json={"patient_id": world["linked"]}).status_code == 403


def test_administrative_operations_including_deletion(ops, world):
    adm = ops["ADMINISTRATIVO"]
    pid = world["linked"]
    contact = adm.post(f"{API}/patients/{pid}/emergency-contacts",
                       json={"full_name": "Contato Produção", "relationship": "Irmã", "phone": "91999990000"})
    assert contact.status_code == 201, contact.text
    contact_id = contact.json()["emergency_contacts"][0]["id"]
    assert ops["MEDICO"].delete(f"{API}/patients/{pid}/emergency-contacts/{contact_id}").status_code == 403
    assert adm.delete(f"{API}/patients/{pid}/emergency-contacts/{contact_id}").status_code == 200
    invoice = adm.post(f"{API}/billing/invoices", json={"patient_id": pid, "invoice_number": "PROD-0001"})
    assert invoice.status_code == 201, invoice.text
    booked = adm.post(f"{API}/appointments", json={"patient_id": world["other"], "professional_id": world["doctor"],
                                                   "start_time": "2030-06-03T10:00:00"})
    assert booked.status_code == 201, booked.text
    assert adm.get(f"{API}/patients/{pid}/record").status_code == 403
    assert adm.post(f"{API}/patients/{pid}/evolutions", json={"content": "x" * 20}).status_code == 403
    assert adm.get(f"{API}/audit-events").status_code == 403


def test_admin_manages_users_and_has_full_access(ops, world):
    admin = ops["ADMIN_SISTEMA"]
    created = admin.post(f"{API}/admin/users/", json={
        "full_name": "Recepção Produção", "email": "recepcao.producao@healthos.example", "cpf": _cpf_ficticio(),
        "password": "Recepcao-Forte-2026!", "role": "ADMINISTRATIVO", "sector": "RECEPCAO"})
    assert created.status_code == 201, created.text
    uid = created.json()["id"]
    assert admin.patch(f"{API}/admin/users/{uid}", json={"phone": "91988887777"}).status_code == 200
    assert admin.delete(f"{API}/admin/users/{uid}").status_code == 204  # exclusão lógica (desativa)
    for role in ("MEDICO", "ADMINISTRATIVO", "PACIENTE"):
        assert ops[role].delete(f"{API}/admin/users/{uid}").status_code == 403, role
        assert ops[role].get(f"{API}/admin/users/").status_code == 403, role
    assert admin.get(f"{API}/audit-events").status_code == 200
    assert admin.get(f"{API}/patients/{world['linked']}/record").status_code == 200  # ADMIN: acesso total


def test_patient_reads_own_data_and_writes_nothing(ops, world):
    patient = ops["PACIENTE"]
    assert patient.get(f"{API}/patients/{world['linked']}/record").status_code == 200
    assert patient.get(f"{API}/patients/{world['other']}/record").status_code == 403
    for method, path, body in (("POST", f"/patients/{world['linked']}/evolutions", {"content": "x" * 20}),
                               ("POST", "/appointments", {"patient_id": world["linked"]}),
                               ("POST", f"/patients/{world['linked']}/emergency-contacts", {}),
                               ("DELETE", f"/patients/{world['linked']}/emergency-contacts/{world['other']}", None)):
        assert patient.request(method, API + path, json=body).status_code == 403, path


def test_patient_has_no_ai_or_scheduling(ops):
    patient = ops["PACIENTE"]
    assert patient.post(f"{API}/ai/symptoms", json={"symptoms": "dor de cabeça leve"}).status_code == 403
    assert patient.get(f"{API}/conversations").status_code == 403
