"""Omissão do conteúdo dos eventos de auditoria para quem não acessa conteúdo clínico (ADR-031).

O resumo e os dados de um evento podem trazer nome do paciente, diagnóstico, alergia, exame ou
medicamento, e o tipo, a entidade e os identificadores já revelam o fato clínico ("o paciente X
teve um diagnóstico registrado"). Para quem não pode ver conteúdo clínico (na Fase 1, quem não é
conta de demonstração de um perfil clínico, como o administrador do sistema), só os eventos de
sistema abaixo saem como estão. Os demais saem generalizados: tipo EVENTO_CLINICO, entidade
"Registro clínico", sem paciente, com o próprio id do evento no lugar do id da entidade, sem
resumo e sem dados. Ficam a data e o profissional que agiu (o "quem fez e quando").
A lista é fechada: um tipo de evento novo nasce generalizado até ser incluído aqui.
"""
from typing import Any

from app.domain.events import EventType

SYSTEM_EVENT_TYPES = frozenset(t.value for t in (
    EventType.STOCK_RECEIVED, EventType.STOCK_DISCARDED, EventType.REPORT_EXPORTED,
    EventType.LOGIN_SUCCEEDED, EventType.LOGIN_FAILED, EventType.LOGIN_BLOCKED, EventType.LOGOUT,
    EventType.SESSION_EXPIRED, EventType.PASSWORD_CHANGED, EventType.USER_CREATED,
    EventType.USER_DEACTIVATED, EventType.USER_REACTIVATED, EventType.ROLE_ASSIGNED,
    EventType.ACCOUNT_REQUESTED, EventType.ACCOUNT_APPROVED, EventType.ACCOUNT_REJECTED,
    EventType.PASSWORD_RESET_REQUESTED, EventType.PASSWORD_RESET_COMPLETED,
    # Recusa do escopo do paciente: só rota e motivo. (PRONTUARIO_CONSULTADO fica de fora de propósito:
    # está ligado a um paciente e sai generalizado para quem não acessa conteúdo clínico.)
    EventType.ACCESS_DENIED,
))

CLINICAL_EVENT = "EVENTO_CLINICO"
CLINICAL_ENTITY = "Registro clínico"
REDACTED_SUMMARY = "Conteúdo omitido: evento ligado a paciente, restrito a perfis clínicos."


def _value(event_type: Any) -> Any:
    return getattr(event_type, "value", event_type)


def keeps_content(event_type: Any) -> bool:
    return _value(event_type) in SYSTEM_EVENT_TYPES


def system_event_types() -> list[EventType]:
    return [t for t in EventType if t.value in SYSTEM_EVENT_TYPES]


def generalize_event(event):
    """AuditEventDTO para quem não acessa conteúdo clínico."""
    if keeps_content(event.event_type):
        return event
    return event.model_copy(update={
        "event_type": CLINICAL_EVENT, "entity_type": CLINICAL_ENTITY, "entity_id": event.id,
        "patient_id": None, "summary": REDACTED_SUMMARY, "data": {}})


def generalize_row(row: dict[str, Any]) -> dict[str, Any]:
    """Linha do relatório de auditoria (occurred_at, event_type, entity_type, summary)."""
    if keeps_content(row.get("event_type")):
        return row
    return {**row, "event_type": CLINICAL_EVENT, "entity_type": CLINICAL_ENTITY, "summary": REDACTED_SUMMARY}


def generalize_counts(counts: dict[Any, int]) -> dict[str, int]:
    """Contagem por tipo: os tipos clínicos somam em EVENTO_CLINICO."""
    result: dict[str, int] = {}
    for event_type, total in counts.items():
        key = _value(event_type) if keeps_content(event_type) else CLINICAL_EVENT
        result[key] = result.get(key, 0) + total
    return result
