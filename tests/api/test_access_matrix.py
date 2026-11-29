"""Perfis reais (SPEC autenticação: CA-AC-12, 16, 18, 29, 30; adequação para produção de 2026-11-27).

Perfis de saúde acessam conteúdo clínico dentro do escopo assistencial (care_scope.py), com conta
provisionada ou comum. O perfil Paciente lê só os próprios dados (escopo do próprio paciente, adendo de
2026-11-27; tests/api/test_patient_isolation.py).
"""
import pytest

API = "/api/v1"


ALL_DAY = [{"weekday": d, "start_time": "00:00", "end_time": "23:59"} for d in range(7)]


@pytest.fixture(scope="module")
def world(client):
    def professional(name, kind, registry):
        response = client.post(f"{API}/professionals", json={"full_name": name, "professional_type": kind,
                                                             "registry_number": registry, "working_hours": ALL_DAY})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    patient = client.post(f"{API}/admin/patients/", json={
        "full_name": "Paciente Matriz (fictício)", "cpf": "82734691050", "birth_date": "1975-05-05", "gender": "Outro"})
    assert patient.status_code == 201, patient.text
    medication = client.post(f"{API}/pharmacy/medications", json={
        "name": "Dipirona Matriz", "generic_name": "Dipirona", "dosage": "500mg", "unit": "COMPRIMIDO"}).json()
    data = {
        "patient": patient.json()["id"], "medication": medication["id"],
        "doctor": professional("Dr. Matriz", "MEDICO", "CRM-MAT 1"),
        "doctor_real": professional("Dra. Conta Comum", "MEDICO", "CRM-MAT 2"),
        "psychologist": professional("Psic. Matriz", "PSICOLOGO", "CRP-MAT 1"),
        "nurse": professional("Enf. Matriz", "ENFERMEIRO", "COREN-MAT 1"),
        "pharmacist": professional("Farm. Matriz", "FARMACEUTICO", "CRF-MAT 1"),
    }
    # Vínculo assistencial (SPEC 2026-11-27 de separação dos perfis): consulta com cada profissional de saúde.
    for offset, key in enumerate(("doctor", "doctor_real", "psychologist", "nurse")):
        when = f"2030-02-{10 + offset:02d}T10:00:00"
        booked = client.post(f"{API}/appointments", json={"patient_id": data["patient"], "professional_id": data[key],
                                                          "start_time": when})
        assert booked.status_code == 201, booked.text
    return data


@pytest.fixture(scope="module")
def as_role(client_as, world):
    links = {
        "MEDICO": {"professional_id": world["doctor"]},
        "PROFISSIONAL_SAUDE": {"professional_id": world["psychologist"]},
        "ENFERMAGEM": {"professional_id": world["nurse"], "sector": "ENFERMAGEM"},
        "FARMACIA": {"professional_id": world["pharmacist"], "sector": "FARMACIA"},
        "LABORATORIO": {"sector": "LABORATORIO"},
        "ADMINISTRATIVO": {"sector": "ADMINISTRACAO"},
        "PACIENTE": {"patient_id": world["patient"]},
        "ADMIN_SISTEMA": {},
    }
    def factory(role, is_demo=True):
        role_links = dict(links[role])
        if role == "MEDICO" and not is_demo:  # cada profissional tem no máximo uma conta
            role_links["professional_id"] = world["doctor_real"]
        return client_as(role, is_demo=is_demo, **role_links)
    return factory


def prescription_body(world, prescriber):
    return {"patient_id": world["patient"], "prescriber_id": prescriber,
            "items": [{"medication_id": world["medication"], "dose": "1", "frequency": "1x", "duration_days": 1,
                       "quantity": 1}]}


def test_health_professional_cannot_prescribe_request_exams_or_diagnose(as_role, world, client):
    health = as_role("PROFISSIONAL_SAUDE")
    pid, me = world["patient"], world["psychologist"]
    tsh = next(t for t in client.get(f"{API}/exam-types").json() if t["code"] == "TSH")
    assert health.post(f"{API}/prescriptions", json=prescription_body(world, me)).status_code == 403
    assert health.post(f"{API}/exam-requests", json={"patient_id": pid, "exam_type_id": tsh["id"],
                                                     "requested_by": me}).status_code == 403
    assert health.post(f"{API}/patients/{pid}/diagnoses", json={"description": "Hipótese fictícia",
                                                                "professional_id": me}).status_code == 403
    assert health.post(f"{API}/dispensations", json={}).status_code == 403
    # Permitido: ler o prontuário e registrar evolução, procedimento e sinais vitais como autor.
    assert health.get(f"{API}/patients/{pid}/record").status_code == 200
    assert health.post(f"{API}/patients/{pid}/evolutions", json={
        "professional_id": me, "content": "Atendimento psicológico fictício."}).status_code == 201
    assert health.post(f"{API}/patients/{pid}/vital-signs", json={"professional_id": me, "weight_kg": 70}).status_code == 201
    # Autor diferente do profissional da sessão: recusado.
    assert health.post(f"{API}/patients/{pid}/vital-signs", json={
        "professional_id": world["doctor"], "weight_kg": 70}).status_code == 403


def test_doctor_prescribes_only_as_self(as_role, world):
    doctor = as_role("MEDICO")
    assert doctor.post(f"{API}/prescriptions", json=prescription_body(world, world["doctor"])).status_code == 201
    assert doctor.post(f"{API}/prescriptions", json=prescription_body(world, world["psychologist"])).status_code == 403


def test_clinical_content_does_not_depend_on_demo_accounts(as_role, world):
    """Produção (2026-11-27): a conta comum do médico lê o prontuário como a provisionada; o escopo
    assistencial decide, não a flag de demonstração."""
    path = f"{API}/patients/{world['patient']}/record"
    assert as_role("MEDICO", is_demo=False).get(path).status_code == 200
    assert as_role("MEDICO").get(path).status_code == 200
    assert as_role("ENFERMAGEM").get(path).status_code == 200


def test_patient_role_reads_only_its_own_data(as_role, world):
    """Escopo do próprio paciente (adendo de 2026-11-27): os próprios dados abrem; a busca geral e as
    listas sem o próprio `patient_id` continuam fechadas. Detalhes em test_patient_isolation.py."""
    patient = as_role("PACIENTE")
    for path in (f"/patients/{world['patient']}/record", f"/patients/{world['patient']}/vital-signs",
                 f"/billing/patients/{world['patient']}/summary"):
        assert patient.get(f"{API}{path}").status_code == 200, path
    for path in ("/patients", "/appointments", f"/patients/{world['patient']}/evolutions"):
        assert patient.get(f"{API}{path}").status_code == 403, path
    # A própria caixa de notificações continua disponível.
    assert patient.get(f"{API}/inbox", params={"audience": "PACIENTE",
                                               "recipient_id": world["patient"]}).status_code == 200


def test_admin_has_full_access(as_role, world):
    """Decisão de 2026-11-27: o ADMIN (ADMIN_SISTEMA) é o único perfil com acesso total."""
    admin = as_role("ADMIN_SISTEMA")
    for path in (f"/patients/{world['patient']}/record", f"/patients/{world['patient']}/evolutions", "/patients",
                 "/prescriptions", "/exam-requests", "/billing/invoices", "/search?q=ma", "/admin/users/",
                 "/audit-events", "/alerts/rules", "/dashboards/admin", "/dashboards/pharmacy",
                 f"/dashboards/patient/{world['patient']}", f"/dashboards/professional/{world['doctor']}",
                 "/appointments", "/conversations"):
        assert admin.get(f"{API}{path}").status_code == 200, path


@pytest.mark.parametrize("role, method, path, expected", [
    ("LABORATORIO", "GET", "/exam-requests", 200),
    ("LABORATORIO", "GET", "/prescriptions", 403),
    ("LABORATORIO", "GET", "/patients/{patient}/record", 403),
    ("FARMACIA", "GET", "/prescriptions", 200),
    ("FARMACIA", "GET", "/medications/stock", 200),
    ("FARMACIA", "GET", "/patients/{patient}/allergies", 200),
    ("FARMACIA", "GET", "/patients/{patient}/evolutions", 403),
    ("ADMINISTRATIVO", "GET", "/patients", 200),
    ("ADMINISTRATIVO", "GET", "/billing/summary", 200),
    ("ADMINISTRATIVO", "GET", "/patients/{patient}/record", 403),
    ("ADMINISTRATIVO", "GET", "/admin/users/", 403),
    ("ENFERMAGEM", "GET", "/patients/{patient}/vital-signs", 200),
    ("ENFERMAGEM", "GET", "/billing/summary", 403),
    ("MEDICO", "GET", "/admin/users/", 403),
    ("MEDICO", "GET", "/billing/summary", 403),
    ("PROFISSIONAL_SAUDE", "GET", "/stock/lots", 403),
])
def test_role_matrix_samples(as_role, world, role, method, path, expected):
    response = as_role(role).request(method, API + path.format(patient=world["patient"]))
    assert response.status_code == expected, (role, path, response.text)


# ---------------------------------------------------------------- relatórios, busca e auditoria
# Correção da revisão do E2: conteúdo clínico não pode sair por relatórios, busca ou auditoria.

CLINICAL_REPORTS = ("consultas", "exames", "dispensacoes")


def account_for(as_role, client_as, role, is_demo):
    if role == "FARMACIA" and not is_demo:  # o farmacêutico do `world` já tem a conta de demonstração
        return client_as("FARMACIA", is_demo=False, sector="FARMACIA")
    return as_role(role, is_demo=is_demo)


@pytest.fixture(scope="module")
def exam(client, world):
    tsh = next(t for t in client.get(f"{API}/exam-types").json() if t["code"] == "TSH")
    created = client.post(f"{API}/exam-requests", json={"patient_id": world["patient"], "exam_type_id": tsh["id"]})
    assert created.status_code == 201, created.text
    eid = created.json()["id"]
    when = "2030-01-01T09:00"
    assert client.post(f"{API}/exam-requests/{eid}/schedule", json={"scheduled_for": when}).status_code == 200
    collected = client.post(f"{API}/exam-requests/{eid}/collect")
    assert collected.status_code == 200, collected.text
    return {"id": eid, "sample_code": collected.json()["sample_code"], "name": tsh["name"]}


@pytest.mark.parametrize("role, is_demo", [
    ("ADMINISTRATIVO", True), ("ADMINISTRATIVO", False), ("FARMACIA", True),
    ("FARMACIA", False), ("MEDICO", True),  # a matriz não dá relatórios gerenciais ao médico
])
def test_clinical_reports_are_denied(as_role, client_as, world, exam, role, is_demo):
    account = account_for(as_role, client_as, role, is_demo)
    for key in CLINICAL_REPORTS:
        for fmt in ("json", "csv", "pdf"):
            response = account.get(f"{API}/reports/{key}", params={"format": fmt})
            assert response.status_code == 403, (role, key, fmt, response.status_code)
            assert "Paciente Matriz" not in response.text


def test_admin_generates_clinical_reports(as_role, exam):
    assert as_role("ADMIN_SISTEMA").get(f"{API}/reports/exames").status_code == 200


def test_full_role_still_generates_clinical_reports(client, world, exam):
    # O perfil integral dos testes tem report:clinical; nenhum perfil real tem na Fase 1.
    report = client.get(f"{API}/reports/exames", params={"start": "2026-01-01", "end": "2026-12-31"})
    assert report.status_code == 200


@pytest.mark.parametrize("role, key, expected", [
    ("ADMINISTRATIVO", "faturas", 200), ("ADMIN_SISTEMA", "faturas", 200), ("FARMACIA", "faturas", 403),
    ("FARMACIA", "estoque", 200), ("ADMINISTRATIVO", "estoque", 200), ("ADMIN_SISTEMA", "estoque", 200),
    ("ADMIN_SISTEMA", "auditoria", 200), ("ADMINISTRATIVO", "auditoria", 403), ("FARMACIA", "auditoria", 403),
    ("PACIENTE", "auditoria", 403), ("ADMIN_SISTEMA", "inexistente", 404),
])
def test_report_rules_per_report(as_role, role, key, expected):
    assert as_role(role).get(f"{API}/reports/{key}").status_code == expected


@pytest.mark.parametrize("role, is_demo", [
    ("ADMINISTRATIVO", True), ("ADMINISTRATIVO", False),
])
def test_search_hides_the_exam_group(as_role, client_as, exam, role, is_demo):
    response = account_for(as_role, client_as, role, is_demo).get(f"{API}/search", params={"q": exam["sample_code"]})
    assert response.status_code == 200
    groups = response.json()["groups"]
    assert "exames" not in {g["key"] for g in groups}
    for leaked in (exam["sample_code"], exam["name"], "Paciente Matriz"):  # "query" repete o termo buscado
        assert leaked not in str(groups), (role, leaked)


def test_clinical_demo_accounts_keep_the_exam_group(as_role, exam):
    groups = {g["key"]: g for g in as_role("MEDICO").get(f"{API}/search", params={"q": exam["sample_code"]}).json()["groups"]}
    assert groups["exames"]["items"][0]["title"] == f"{exam['sample_code']} · {exam['name']}"


@pytest.mark.parametrize("role", ["ENFERMAGEM", "LABORATORIO", "PROFISSIONAL_SAUDE", "FARMACIA"])
def test_global_search_is_closed_to_scoped_profiles(as_role, exam, role):
    """Separação dos perfis (2026-11-27): a busca global alcança pacientes sem vínculo; fica fechada."""
    assert as_role(role).get(f"{API}/search", params={"q": exam["sample_code"]}).status_code == 403


def _all_audit_events(account):
    events, offset = [], 0
    while True:
        page = account.get(f"{API}/audit-events", params={"limit": 200, "offset": offset})
        assert page.status_code == 200, page.text
        body = page.json()
        events += body["items"]
        offset += 200
        if offset >= body["total"]:
            return events, body


def test_admin_reads_the_full_audit(as_role, world):
    admin = as_role("ADMIN_SISTEMA")
    full = admin.get(f"{API}/audit-events", params={"patient_id": world["patient"], "limit": 200})
    assert full.status_code == 200 and "Paciente Matriz" in full.text


@pytest.fixture(scope="module")
def auditor(client_as):
    return client_as("TESTE_AUDITOR")


def test_non_clinical_auditor_reads_audit_without_clinical_content(auditor, client, world, exam):
    admin = auditor  # leitor da auditoria sem acesso clínico (perfil só de testes)
    patient_id = world["patient"]
    events, _ = _all_audit_events(admin)
    clinical = [e for e in events if e["event_type"] == "EVENTO_CLINICO"]
    assert clinical, "os eventos clínicos continuam listados, generalizados"
    for e in clinical:
        assert e["patient_id"] is None and e["entity_id"] == e["id"] and e["entity_type"] == "Registro clínico"
        assert e["summary"].startswith("Conteúdo omitido") and e["data"] == {}
    specific = {"PACIENTE_CRIADO", "EXAME_SOLICITADO", "AMOSTRA_COLETADA", "DIAGNOSTICO_REGISTRADO"}
    assert not specific & {e["event_type"] for e in events}
    text = str(events)
    for leaked in (patient_id, patient_id.replace("-", ""), exam["id"], "Paciente Matriz", exam["name"],
                   exam["sample_code"]):
        assert leaked not in text, leaked
    # Nenhum filtro permite inferir o paciente ou o tipo clínico.
    assert admin.get(f"{API}/audit-events", params={"patient_id": patient_id}).status_code == 403
    assert admin.get(f"{API}/audit-events", params={"event_type": "EXAME_SOLICITADO"}).status_code == 403
    by_entity = admin.get(f"{API}/audit-events", params={"entity_id": patient_id}).json()
    assert by_entity["total"] == 0  # busca por entidade só alcança eventos de sistema
    by_type = admin.get(f"{API}/audit-events", params={"entity_type": "Paciente"}).json()
    assert by_type["total"] == 0
    counts = admin.get(f"{API}/audit-events/counts").json()
    assert counts.get("EVENTO_CLINICO", 0) >= 3 and not specific & counts.keys()
    # Eventos de sistema continuam legíveis e filtráveis.
    logins = admin.get(f"{API}/audit-events", params={"event_type": "LOGIN_REALIZADO", "limit": 5}).json()["items"]
    assert logins and logins[0]["summary"].startswith("Login realizado")
    # Quem tem acesso integral (perfil de teste, conta de demonstração clínica) recebe o previsto na SPEC.
    full = client.get(f"{API}/audit-events", params={"patient_id": patient_id, "limit": 200}).json()["items"]
    assert {"PACIENTE_CRIADO", "EXAME_SOLICITADO", "AMOSTRA_COLETADA"} <= {e["event_type"] for e in full}
    assert all(e["patient_id"].replace("-", "") == patient_id.replace("-", "") for e in full)
    assert any("Paciente Matriz" in e["summary"] for e in full)
    assert "EXAME_SOLICITADO" in client.get(f"{API}/audit-events/counts").json()
    # Relatório de auditoria: mesma regra, no JSON e no CSV.
    report = admin.get(f"{API}/reports/auditoria").json()
    assert report["rows"] and not specific & {r["event_type"] for r in report["rows"]}
    assert any(r["event_type"] == "EVENTO_CLINICO" and r["entity_type"] == "Registro clínico" for r in report["rows"])
    csv = admin.get(f"{API}/reports/auditoria", params={"format": "csv"}).text
    for leaked in ("Paciente Matriz", exam["name"], "PACIENTE_CRIADO", "EXAME_SOLICITADO"):
        assert leaked not in csv and leaked not in str(report), leaked
    full_csv = client.get(f"{API}/reports/auditoria", params={"format": "csv"}).text
    assert "Paciente Matriz" in full_csv


@pytest.mark.parametrize("role, is_demo", [
    ("PACIENTE", True), ("ADMINISTRATIVO", True), ("MEDICO", True), ("MEDICO", False), ("PROFISSIONAL_SAUDE", True),
    ("ENFERMAGEM", True), ("LABORATORIO", True), ("FARMACIA", True),
])
def test_audit_is_only_for_the_system_admin(as_role, world, role, is_demo):
    """Menor privilégio (2026-11-27): audit:read só no ADMIN_SISTEMA; eventos, contagens e relatório."""
    account = as_role(role, is_demo=is_demo)
    for path in ("/audit-events", "/audit-events/counts", "/reports/auditoria"):
        assert account.get(f"{API}{path}").status_code == 403, (role, path)
    assert account.get(f"{API}/audit-events", params={"patient_id": world["patient"]}).status_code == 403


def _pdf_text(content: bytes) -> str:
    """Texto de um PDF do fpdf2 com fonte padrão (helvetica): strings `(...) Tj` dentro de fluxos
    FlateDecode. Só a biblioteca padrão, sem dependência nova."""
    import re
    import zlib

    chunks = []
    for stream in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", content, re.S):
        try:
            data = zlib.decompress(stream)
        except zlib.error:
            data = stream
        for literal in re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", data, re.S):
            text = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8)]), literal)
            text = re.sub(rb"\\(.)", rb"\1", text, flags=re.S)
            chunks.append(text.decode("latin-1"))
    return " ".join(chunks)


def _compact(text: str) -> str:
    return "".join(text.split()).casefold()  # a tabela quebra linhas dentro das células


def test_audit_pdf_uses_the_same_generalization(auditor, client, world, exam):
    admin_pdf = auditor.get(f"{API}/reports/auditoria", params={"format": "pdf"})
    assert admin_pdf.status_code == 200 and admin_pdf.content.startswith(b"%PDF")
    text = _pdf_text(admin_pdf.content)
    compact = _compact(text)
    assert "trilhadeauditoria" in compact, "a extração encontrou o texto do PDF"
    patient = world["patient"]
    leaks = [patient, patient.replace("-", ""), exam["id"], exam["id"].replace("-", ""), exam["sample_code"],
             exam["name"], "Paciente Matriz",
             # tipo específico, como código e como o rótulo que o PDF mostra na coluna "Evento"
             "PACIENTE_CRIADO", "EXAME_SOLICITADO", "AMOSTRA_COLETADA", "Paciente criado", "Exame solicitado",
             "Amostra coletada", "Paciente cadastrado:"]  # início do resumo clínico do cadastro
    for leaked in leaks:
        assert _compact(leaked) not in compact, leaked
    # Eventos clínicos aparecem generalizados; eventos de sistema continuam legíveis.
    assert _compact("Registro clínico") in compact and _compact("Conteúdo omitido") in compact
    assert _compact("Evento clinico") in compact
    assert _compact("Login realizado (perfil") in compact
    # Perfil com acesso integral: detalhes previstos na SPEC.
    full = _compact(_pdf_text(client.get(f"{API}/reports/auditoria", params={"format": "pdf"}).content))
    for detail in ("Paciente Matriz", "Paciente criado", "Exame solicitado", exam["name"]):
        assert _compact(detail) in full, detail
    assert _compact("Conteúdo omitido") not in full


def test_audit_pdf_csv_and_json_share_one_rule(monkeypatch, auditor):
    # O PDF não tem regra própria: os três formatos passam pela mesma `generalize_row` do router.
    import app.presentation.api.v1.reports.router as reports_router

    calls = []
    original = reports_router.generalize_row
    monkeypatch.setattr(reports_router, "generalize_row", lambda row: calls.append(1) or original(row))
    admin = auditor
    for fmt in ("json", "csv", "pdf"):
        calls.clear()
        assert admin.get(f"{API}/reports/auditoria", params={"format": fmt}).status_code == 200
        assert calls, fmt
