"""Separação dos perfis e escopo assistencial (SPEC/2026-11-27-separacao-dos-perfis.md).

Mundo: pacientes L (vinculado: consulta com o médico, a psicóloga e a enfermeira das contas) e U (sem
vínculo: consulta, exame e prescrição com outro médico); Z sem nenhum exame (laboratório).
"""
import itertools

import pytest

API = "/api/v1"
ALL_DAY = [{"weekday": d, "start_time": "00:00", "end_time": "23:59"} for d in range(7)]
_cpf = itertools.count(1)


def _cpf_ficticio():
    digits = [int(d) for d in f"3{next(_cpf):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


@pytest.fixture(scope="module")
def world(client, client_as):
    def professional(name, kind, registry):
        r = client.post(f"{API}/professionals", json={"full_name": name, "professional_type": kind,
                                                      "registry_number": registry, "working_hours": ALL_DAY})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def patient(name):
        r = client.post(f"{API}/admin/patients/", json={"full_name": f"{name} (fictício)", "cpf": _cpf_ficticio(),
                                                        "birth_date": "1980-03-03", "gender": "Outro"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    w = {
        "doctor": professional("Dr. Separação", "MEDICO", "CRM-SEP 1"),
        "other_doctor": professional("Dra. Outra Agenda", "MEDICO", "CRM-SEP 2"),
        "psychologist": professional("Psic. Separação", "PSICOLOGO", "CRP-SEP 1"),
        "nurse": professional("Enf. Separação", "ENFERMEIRO", "COREN-SEP 1"),
        "pharmacist": professional("Farm. Separação", "FARMACEUTICO", "CRF-SEP 1"),
        "prescriber": professional("Dr. Prescritor Separação", "MEDICO", "CRM-SEP 3"),
        "demo_doctor": professional("Dra. Painel Separação", "MEDICO", "CRM-SEP 4"),
        "L": patient("Paciente Vinculado Separação"), "U": patient("Paciente Sem Vínculo Separação"),
        "Z": patient("Paciente Sem Exame Separação"),
    }
    appointments = {}
    for day, (pid, prof) in enumerate([("L", "doctor"), ("L", "psychologist"), ("L", "nurse"), ("U", "other_doctor")]):
        r = client.post(f"{API}/appointments", json={"patient_id": w[pid], "professional_id": w[prof],
                                                     "start_time": f"2030-03-{10 + day:02d}T09:00:00"})
        assert r.status_code == 201, r.text
        appointments[(pid, prof)] = r.json()["id"]
    w["appt_L"], w["appt_U"] = appointments[("L", "doctor")], appointments[("U", "other_doctor")]
    tsh = next(t for t in client.get(f"{API}/exam-types").json() if t["code"] == "TSH")
    w["tsh"] = tsh["id"]
    for pid in ("L", "U"):
        r = client.post(f"{API}/exam-requests", json={"patient_id": w[pid], "exam_type_id": tsh["id"]})
        assert r.status_code == 201, r.text
        w[f"exam_{pid}"] = r.json()["id"]
    medication = client.post(f"{API}/pharmacy/medications", json={
        "name": "Dipirona Separação", "generic_name": "Dipirona", "dosage": "500mg", "unit": "COMPRIMIDO"}).json()["id"]
    w["medication"] = medication
    prescriber = client_as(professional_id=w["prescriber"])  # perfil integral dos testes
    for pid in ("L", "U"):
        r = prescriber.post(f"{API}/prescriptions", json=_rx(w, pid, w["prescriber"]))
        assert r.status_code == 201, r.text
        w[f"rx_{pid}"] = r.json()["id"]
    return w


def _rx(w, pid, prescriber):
    return {"patient_id": w[pid], "prescriber_id": prescriber,
            "items": [{"medication_id": w["medication"], "dose": "1", "frequency": "1x", "duration_days": 1, "quantity": 1}]}


@pytest.fixture(scope="module")
def accounts(client_as, world):
    # Contas provisionadas (is_demo); as comuns têm o mesmo acesso (test_production_operation.py).
    return {
        "MEDICO": client_as("MEDICO", professional_id=world["doctor"]),
        "PROFISSIONAL_SAUDE": client_as("PROFISSIONAL_SAUDE", professional_id=world["psychologist"]),
        "ENFERMAGEM": client_as("ENFERMAGEM", professional_id=world["nurse"], sector="ENFERMAGEM"),
        "LABORATORIO": client_as("LABORATORIO", sector="LABORATORIO"),
        "FARMACIA": client_as("FARMACIA", professional_id=world["pharmacist"], sector="FARMACIA"),
        "ADMINISTRATIVO": client_as("ADMINISTRATIVO", sector="ADMINISTRACAO"),
        "ADMIN_SISTEMA": client_as("ADMIN_SISTEMA"),
        "PACIENTE": client_as("PACIENTE", patient_id=world["L"]),
    }


PATIENT_READS = ["/patients/{p}/record", "/patients/{p}/timeline", "/patients/{p}/evolutions",
                 "/patients/{p}/allergies", "/patients/{p}/conditions", "/patients/{p}/diagnoses",
                 "/patients/{p}/procedures", "/patients/{p}/vital-signs", "/patients/{p}/vital-signs/summary",
                 "/patients/{p}/health-score", "/patients/{p}/medications", "/dashboards/patient/{p}",
                 "/clinical/patients/{p}/history", "/clinical/patients/{p}/appointments",
                 "/patients/{p}/exams/analytes/TSH/history", "/admin/patients/{p}"]


# ------------------------------------------------------------------------------------------ médico

@pytest.mark.parametrize("path", PATIENT_READS)
def test_doctor_reads_any_patient(accounts, world, path):
    assert accounts["MEDICO"].get(API + path.format(p=world["U"])).status_code == 200, path


def test_doctor_reads_resources_of_any_patient(accounts, world):
    doctor = accounts["MEDICO"]
    for path in (f"/appointments/{world['appt_U']}", f"/exam-requests/{world['exam_U']}",
                 f"/prescriptions/{world['rx_U']}", f"/appointments?patient_id={world['U']}"):
        assert doctor.get(API + path).status_code == 200, path


def test_doctor_writes_only_for_linked_patients(accounts, world):
    doctor, me = accounts["MEDICO"], world["doctor"]
    writes = [
        ("/patients/{p}/evolutions", {"professional_id": me, "content": "Evolução fictícia."}),
        ("/patients/{p}/diagnoses", {"description": "Hipótese fictícia", "professional_id": me}),
        ("/patients/{p}/vital-signs", {"professional_id": me, "weight_kg": 70}),
        ("/patients/{p}/allergies", {"substance": "Substância fictícia", "severity": "LEVE"}),
    ]
    for path, body in writes:
        assert doctor.post(API + path.format(p=world["U"]), json=body).status_code == 403, path
    assert doctor.post(f"{API}/prescriptions", json=_rx(world, "U", me)).status_code == 403
    assert doctor.post(f"{API}/exam-requests", json={"patient_id": world["U"], "exam_type_id": world["tsh"],
                                                     "requested_by": me}).status_code == 403
    # Com vínculo: permitido.
    assert doctor.post(f"{API}/patients/{world['L']}/evolutions", json=writes[0][1]).status_code == 201
    assert doctor.post(f"{API}/prescriptions", json=_rx(world, "L", me)).status_code == 201
    # Escrita em recurso de paciente sem vínculo (pelo identificador): recusada.
    assert doctor.post(f"{API}/prescriptions/{world['rx_U']}/cancel", json={"reason": "teste"}).status_code == 403


def test_doctor_search_lists_linked_patients_first(accounts, world):
    items = accounts["MEDICO"].get(f"{API}/patients", params={"q": "Separação", "limit": 10}).json()["items"]
    ids = [item["id"] for item in items]
    assert set(ids) >= {world["L"], world["U"], world["Z"]}
    assert ids[0] == world["L"]


def test_doctor_sees_only_own_agenda(accounts, world):
    doctor = accounts["MEDICO"]
    assert doctor.get(f"{API}/appointments").status_code == 403
    assert doctor.get(f"{API}/appointments", params={"professional_id": world["other_doctor"]}).status_code == 403
    own = doctor.get(f"{API}/appointments", params={"professional_id": world["doctor"]})
    assert own.status_code == 200 and {a["professional_id"] for a in own.json()["items"]} == {world["doctor"]}


# ------------------------------------------------------------- profissional de saúde e enfermagem

SCOPED = ["PROFISSIONAL_SAUDE", "ENFERMAGEM"]


@pytest.mark.parametrize("role", SCOPED)
@pytest.mark.parametrize("path", PATIENT_READS)
def test_scoped_roles_read_only_linked_patients(accounts, world, role, path):
    account = accounts[role]
    assert account.get(API + path.format(p=world["L"])).status_code == 200, (role, path)
    assert account.get(API + path.format(p=world["U"])).status_code == 403, (role, path)


@pytest.mark.parametrize("role", SCOPED)
def test_scoped_roles_resources_by_id(accounts, world, role):
    account = accounts[role]
    for kind in ("appt", "exam", "rx"):
        base = {"appt": "/appointments/", "exam": "/exam-requests/", "rx": "/prescriptions/"}[kind]
        assert account.get(f"{API}{base}{world[f'{kind}_U']}").status_code == 403, (role, kind)
    assert account.get(f"{API}/appointments/{world['appt_L']}").status_code == 200
    assert account.get(f"{API}/exam-requests/{world['exam_L']}").status_code == 200
    assert account.get(f"{API}/prescriptions/{world['rx_L']}").status_code == 200


@pytest.mark.parametrize("role", SCOPED)
def test_scoped_roles_lists_are_filtered(accounts, world, role):
    account = accounts[role]
    patients = account.get(f"{API}/patients", params={"q": "Separação"}).json()["items"]
    assert [p["id"] for p in patients] == [world["L"]]
    for path in ("/exam-requests", "/prescriptions", "/alerts"):
        response = account.get(f"{API}{path}", params={"limit": 100})
        assert response.status_code == 200, path
        assert {item["patient_id"] for item in response.json()["items"]} <= {world["L"]}, path
    exams = account.get(f"{API}/exam-requests", params={"limit": 100}).json()["items"]
    assert world["exam_L"] in {e["id"] for e in exams} and world["exam_U"] not in {e["id"] for e in exams}
    # Filtro por paciente sem vínculo não fura o escopo.
    assert account.get(f"{API}/exam-requests", params={"patient_id": world["U"]}).json()["items"] == []
    # Listas sem filtro por conjunto: exigem o paciente vinculado.
    for path in ("/dispensations", "/conversations"):
        assert account.get(f"{API}{path}").status_code == 403, path
        assert account.get(f"{API}{path}", params={"patient_id": world["U"]}).status_code == 403, path
        assert account.get(f"{API}{path}", params={"patient_id": world["L"]}).status_code == 200, path
    # Listas e buscas gerais: fechadas.
    for path in ("/admin/patients/", "/search?q=Separa"):
        assert account.get(f"{API}{path}").status_code == 403, path


@pytest.mark.parametrize("role", SCOPED)
def test_scoped_roles_agenda(accounts, world, role):
    account = accounts[role]
    me = world["psychologist"] if role == "PROFISSIONAL_SAUDE" else world["nurse"]
    assert account.get(f"{API}/appointments").status_code == 403
    assert account.get(f"{API}/appointments", params={"professional_id": world["doctor"]}).status_code == 403
    assert account.get(f"{API}/appointments", params={"professional_id": me}).status_code == 200
    assert account.get(f"{API}/appointments", params={"patient_id": world["L"]}).status_code == 200
    assert account.get(f"{API}/appointments", params={"patient_id": world["U"]}).status_code == 403


@pytest.mark.parametrize("role", SCOPED)
def test_scoped_roles_write_only_for_linked_patients(accounts, world, role):
    account = accounts[role]
    me = world["psychologist"] if role == "PROFISSIONAL_SAUDE" else world["nurse"]
    body = {"professional_id": me, "content": "Registro fictício."}
    assert account.post(f"{API}/patients/{world['U']}/evolutions", json=body).status_code == 403
    assert account.post(f"{API}/patients/{world['U']}/vital-signs", json={"professional_id": me, "weight_kg": 70}).status_code == 403
    assert account.post(f"{API}/patients/{world['L']}/evolutions", json=body).status_code == 201
    assert account.post(f"{API}/patients/{world['L']}/vital-signs", json={"professional_id": me, "weight_kg": 71}).status_code == 201


def test_health_professional_cannot_schedule_unlinked_patient(accounts, world):
    response = accounts["PROFISSIONAL_SAUDE"].post(f"{API}/appointments", json={
        "patient_id": world["U"], "professional_id": world["psychologist"], "start_time": "2030-04-01T09:00:00"})
    assert response.status_code == 403


# ------------------------------------------------------------------------------------ laboratório

def test_lab_reads_only_the_exam_flow(accounts, world):
    lab = accounts["LABORATORIO"]
    assert lab.get(f"{API}/exam-requests").status_code == 200
    assert lab.get(f"{API}/exam-requests/{world['exam_U']}").status_code == 200
    assert lab.get(f"{API}/patients/{world['U']}/allergies").status_code == 200       # tem exame
    assert lab.get(f"{API}/patients/{world['Z']}/allergies").status_code == 403       # sem exame
    for path in ("/patients", "/admin/patients/", f"/admin/patients/{world['U']}", f"/patients/{world['U']}/record",
                 "/search?q=Separa", "/prescriptions", f"/dashboards/professional/{world['doctor']}",
                 "/appointments", f"/professionals/{world['doctor']}/activity"):
        assert lab.get(API + path).status_code == 403, path


# ------------------------------------------------------------------------ painéis e agendas

@pytest.mark.parametrize("role, own", [("MEDICO", "doctor"), ("PROFISSIONAL_SAUDE", "psychologist"),
                                       ("ENFERMAGEM", "nurse"), ("FARMACIA", "pharmacist")])
def test_professional_dashboard_and_activity_only_own(accounts, world, role, own):
    account = accounts[role]
    other = world["other_doctor"]
    assert account.get(f"{API}/professionals/{other}/activity").status_code == 403
    assert account.get(f"{API}/professionals/{world[own]}/activity").status_code == 200
    if role != "FARMACIA":  # painel do profissional
        assert account.get(f"{API}/dashboards/professional/{other}").status_code == 403


def test_demo_dashboard_of_other_professional_is_denied(client_as, world):
    demo = client_as("MEDICO", professional_id=world["demo_doctor"], is_demo=True)
    assert demo.get(f"{API}/dashboards/professional/{world['demo_doctor']}").status_code == 200
    assert demo.get(f"{API}/dashboards/professional/{world['doctor']}").status_code == 403


def test_administrative_keeps_agenda_access_explicitly(accounts, world):
    adm = accounts["ADMINISTRATIVO"]
    assert adm.get(f"{API}/appointments").status_code == 200
    assert adm.get(f"{API}/professionals/{world['doctor']}/activity").status_code == 200
    assert adm.get(f"{API}/patients/{world['U']}/record").status_code == 403


def test_admin_sees_every_profile_dashboard_and_agenda(accounts, world):
    """ADMIN: painéis e agendas de todos; os demais só os próprios (test_professional_dashboard_*)."""
    admin = accounts["ADMIN_SISTEMA"]
    for path in (f"/professionals/{world['doctor']}/activity", f"/dashboards/professional/{world['doctor']}",
                 f"/dashboards/professional/{world['nurse']}", f"/dashboards/patient/{world['U']}",
                 "/dashboards/pharmacy", "/dashboards/admin", f"/patients/{world['U']}/record", "/patients",
                 "/audit-events", f"/appointments?professional_id={world['other_doctor']}"):
        assert admin.get(API + path).status_code == 200, path


# ---------------------------------------------------------------------- farmácia e relatórios

def test_pharmacy_has_no_admin_dashboard_or_management_reports(accounts):
    pharmacy = accounts["FARMACIA"]
    assert pharmacy.get(f"{API}/dashboards/admin").status_code == 403
    assert pharmacy.get(f"{API}/reports/faturas").status_code == 403
    assert pharmacy.get(f"{API}/reports/estoque").status_code == 200
    assert pharmacy.get(f"{API}/dashboards/pharmacy").status_code == 200
    assert [r["key"] for r in pharmacy.get(f"{API}/reports").json()] == ["estoque"]


@pytest.mark.parametrize("role, keys", [
    ("ADMINISTRATIVO", {"faturas", "estoque"}),
    ("ADMIN_SISTEMA", {"consultas", "exames", "dispensacoes", "faturas", "estoque", "auditoria"}),
    ("MEDICO", None), ("PACIENTE", None), ("LABORATORIO", None), ("ENFERMAGEM", None),
])
def test_report_catalog_lists_only_allowed_reports(accounts, role, keys):
    response = accounts[role].get(f"{API}/reports")
    if keys is None:  # nenhum relatório permitido: a rota fica fechada
        assert response.status_code == 403
    else:
        assert response.status_code == 200 and {r["key"] for r in response.json()} == keys


def test_doctor_ai_summary_is_a_read(accounts, world):
    response = accounts["MEDICO"].post(f"{API}/ai/patients/{world['U']}/summary")
    assert response.status_code != 403, response.text


@pytest.mark.parametrize("role", SCOPED + ["MEDICO"])
def test_conversation_without_patient_is_allowed(accounts, world, role):
    created = accounts[role].post(f"{API}/conversations", json={"title": "Dúvida educativa (fictícia)"})
    assert created.status_code == 201, created.text
    assert accounts[role].get(f"{API}/conversations/{created.json()['id']}").status_code == 200
    with_patient = accounts[role].post(f"{API}/conversations", json={"patient_id": world["U"]})
    assert with_patient.status_code == (201 if role == "MEDICO" else 403)


# --------------------------------------------------------------------------------- alertas

@pytest.mark.parametrize("role, expected", [
    ("MEDICO", 200), ("ENFERMAGEM", 200), ("FARMACIA", 200), ("PACIENTE", 403), ("ADMINISTRATIVO", 403),
    ("LABORATORIO", 403), ("ADMIN_SISTEMA", 200),
])
def test_alert_rules_need_alert_read(accounts, role, expected):
    assert accounts[role].get(f"{API}/alerts/rules").status_code == expected


# ---------------------------------------------------------------------------------- auditoria

def test_care_scope_denials_are_audited_without_identifiers(accounts, world, client):
    accounts["ENFERMAGEM"].get(f"{API}/patients/{world['U']}/record")
    events = client.get(f"{API}/audit-events", params={"event_type": "ACESSO_NEGADO", "limit": 200}).json()["items"]
    mine = [e for e in events if e["data"].get("rota") == "GET /api/v1/patients/{patient_id}/record"
            and e["data"].get("motivo") == "sem_vinculo"]
    assert mine
    for event in mine:
        assert world["U"] not in str(event) and "Sem Vínculo" not in str(event)


# ------------------------------------------------------------------ diretório de profissionais

def test_patient_directory_shows_only_professional_information(accounts, world):
    patient = accounts["PACIENTE"]
    items = patient.get(f"{API}/professionals", params={"q": "Separação", "limit": 50}).json()["items"]
    assert items and all(p["status"] == "ATIVO" for p in items)
    for item in items:
        assert item["email"] is None and item["phone"] is None and item["working_hours"] == []
        assert item["department_id"] is None and item["specialty_id"] is None
        assert item["full_name"] and item["registry_number"]
    one = patient.get(f"{API}/professionals/{world['doctor']}").json()
    assert one["email"] is None and one["working_hours"] == []
    # Equipe continua vendo o cadastro completo.
    staff = accounts["ADMINISTRATIVO"].get(f"{API}/professionals/{world['doctor']}").json()
    assert staff["working_hours"]
