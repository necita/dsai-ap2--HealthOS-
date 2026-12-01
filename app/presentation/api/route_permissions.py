"""Permissão exigida por rota da API (ADR-031, RS-10). Negação por padrão.

Toda rota de `/api/v1` precisa estar aqui. Rota ausente devolve 403 em execução, e o teste
`tests/unit/test_route_permissions.py` falha. A chave é (método, caminho do router). A geração de
relatórios tem uma regra por relatório (`REPORT_RULES`), escolhida pelo `report_key` da URL.

- `clinical`: conteúdo clínico, só para perfis de saúde, sempre dentro do escopo assistencial e de
  função (care_scope.py).
- `patient_data`: dados de pacientes. O Paciente acessa só os próprios, pela lista fechada
  `PATIENT_SELF_ROUTES` (patient_scope.py); os demais perfis seguem care_scope.py.
- `author`: campo do corpo que identifica o autor; precisa ser o profissional (ou usuário) da
  sessão (RS-13).
"""
from dataclasses import dataclass
from typing import Optional

from app.application.services.report_catalog import REPORTS_BY_KEY

PUBLIC = "@public"            # sem sessão (login, cadastro público e recuperação de senha)
AUTHENTICATED = "@authenticated"  # qualquer sessão válida


@dataclass(frozen=True)
class RouteRule:
    permission: str
    clinical: bool = False
    patient_data: bool = False
    author: Optional[str] = None


def _c(permission, author=None):  # conteúdo clínico (sempre também dado de paciente)
    return RouteRule(permission, clinical=True, patient_data=True, author=author)


def _p(permission):  # dado de paciente não clínico
    return RouteRule(permission, patient_data=True)


def _r(permission):  # sem dado de paciente
    return RouteRule(permission)


V = "/api/v1"
ROUTE_RULES: dict[tuple[str, str], RouteRule] = {
    # Autenticação
    ("POST", f"{V}/auth/login"): _r(PUBLIC),
    ("POST", f"{V}/auth/logout"): _r(AUTHENTICATED),
    ("GET", f"{V}/auth/me"): _r(AUTHENTICATED),
    ("POST", f"{V}/auth/password"): _r(AUTHENTICATED),
    # Cadastro público e recuperação de senha (SPEC 2026-11-27): públicas, com o cabeçalho CSRF.
    ("GET", f"{V}/auth/features"): _r(PUBLIC),
    ("POST", f"{V}/auth/register"): _r(PUBLIC),
    ("POST", f"{V}/auth/password-reset/request"): _r(PUBLIC),
    ("POST", f"{V}/auth/password-reset/confirm"): _r(PUBLIC),
    ("GET", f"{V}/admin/account-requests/"): _r("user:read"),
    ("POST", f"{V}/admin/account-requests/{{request_id}}/approve"): _r("role:assign"),
    ("POST", f"{V}/admin/account-requests/{{request_id}}/reject"): _r("role:assign"),
    # Usuários (administrador do sistema)
    ("GET", f"{V}/admin/users/"): _r("user:read"),
    ("POST", f"{V}/admin/users/"): _r("user:write"),
    ("PATCH", f"{V}/admin/users/{{user_id}}"): _r("user:write"),
    ("DELETE", f"{V}/admin/users/{{user_id}}"): _r("user:write"),
    ("PUT", f"{V}/admin/users/{{user_id}}/role"): _r("role:assign"),
    # Pacientes (cadastro legado e busca)
    ("GET", f"{V}/admin/patients/"): _p("patient:read"),
    ("POST", f"{V}/admin/patients/"): _p("patient:write"),
    ("GET", f"{V}/admin/patients/{{patient_id}}"): _p("patient:read"),
    ("PATCH", f"{V}/admin/patients/{{patient_id}}"): _p("patient:write"),
    ("GET", f"{V}/patients"): _p("patient:read"),
    ("PUT", f"{V}/patients/{{patient_id}}/profile"): _p("patient_profile:write"),
    ("POST", f"{V}/patients/{{patient_id}}/emergency-contacts"): _p("patient_profile:write"),
    ("DELETE", f"{V}/patients/{{patient_id}}/emergency-contacts/{{contact_id}}"): _p("patient_profile:write"),
    # Prontuário
    ("GET", f"{V}/patients/{{patient_id}}/record"): _c("record:read"),
    ("GET", f"{V}/patients/{{patient_id}}/timeline"): _c("record:read"),
    ("GET", f"{V}/patients/{{patient_id}}/allergies"): _c("allergy:read"),
    ("POST", f"{V}/patients/{{patient_id}}/allergies"): _c("record:write"),
    ("POST", f"{V}/patients/{{patient_id}}/allergies/{{allergy_id}}/resolve"): _c("record:write"),
    ("GET", f"{V}/patients/{{patient_id}}/conditions"): _c("record:read"),
    ("POST", f"{V}/patients/{{patient_id}}/conditions"): _c("record:write"),
    ("PATCH", f"{V}/patients/{{patient_id}}/conditions/{{condition_id}}/status"): _c("record:write"),
    ("GET", f"{V}/patients/{{patient_id}}/diagnoses"): _c("record:read"),
    ("POST", f"{V}/patients/{{patient_id}}/diagnoses"): _c("diagnosis:write", author="professional_id"),
    ("POST", f"{V}/patients/{{patient_id}}/diagnoses/{{diagnosis_id}}/confirm"): _c("diagnosis:write"),
    ("POST", f"{V}/patients/{{patient_id}}/diagnoses/{{diagnosis_id}}/rule-out"): _c("diagnosis:write"),
    ("GET", f"{V}/patients/{{patient_id}}/procedures"): _c("record:read"),
    ("POST", f"{V}/patients/{{patient_id}}/procedures"): _c("procedure:write", author="professional_id"),
    ("GET", f"{V}/patients/{{patient_id}}/evolutions"): _c("record:read"),
    ("POST", f"{V}/patients/{{patient_id}}/evolutions"): _c("evolution:write", author="professional_id"),
    ("PATCH", f"{V}/patients/{{patient_id}}/evolutions/{{evolution_id}}"): _c("evolution:write"),
    ("POST", f"{V}/patients/{{patient_id}}/evolutions/{{evolution_id}}/sign"): _c("evolution:sign"),
    ("GET", f"{V}/patients/{{patient_id}}/health-score"): _c("record:read"),
    ("GET", f"{V}/patients/{{patient_id}}/medications"): _c("prescription:read"),
    # Notas clínicas e agenda legadas
    ("POST", f"{V}/clinical/notes"): _c("evolution:write", author="doctor_id"),
    ("PATCH", f"{V}/clinical/notes/{{note_id}}"): _c("evolution:write"),
    ("PATCH", f"{V}/clinical/notes/{{note_id}}/finalize"): _c("evolution:sign"),
    ("GET", f"{V}/clinical/patients/{{patient_id}}/history"): _c("record:read"),
    ("GET", f"{V}/clinical/patients/{{patient_id}}/appointments"): _p("appointment:read"),
    ("GET", f"{V}/clinical/availability"): _r("appointment:read"),
    ("POST", f"{V}/clinical/availability"): _r("professional:write"),
    ("POST", f"{V}/clinical/schedule"): _p("appointment:write"),
    # Sinais vitais e laboratório
    ("GET", f"{V}/patients/{{patient_id}}/vital-signs"): _c("vitals:read"),
    ("POST", f"{V}/patients/{{patient_id}}/vital-signs"): _c("vitals:write", author="professional_id"),
    ("GET", f"{V}/patients/{{patient_id}}/vital-signs/summary"): _c("vitals:read"),
    ("GET", f"{V}/patients/{{patient_id}}/exams/analytes/{{analyte_code}}/history"): _c("exam:read"),
    ("GET", f"{V}/exam-types"): _r(AUTHENTICATED),
    ("GET", f"{V}/laboratories"): _r(AUTHENTICATED),
    ("GET", f"{V}/exam-requests"): _c("exam:read"),
    ("POST", f"{V}/exam-requests"): _c("exam:request", author="requested_by"),
    ("GET", f"{V}/exam-requests/{{request_id}}"): _c("exam:read"),
    ("POST", f"{V}/exam-requests/{{request_id}}/cancel"): _c("exam:request"),
    ("POST", f"{V}/exam-requests/{{request_id}}/schedule"): _c("exam:collect"),
    ("POST", f"{V}/exam-requests/{{request_id}}/collect"): _c("exam:collect"),
    ("POST", f"{V}/exam-requests/{{request_id}}/start-processing"): _c("exam:process"),
    ("POST", f"{V}/exam-requests/{{request_id}}/results"): _c("exam:process"),
    ("POST", f"{V}/exam-requests/{{request_id}}/validate"): _c("exam:release", author="professional_id"),
    ("POST", f"{V}/exam-requests/{{request_id}}/return"): _c("exam:release"),
    ("POST", f"{V}/exam-requests/{{request_id}}/release"): _c("exam:release"),
    # Farmácia: prescrição e dispensação
    ("GET", f"{V}/prescriptions"): _c("prescription:read"),
    ("POST", f"{V}/prescriptions"): _c("prescription:write", author="prescriber_id"),
    ("GET", f"{V}/prescriptions/{{prescription_id}}"): _c("prescription:read"),
    ("POST", f"{V}/prescriptions/{{prescription_id}}/cancel"): _c("prescription:write"),
    ("POST", f"{V}/prescriptions/{{prescription_id}}/items/{{item_id}}/{{action}}"): _c("prescription:write"),
    ("GET", f"{V}/dispensations"): _c("prescription:read"),
    ("POST", f"{V}/dispensations"): _c("dispensation:write", author="pharmacist_id"),
    # Farmácia: estoque (sem dado de paciente)
    ("GET", f"{V}/medications/stock"): _r("stock:read"),
    ("PUT", f"{V}/medications/{{medication_id}}/details"): _r("stock:write"),
    ("GET", f"{V}/medication-categories"): _r(AUTHENTICATED),
    ("POST", f"{V}/medication-categories"): _r("stock:write"),
    ("GET", f"{V}/stock/lots"): _r("stock:read"),
    ("POST", f"{V}/stock/lots"): _r("stock:write"),
    ("POST", f"{V}/stock/lots/{{lot_id}}/discard"): _r("stock:write"),
    ("GET", f"{V}/stock/movements"): _r("stock:read"),
    ("GET", f"{V}/pharmacy/critical-stock"): _r("stock:read"),
    ("POST", f"{V}/pharmacy/medications"): _r("stock:write"),
    ("POST", f"{V}/pharmacy/inventory/{{medication_id}}/{{location_id}}"): _r("stock:write"),
    ("POST", f"{V}/pharmacy/dispense/{{medication_id}}/{{location_id}}"): _r("stock:write"),
    # Consultas
    ("GET", f"{V}/appointments"): _p("appointment:read"),
    ("POST", f"{V}/appointments"): _p("appointment:write"),
    ("GET", f"{V}/appointments/{{appointment_id}}"): _p("appointment:read"),
    ("POST", f"{V}/appointments/{{appointment_id}}/confirm"): _p("appointment:write"),
    ("POST", f"{V}/appointments/{{appointment_id}}/start"): _p("appointment:write"),
    ("POST", f"{V}/appointments/{{appointment_id}}/complete"): _p("appointment:write"),
    ("POST", f"{V}/appointments/{{appointment_id}}/cancel"): _p("appointment:write"),
    ("POST", f"{V}/appointments/{{appointment_id}}/no-show"): _p("appointment:write"),
    ("POST", f"{V}/appointments/{{appointment_id}}/reschedule"): _p("appointment:write"),
    ("GET", f"{V}/professionals/{{professional_id}}/availability"): _r("appointment:read"),
    # Autoatendimento do paciente (ADR-033): sem patient_data porque o paciente não vem do cliente;
    # a rota confere o papel PACIENTE, o vínculo e o patient_id opcional do corpo.
    ("POST", f"{V}/me/appointments"): _r("appointment:self_book"),
    # Profissionais e estrutura
    ("GET", f"{V}/professionals"): _r("professional:read"),
    ("POST", f"{V}/professionals"): _r("professional:write"),
    ("GET", f"{V}/professionals/{{professional_id}}"): _r("professional:read"),
    ("PATCH", f"{V}/professionals/{{professional_id}}"): _r("professional:write"),
    ("PUT", f"{V}/professionals/{{professional_id}}/working-hours"): _r("professional:write"),
    ("GET", f"{V}/professionals/{{professional_id}}/activity"): _p("professional:read"),
    ("GET", f"{V}/departments"): _r(AUTHENTICATED),
    ("POST", f"{V}/departments"): _r("professional:write"),
    ("GET", f"{V}/specialties"): _r(AUTHENTICATED),
    ("POST", f"{V}/specialties"): _r("professional:write"),
    # Alertas
    ("POST", f"{V}/admin/alerts/"): _c("alert:write"),
    ("GET", f"{V}/admin/alerts/patient/{{patient_id}}/active"): _c("alert:read"),
    ("GET", f"{V}/alerts"): _c("alert:read"),
    ("GET", f"{V}/alerts/rules"): _r("alert:read"),
    ("GET", f"{V}/alerts/summary"): _r("alert:read"),
    ("POST", f"{V}/alerts/evaluate"): _c("alert:write"),
    ("POST", f"{V}/alerts/{{alert_id}}/acknowledge"): _c("alert:write"),
    ("POST", f"{V}/alerts/{{alert_id}}/resolve"): _c("alert:write"),
    # Notificações (destinatário sempre o da sessão)
    ("GET", f"{V}/inbox"): _r("inbox:read"),
    ("GET", f"{V}/inbox/counts"): _r("inbox:read"),
    ("POST", f"{V}/inbox/mark-all-read"): _r("inbox:read"),
    ("POST", f"{V}/inbox/{{notification_id}}/{{action}}"): _r("inbox:read"),
    ("GET", f"{V}/notifications/me"): _r("inbox:read"),
    ("POST", f"{V}/notifications/send"): _p("notification:send"),
    ("PATCH", f"{V}/notifications/{{notification_id}}/read"): _p("notification:send"),
    # Auditoria: só o administrador do sistema tem audit:read (menor privilégio, SPEC 2026-11-27 de
    # separação dos perfis). O resumo e os dados dos
    # eventos ligados a pacientes só aparecem para quem acessa conteúdo clínico (ver audit_redaction).
    ("GET", f"{V}/audit-events"): _p("audit:read"),
    ("GET", f"{V}/audit-events/counts"): _r("audit:read"),
    # Painéis
    ("GET", f"{V}/dashboards/admin"): _r("report:read"),
    ("GET", f"{V}/dashboards/pharmacy"): _r("stock:write"),
    ("GET", f"{V}/dashboards/patient/{{patient_id}}"): _c("record:read"),
    ("GET", f"{V}/dashboards/professional/{{professional_id}}"): _c("dashboard:read"),
    # Assistente de IA
    ("GET", f"{V}/ai/status"): _r(AUTHENTICATED),
    ("GET", f"{V}/ai/harness"): _r("system:monitor"),
    ("POST", f"{V}/ai/symptoms"): _r("ai:use"),
    ("POST", f"{V}/ai/patients/{{patient_id}}/summary"): _c("ai:use"),
    ("POST", f"{V}/ai/patients/{{patient_id}}/insights"): _c("ai:use"),
    ("POST", f"{V}/ai/exams/{{exam_id}}/analysis"): _c("ai:use"),
    ("GET", f"{V}/conversations"): _c("ai:use"),
    ("POST", f"{V}/conversations"): _c("ai:use"),
    ("GET", f"{V}/conversations/{{conversation_id}}"): _c("ai:use"),
    ("POST", f"{V}/conversations/{{conversation_id}}/messages"): _c("ai:use"),
    ("POST", f"{V}/conversations/{{conversation_id}}/archive"): _c("ai:use"),
    # Financeiro
    ("GET", f"{V}/billing/prices"): _r("finance:read"),
    ("GET", f"{V}/billing/summary"): _r("finance:read"),
    ("GET", f"{V}/billing/invoices"): _p("finance:read"),
    ("POST", f"{V}/billing/invoices"): _p("finance:write"),
    ("GET", f"{V}/billing/invoices/{{invoice_id}}"): _p("finance:read"),
    ("POST", f"{V}/billing/invoices/{{invoice_id}}/charges"): _p("finance:write"),
    ("POST", f"{V}/billing/invoices/{{invoice_id}}/finalize"): _p("finance:write"),
    ("POST", f"{V}/billing/invoices/{{invoice_id}}/issue"): _p("finance:write"),
    ("POST", f"{V}/billing/invoices/{{invoice_id}}/pay"): _p("finance:write"),
    ("POST", f"{V}/billing/invoices/{{invoice_id}}/payments"): _p("finance:write"),
    ("POST", f"{V}/billing/invoices/{{invoice_id}}/cancel"): _p("finance:write"),
    ("POST", f"{V}/billing/patients/{{patient_id}}/invoices"): _p("finance:write"),
    ("GET", f"{V}/billing/patients/{{patient_id}}/summary"): _p("finance:read"),
    ("GET", f"{V}/billing/patients/{{patient_id}}/unbilled"): _p("finance:read"),
    # Relatórios e busca
    # Catálogo: cada perfil recebe só os relatórios que pode gerar (filtrado no endpoint).
    ("GET", f"{V}/reports"): _r(AUTHENTICATED),
    # Substituída pela regra do relatório pedido (REPORT_RULES); fica aqui para a cobertura do catálogo.
    ("GET", f"{V}/reports/{{report_key}}"): _r("report:read"),
    ("GET", f"{V}/search"): _p("search:use"),
}


# Escopo do próprio paciente (SPEC de autenticação, adendo de 2026-11-27; CA-AC-13 para o perfil
# Paciente). Lista FECHADA de leituras que o papel PACIENTE pode fazer sobre os próprios dados, com
# PATIENT_SCOPE_ENFORCED ainda desligada. O paciente vem sempre da sessão (`patient_id` do perfil de
# acesso); o que o cliente envia só é aceito se for igual a ele:
# - "path": o `{patient_id}` da URL;
# - "query": o `?patient_id=` (obrigatório, uma única vez);
# - ("resource", tipo): o recurso pedido pelo identificador, conferido no banco antes da resposta.
# Fora desta lista (evoluções, histórico clínico, linha do tempo, alertas, IA, buscas e toda escrita),
# o Paciente recebe 403. O agendamento para si é a rota própria POST /me/appointments (ADR-033).
PATIENT_SELF_ROUTES: dict[tuple[str, str], object] = {
    # Dados cadastrais
    ("GET", f"{V}/admin/patients/{{patient_id}}"): "path",
    # Prontuário autorizado: resumo, alergias, condições, diagnósticos, procedimentos, sinais vitais,
    # exames liberados e medicações
    ("GET", f"{V}/patients/{{patient_id}}/record"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/allergies"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/conditions"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/diagnoses"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/procedures"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/vital-signs"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/vital-signs/summary"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/health-score"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/medications"): "path",
    ("GET", f"{V}/patients/{{patient_id}}/exams/analytes/{{analyte_code}}/history"): "path",
    ("GET", f"{V}/dashboards/patient/{{patient_id}}"): "path",
    # Consultas e agendamentos
    ("GET", f"{V}/clinical/patients/{{patient_id}}/appointments"): "path",
    ("GET", f"{V}/appointments"): "query",
    ("GET", f"{V}/appointments/{{appointment_id}}"): ("resource", "appointment"),
    # Exames (resultados só dos liberados; ver patient_scope.for_viewer)
    ("GET", f"{V}/exam-requests"): "query",
    ("GET", f"{V}/exam-requests/{{request_id}}"): ("resource", "exam_request"),
    # Prescrições e dispensações
    ("GET", f"{V}/prescriptions"): "query",
    ("GET", f"{V}/prescriptions/{{prescription_id}}"): ("resource", "prescription"),
    ("GET", f"{V}/dispensations"): "query",
    # Financeiro: só o resumo e as faturas do próprio paciente
    ("GET", f"{V}/billing/patients/{{patient_id}}/summary"): "path",
    ("GET", f"{V}/billing/invoices"): "query",
    ("GET", f"{V}/billing/invoices/{{invoice_id}}"): ("resource", "invoice"),
}


REPORT_PATH = f"{V}/reports/{{report_key}}"

# Regra de cada relatório (report_catalog.REPORTS). Relatório existente sem regra: 403.
REPORT_RULES: dict[str, RouteRule] = {
    # Paciente com profissional, exame ou medicamento: conteúdo clínico, sem perfil na Fase 1.
    "consultas": _c("report:clinical"),
    "exames": _c("report:clinical"),
    "dispensacoes": _c("report:clinical"),
    # Nome do paciente com valores: só o financeiro (Administrativo).
    "faturas": _p("finance:read"),
    # Sem dados de pacientes.
    "estoque": _r("report:stock"),
    # Mesma regra e mesma omissão de /audit-events.
    "auditoria": _p("audit:read"),
}
# Chave que não existe: a regra geral deixa o caso de uso responder 404.
_UNKNOWN_REPORT = _r("report:read")


def rule_for(method: str, path: str, path_params: Optional[dict] = None) -> Optional[RouteRule]:
    if method.upper() == "GET" and path == REPORT_PATH:
        key = (path_params or {}).get("report_key")
        if key in REPORT_RULES:
            return REPORT_RULES[key]
        return None if key in REPORTS_BY_KEY else _UNKNOWN_REPORT
    return ROUTE_RULES.get((method.upper(), path))
