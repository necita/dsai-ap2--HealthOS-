"""Escopo do próprio paciente (adendo de 2026-11-27 à SPEC de autenticação; CA-AC-13 para o Paciente).

Com PATIENT_SCOPE_ENFORCED desligada (a Fase 2 completa ainda não existe), o papel PACIENTE só lê os
próprios dados, nas rotas de `PATIENT_SELF_ROUTES`. O paciente vem SEMPRE da sessão (`patient_id` do
perfil de acesso, gravado no banco); o que o cliente envia só é aceito se for igual a ele, e o dono de
um recurso pedido pelo identificador é conferido no banco antes de qualquer resposta.

Auditoria: ACESSO_NEGADO em toda recusa do escopo e PRONTUARIO_CONSULTADO nas leituras de conteúdo
clínico. Os eventos levam só a rota (o modelo, sem identificadores) e o motivo: nunca nome, CPF ou
conteúdo clínico. A recusa é gravada mesmo com a resposta de erro.
"""
from datetime import datetime
from typing import Optional
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext
from app.application.services.permission_catalog import PATIENT_ROLE
from app.domain.entities.laboratory import ExamStatus
from app.domain.events import DomainEvent, EventType
from app.infrastructure.events import build_publisher
from app.infrastructure.persistence.models.appointment_model import AppointmentModel
from app.infrastructure.persistence.models.billing_model import InvoiceModel
from app.infrastructure.persistence.models.clinical_monitoring_model import ExamRequestModel
from app.infrastructure.persistence.models.pharmacy_model import PrescriptionModel
from app.presentation.api.route_permissions import PATIENT_SELF_ROUTES, RouteRule

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
DENIED = "Acesso negado: o perfil Paciente só consulta os próprios dados."
NOT_FOR_PATIENTS = "Esta informação não está disponível para o perfil Paciente."
NO_LINK = "Conta de paciente sem vínculo com um cadastro de paciente."
# Tipo de recurso -> (parâmetro do caminho, coluna id, coluna do paciente)
RESOURCES = {
    "appointment": ("appointment_id", AppointmentModel.id, AppointmentModel.patient_id),
    "exam_request": ("request_id", ExamRequestModel.id, ExamRequestModel.patient_id),
    "prescription": ("prescription_id", PrescriptionModel.id, PrescriptionModel.patient_id),
    "invoice": ("invoice_id", InvoiceModel.id, InvoiceModel.patient_id),
}


def _uuid(value) -> Optional[uuid.UUID]:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


async def _audit(session: AsyncSession, context: AccessContext, event_type: EventType, summary: str,
                 data: dict, patient_id: Optional[uuid.UUID] = None) -> None:
    await build_publisher(session).publish(DomainEvent(
        event_type=event_type, occurred_at=datetime.now(), entity_type="Acesso",
        entity_id=context.user_id, summary=summary, patient_id=patient_id, data=data))


async def _deny(session: AsyncSession, context: AccessContext, route: str, reason: str, detail: str):
    await _audit(session, context, EventType.ACCESS_DENIED, "Acesso negado pelo escopo do paciente.",
                 {"rota": route, "motivo": reason})
    await session.commit()  # a recusa fica registrada mesmo com a resposta de erro
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


async def deny_patient(session: AsyncSession, context: AccessContext, route: str, reason: str,
                       detail: str = DENIED):
    """Recusa auditada do escopo do paciente para rotas próprias (ex.: POST /me/appointments, ADR-033)."""
    await _deny(session, context, route, reason, detail)


async def _resource_owner(session: AsyncSession, kind: str, request: Request) -> Optional[uuid.UUID]:
    param, id_column, patient_column = RESOURCES[kind]
    resource_id = _uuid(request.path_params.get(param))
    if resource_id is None:
        return None
    return await session.scalar(select(patient_column).where(id_column == resource_id))


async def enforce_patient_scope(request: Request, context: AccessContext, rule: RouteRule, path: str,
                                session: AsyncSession) -> None:
    """Para o papel PACIENTE: deixa passar só as leituras dos próprios dados; recusa o resto com 403."""
    method = request.method.upper()
    route = f"{method} {path}"
    own = context.patient_id
    scope = PATIENT_SELF_ROUTES.get((method, path))
    if method in UNSAFE_METHODS or scope is None:
        await _deny(session, context, route, "rota_nao_disponivel", NOT_FOR_PATIENTS)
    if own is None:
        await _deny(session, context, route, "sem_vinculo", NO_LINK)
    if scope == "path":
        allowed = _uuid(request.path_params.get("patient_id")) == own
        reason = "outro_paciente"
    elif scope == "query":
        values = request.query_params.getlist("patient_id")
        allowed = len(values) == 1 and _uuid(values[0]) == own
        reason = "outro_paciente" if values else "sem_patient_id"
    else:
        _, kind = scope
        allowed = await _resource_owner(session, kind, request) == own
        reason = "recurso_de_outro_paciente"
    if not allowed:
        await _deny(session, context, route, reason, DENIED)
    if rule.clinical:
        await _audit(session, context, EventType.MEDICAL_RECORD_VIEWED, "Prontuário consultado pelo próprio paciente.",
                     {"rota": route}, patient_id=own)


def is_patient(request: Request) -> bool:
    context = getattr(request.state, "access", None)
    return context is not None and context.role == PATIENT_ROLE


def for_viewer(exam, request: Request):
    """Exame para o Paciente: sem resultados, laudo ou validação enquanto não for liberado."""
    if not is_patient(request):
        return exam
    hidden = {"allowed_transitions": []}
    if exam.status != ExamStatus.RELEASED:
        hidden.update(results=[], has_abnormal_results=False, has_critical_results=False, result_notes=None,
                      validated_by=None, validated_by_name=None, validated_at=None)
    return exam.model_copy(update=hidden)
