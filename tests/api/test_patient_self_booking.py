"""Agendamento pelo próprio paciente (SPEC 2026-12-01-agendamento-pelo-paciente, ADR-033).

Banco descartável dos testes, com pacientes e médicos fictícios. O paciente vem da sessão; a reserva
revalida o horário contra a grade e as consultas ativas e é serializada por profissional.
"""
from datetime import date, datetime, timedelta
import itertools
import threading

import pytest

API = "/api/v1"
BOOK = f"{API}/me/appointments"
MORNING = [{"weekday": d, "start_time": "08:00", "end_time": "12:00"} for d in range(7)]
DAY = date.today() + timedelta(days=2)
_cpf = itertools.count(1)


def _cpf_ficticio() -> str:
    digits = [int(d) for d in f"5{next(_cpf):08d}"]
    for size in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(size + 1, 1, -1)))
        digits.append(0 if total % 11 < 2 else 11 - total % 11)
    return "".join(map(str, digits))


def at(hour: int, minute: int = 0, day: date = DAY) -> str:
    return datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute).isoformat()


@pytest.fixture(scope="module")
def world(client, client_as):
    def patient(name):
        r = client.post(f"{API}/admin/patients/", json={"full_name": f"{name} (fictício)", "cpf": _cpf_ficticio(),
                                                        "birth_date": "1990-02-02", "gender": "Outro"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def professional(name, kind, registry, hours=None):
        body = {"full_name": name, "professional_type": kind, "registry_number": registry}
        if hours is not None:
            body["working_hours"] = hours
        r = client.post(f"{API}/professionals", json=body)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    data = {name: patient(f"Paciente Agenda {name}") for name in ("A", "B", "C", "D", "E")}
    data["doctor"] = professional("Dra. Agenda Manhã", "MEDICO", "CRM-AGD 1", MORNING)
    data["no_hours"] = professional("Dr. Agenda Sem Grade", "MEDICO", "CRM-AGD 2")
    data["inactive"] = professional("Dr. Agenda Inativo", "MEDICO", "CRM-AGD 3", MORNING)
    assert client.patch(f"{API}/professionals/{data['inactive']}", json={"status": "INATIVO"}).status_code == 200
    data["nurse"] = professional("Enf. Agenda", "ENFERMEIRO", "COREN-AGD 1", MORNING)
    data["clients"] = {name: client_as("PACIENTE", patient_id=data[name], is_demo=False) for name in "ABCDE"}
    return data


def slots(patient, professional_id, day: date = DAY):
    r = patient.get(f"{API}/professionals/{professional_id}/availability",
                    params={"date_from": day.isoformat(), "days": 1})
    assert r.status_code == 200, r.text
    return [s["start_time"] for s in r.json()]


# ----------------------------------------------------------- médicos e horários

def test_patient_lists_only_active_doctors_without_internal_data(world):
    r = world["clients"]["A"].get(f"{API}/professionals", params={"professional_type": "MEDICO", "status": "ATIVO",
                                                                  "limit": 100})
    assert r.status_code == 200, r.text
    items = {p["id"]: p for p in r.json()["items"]}
    assert world["doctor"] in items and world["no_hours"] in items
    assert world["inactive"] not in items and world["nurse"] not in items
    assert items[world["doctor"]]["working_hours"] == [] and items[world["doctor"]]["email"] is None


def test_patient_lists_specialties_and_the_doctors_of_each(client, world):
    specialty = client.post(f"{API}/specialties", json={"name": "Dermatologia Agenda (fictícia)"})
    assert specialty.status_code == 201, specialty.text
    doctor = client.post(f"{API}/professionals", json={
        "full_name": "Dra. Agenda Dermato", "professional_type": "MEDICO", "registry_number": "CRM-AGD 9",
        "specialty_id": specialty.json()["id"], "working_hours": MORNING}).json()["id"]
    patient = world["clients"]["A"]
    names = [s["name"] for s in patient.get(f"{API}/specialties").json()]
    assert "Dermatologia Agenda (fictícia)" in names
    page = patient.get(f"{API}/professionals", params={"professional_type": "MEDICO", "status": "ATIVO", "limit": 100})
    listed = {p["id"]: p for p in page.json()["items"]}
    assert listed[doctor]["specialty_name"] == "Dermatologia Agenda (fictícia)"
    assert listed[doctor]["specialty_id"] is None  # o paciente filtra pelo nome; sem ids internos


def test_doctor_without_working_hours_has_no_slots(world):
    assert slots(world["clients"]["A"], world["no_hours"]) == []


def test_slots_for_a_date_follow_the_working_hours(world):
    offered = slots(world["clients"]["A"], world["doctor"])
    assert offered[0] == at(8) and offered[-1] == at(11, 30)
    assert all(s.startswith(DAY.isoformat()) for s in offered)
    assert at(12) not in offered and at(7, 30) not in offered


def test_busy_slots_are_not_offered(client, world):
    staff = client.post(f"{API}/appointments", json={
        "patient_id": world["B"], "professional_id": world["doctor"], "start_time": at(9)})
    assert staff.status_code == 201, staff.text
    assert at(9) not in slots(world["clients"]["A"], world["doctor"])


# ------------------------------------------------------------------ reserva

def test_valid_booking_is_linked_to_the_session_patient(world):
    r = world["clients"]["A"].post(BOOK, json={"professional_id": world["doctor"], "start_time": at(10),
                                               "reason": "  Retorno de exames  "})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["patient_id"] == world["A"] and body["professional_id"] == world["doctor"]
    assert body["status"] == "AGENDADA" and body["reason"] == "Retorno de exames"
    assert body["start_time"] == at(10) and body["duration_minutes"] == 30


def test_duplicate_booking_is_refused(world):
    for name in ("A", "B"):
        r = world["clients"][name].post(BOOK, json={"professional_id": world["doctor"], "start_time": at(10)})
        assert r.status_code == 409, (name, r.text)
        assert "não está mais disponível" in r.json()["detail"]


def test_schedule_is_updated_after_booking(world):
    patient = world["clients"]["A"]
    assert at(10) not in slots(patient, world["doctor"])
    own = patient.get(f"{API}/appointments", params={"patient_id": world["A"], "limit": 50})
    assert own.status_code == 200, own.text
    assert at(10) in [a["start_time"] for a in own.json()["items"]]


def test_patient_panel_upcoming_appointments_include_the_booking(world):
    panel = world["clients"]["A"].get(f"{API}/dashboards/patient/{world['A']}")
    assert panel.status_code == 200, panel.text
    upcoming = panel.json()
    assert at(10) in [a["start_time"] for a in upcoming["upcoming_appointments"]]
    assert upcoming["upcoming_appointments_total"] >= 1


def test_patient_cannot_see_another_patients_panel_or_appointments(world):
    patient = world["clients"]["A"]
    assert patient.get(f"{API}/dashboards/patient/{world['B']}").status_code == 403
    assert patient.get(f"{API}/appointments", params={"patient_id": world["B"]}).status_code == 403


def test_patient_cannot_hold_two_overlapping_appointments(world):
    r = world["clients"]["A"].post(f"{API}/me/appointments", json={
        "professional_id": world["doctor"], "start_time": at(10, 30)})
    assert r.status_code == 201, r.text
    other = world["clients"]["A"].post(BOOK, json={"professional_id": world["doctor"], "start_time": at(10, 30)})
    assert other.status_code == 409


def test_two_simultaneous_bookings_record_a_single_appointment(client, world):
    barrier = threading.Barrier(2)
    results = {}

    def book(name):
        barrier.wait()
        results[name] = world["clients"][name].post(BOOK, json={"professional_id": world["doctor"],
                                                                "start_time": at(11)})

    threads = [threading.Thread(target=book, args=(name,)) for name in ("C", "D")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    codes = sorted(r.status_code for r in results.values())
    assert codes == [201, 409], {k: (r.status_code, r.text) for k, r in results.items()}
    agenda = client.get(f"{API}/appointments", params={
        "professional_id": world["doctor"], "date_from": DAY.isoformat(), "date_to": DAY.isoformat(),
        "status": ["AGENDADA", "CONFIRMADA", "EM_ANDAMENTO"], "limit": 200})
    assert agenda.status_code == 200, agenda.text
    assert [a["start_time"] for a in agenda.json()["items"]].count(at(11)) == 1


@pytest.mark.parametrize("start, why", [
    (lambda: at(13), "fora da grade"),
    (lambda: at(8, 15), "desalinhado da grade"),
    (lambda: at(10, day=date.today() - timedelta(days=1)), "no passado"),
])
def test_times_outside_the_free_slots_are_refused(world, start, why):
    r = world["clients"]["E"].post(BOOK, json={"professional_id": world["doctor"], "start_time": start()})
    assert r.status_code == 409, (why, r.text)


@pytest.mark.parametrize("key, expected", [("nurse", 400), ("inactive", 400), ("no_hours", 409)])
def test_only_active_doctors_with_free_slots_accept_bookings(world, key, expected):
    r = world["clients"]["E"].post(BOOK, json={"professional_id": world[key], "start_time": at(8)})
    assert r.status_code == expected, (key, r.text)


def test_patient_cannot_choose_duration_or_type(world):
    r = world["clients"]["E"].post(BOOK, json={"professional_id": world["doctor"], "start_time": at(8),
                                               "duration_minutes": 240})
    assert r.status_code == 422


# ------------------------------------------------------------------ acesso

def test_patient_cannot_book_for_another_patient(world, db_rows):
    before = {row[0] for row in db_rows("SELECT id FROM audit_events")}
    r = world["clients"]["E"].post(BOOK, json={"professional_id": world["doctor"], "start_time": at(11, 30),
                                               "patient_id": world["B"]})
    assert r.status_code == 403, r.text
    assert at(11, 30) in slots(world["clients"]["E"], world["doctor"])  # nada foi gravado
    new = [r for r in db_rows("SELECT id, event_type, data FROM audit_events") if r[0] not in before]
    assert [r[1] for r in new] == ["ACESSO_NEGADO"]
    assert "outro_paciente" in str(new[0][2]) and world["B"] not in str(new[0][2])


def test_own_patient_id_in_the_body_is_accepted(world):
    r = world["clients"]["E"].post(BOOK, json={"professional_id": world["doctor"], "start_time": at(11, 30),
                                               "patient_id": world["E"]})
    assert r.status_code == 201, r.text
    assert r.json()["patient_id"] == world["E"]


def test_anonymous_user_gets_401(anonymous, world):
    r = anonymous.post(BOOK, json={"professional_id": world["doctor"], "start_time": at(8)})
    assert r.status_code == 401


@pytest.mark.parametrize("role, extra", [
    ("ADMINISTRATIVO", {"sector": "ADMINISTRACAO"}),
    ("FARMACIA", {"sector": "FARMACIA"}),
])
def test_roles_without_the_permission_get_403(client_as, world, role, extra):
    other = client_as(role, is_demo=False, **extra)
    r = other.post(BOOK, json={"professional_id": world["doctor"], "start_time": at(8)})
    assert r.status_code == 403, r.text


def test_admin_and_unlinked_patient_accounts_get_403(admin_client, client_as, world):
    for account in (admin_client, client_as("PACIENTE", is_demo=False)):
        r = account.post(BOOK, json={"professional_id": world["doctor"], "start_time": at(8)})
        assert r.status_code == 403, r.text
    assert at(8) in slots(world["clients"]["A"], world["doctor"])


def test_generic_booking_route_stays_closed_to_patients(world):
    r = world["clients"]["A"].post(f"{API}/appointments", json={
        "patient_id": world["A"], "professional_id": world["doctor"], "start_time": at(8)})
    assert r.status_code == 403
