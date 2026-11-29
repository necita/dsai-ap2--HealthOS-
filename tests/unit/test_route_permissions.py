"""Catálogo de rotas: toda rota da API declara uma permissão (SPEC autenticação, RS-10, CA-AC-03)."""
from fastapi.routing import APIRoute

import main
from app.application.services.permission_catalog import PERMISSIONS
from app.presentation.api.route_permissions import AUTHENTICATED, PUBLIC, ROUTE_RULES


def api_routes():
    return {(method, route.path) for route in main.app.routes if isinstance(route, APIRoute)
            and route.path.startswith("/api/v1/") for method in route.methods - {"HEAD"}}


def test_every_api_route_declares_a_permission():
    missing = api_routes() - ROUTE_RULES.keys()
    assert not missing, f"rotas sem permissão declarada: {sorted(missing)}"


def test_catalog_has_no_rule_for_routes_that_do_not_exist():
    assert not ROUTE_RULES.keys() - api_routes()


def test_rules_use_known_permissions_and_only_login_is_public():
    for key, rule in ROUTE_RULES.items():
        assert rule.permission in PERMISSIONS or rule.permission in (PUBLIC, AUTHENTICATED), key
        assert not rule.clinical or rule.patient_data, key
    # Lista fechada: o login e, desde a SPEC 2026-11-27, o cadastro público e a recuperação de senha.
    assert [k for k, r in ROUTE_RULES.items() if r.permission == PUBLIC] == [
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/auth/features"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/auth/password-reset/request"),
        ("POST", "/api/v1/auth/password-reset/confirm"),
    ]


def test_author_fields_are_checked_on_every_clinical_write_with_an_author():
    authors = {k: r.author for k, r in ROUTE_RULES.items() if r.author}
    assert authors == {
        ("POST", "/api/v1/patients/{patient_id}/diagnoses"): "professional_id",
        ("POST", "/api/v1/patients/{patient_id}/procedures"): "professional_id",
        ("POST", "/api/v1/patients/{patient_id}/evolutions"): "professional_id",
        ("POST", "/api/v1/clinical/notes"): "doctor_id",
        ("POST", "/api/v1/patients/{patient_id}/vital-signs"): "professional_id",
        ("POST", "/api/v1/exam-requests"): "requested_by",
        ("POST", "/api/v1/exam-requests/{request_id}/validate"): "professional_id",
        ("POST", "/api/v1/prescriptions"): "prescriber_id",
        ("POST", "/api/v1/dispensations"): "pharmacist_id",
    }


def test_every_report_has_its_own_rule_and_clinical_reports_have_no_real_role():
    from app.application.services.permission_catalog import ROLES
    from app.application.services.report_catalog import REPORTS_BY_KEY
    from app.presentation.api.route_permissions import REPORT_PATH, REPORT_RULES, rule_for

    assert REPORT_RULES.keys() == REPORTS_BY_KEY.keys()
    for key in ("consultas", "exames", "dispensacoes"):
        rule = rule_for("GET", REPORT_PATH, {"report_key": key})
        assert rule.clinical and rule.permission == "report:clinical", key
    holders = {code for code, role in ROLES.items() if "report:clinical" in role.permissions}
    assert holders <= {"TESTE_INTEGRAL", "ADMIN_SISTEMA"}  # perfil integral do conftest e o ADMIN (acesso total)
    assert rule_for("GET", REPORT_PATH, {"report_key": "inexistente"}).permission == "report:read"  # 404 no caso de uso
    assert rule_for("GET", REPORT_PATH, {"report_key": "faturas"}).permission == "finance:read"


def test_search_groups_by_role():
    import uuid
    from app.application.services.access_context import AccessContext
    from app.application.services.permission_catalog import permissions_for
    from app.presentation.api.v1.search.router import excluded_groups

    def ctx(role, demo=True):
        return AccessContext(user_id=uuid.uuid4(), session_id=uuid.uuid4(), full_name="x", email="x@x.example",
                             role=role, permissions=permissions_for(role), is_demo=demo)

    assert excluded_groups(ctx("ADMINISTRATIVO")) == {"exames"}
    assert excluded_groups(ctx("FARMACIA")) == {"exames", "faturas"}
    assert excluded_groups(ctx("MEDICO")) == {"faturas"}
    assert excluded_groups(ctx("MEDICO", demo=False)) == {"faturas"}  # produção: conta comum igual à provisionada
    assert excluded_groups(ctx("LABORATORIO")) == {"faturas"}


def test_audit_keeps_content_only_for_system_events():
    from app.application.services.audit_redaction import keeps_content
    from app.domain.events import EventType

    assert keeps_content(EventType.LOGIN_SUCCEEDED) and keeps_content("USUARIO_CRIADO")
    for clinical in (EventType.DIAGNOSIS_RECORDED, EventType.ALLERGY_RECORDED, EventType.EXAM_REQUESTED,
                     EventType.PRESCRIPTION_ISSUED, EventType.MEDICATION_DISPENSED, EventType.PATIENT_CREATED,
                     EventType.VITAL_SIGNS_RECORDED, EventType.ALERT_RAISED, EventType.INVOICE_ISSUED):
        assert not keeps_content(clinical), clinical


def test_audit_generalization_hides_patient_and_clinical_type():
    import uuid
    from datetime import datetime
    from app.application.dtos.engagement_dto import AuditEventDTO
    from app.application.services.audit_redaction import generalize_counts, generalize_event, generalize_row

    patient = uuid.uuid4()
    event = AuditEventDTO(id=uuid.uuid4(), occurred_at=datetime(2026, 11, 26), event_type="DIAGNOSTICO_REGISTRADO",
                          entity_type="Diagnóstico", entity_id=uuid.uuid4(), patient_id=patient,
                          professional_id=None, summary="Diagnóstico registrado: X.", data={"cid": "X"})
    hidden = generalize_event(event)
    assert (hidden.event_type, hidden.entity_type, hidden.entity_id, hidden.patient_id, hidden.data) == (
        "EVENTO_CLINICO", "Registro clínico", event.id, None, {})
    assert "DIAGNOSTICO" not in hidden.model_dump_json() and str(patient) not in hidden.model_dump_json()
    login = event.model_copy(update={"event_type": "LOGIN_REALIZADO", "patient_id": None})
    assert generalize_event(login) is login
    assert generalize_row({"event_type": "ALERGIA_REGISTRADA", "entity_type": "Alergia", "summary": "s"})["event_type"] == "EVENTO_CLINICO"
    assert generalize_counts({"ALERGIA_REGISTRADA": 2, "EXAME_SOLICITADO": 1, "LOGOUT": 4}) == {"EVENTO_CLINICO": 3, "LOGOUT": 4}
