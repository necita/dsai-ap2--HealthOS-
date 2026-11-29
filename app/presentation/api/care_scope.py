"""Escopo assistencial dos perfis de saúde (SPEC/2026-11-27-separacao-dos-perfis.md).

Aplicado por `authorize` aos perfis que não são Paciente, depois da permissão do perfil e do bloqueio
da Fase 1. O paciente-alvo vem do caminho, da query string, do corpo ou do dono do recurso pedido
(conferido no banco); nunca de algo que o cliente afirme sobre si.

- Vínculo assistencial: o paciente tem consulta (não cancelada) com o profissional da sessão. É a única
  relação registrada no sistema hoje; não há cadastro de equipes.
- MEDICO: lê dados de qualquer paciente; ESCRITA clínica só com vínculo.
- PROFISSIONAL_SAUDE e ENFERMAGEM: leitura e escrita só de pacientes vinculados. Listas sem paciente
  chegam filtradas aos vinculados (`request.state.care_patient_ids`, aplicado pelo endpoint);
  rota de dados de paciente sem alvo identificável e fora das listas filtradas: 403.
- LABORATORIO: só o fluxo de exames (lista fechada `LAB_ROUTES`); alergias e histórico de analitos
  apenas de pacientes com exame não cancelado.
- Agenda e painel de profissional: cada profissional consulta só os próprios. Autorização explícita:
  a permissão `agenda:all` (Administrativo, que organiza agendas e cadastros).

Toda recusa grava ACESSO_NEGADO (rota modelo e motivo, sem identificadores) antes da resposta.
"""
from datetime import datetime
from typing import Optional
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext
from app.domain.events import DomainEvent, EventType
from app.infrastructure.events import build_publisher
from app.infrastructure.persistence.models.appointment_model import AppointmentModel
from app.infrastructure.persistence.models.assistant_model import ConversationModel, ConversationOwnerModel
from app.infrastructure.persistence.models.billing_model import InvoiceModel
from app.infrastructure.persistence.models.clinical_model import ClinicalNoteModel
from app.infrastructure.persistence.models.clinical_monitoring_model import ExamRequestModel
from app.infrastructure.persistence.models.engagement_model import SystemAlertModel
from app.infrastructure.persistence.models.pharmacy_model import PrescriptionModel
from app.presentation.api.route_permissions import RouteRule

V = "/api/v1"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MEDICO, PROFISSIONAL, ENFERMAGEM = "MEDICO", "PROFISSIONAL_SAUDE", "ENFERMAGEM"
LABORATORIO, FARMACIA = "LABORATORIO", "FARMACIA"
CARE_ROLES = frozenset({MEDICO, PROFISSIONAL, ENFERMAGEM})
SCOPED_ROLES = frozenset({PROFISSIONAL, ENFERMAGEM})

NOT_LINKED = "Acesso negado: paciente sem vínculo assistencial com você."
NO_LINK_WRITE = "Registro clínico só para pacientes com vínculo assistencial (consulta com você)."
OTHER_AGENDA = "Acesso negado: cada profissional consulta só a própria agenda e o próprio painel."
NEED_FILTER = "Informe o paciente (vinculado) ou consulte a própria agenda."
LAB_ONLY = "O perfil Laboratório acessa só os dados do fluxo de exames."
PHARMACY_ONLY = "O perfil Farmácia acessa só os dados do fluxo farmacêutico."
NOT_OWNER = "Acesso negado: cada usuário consulta só as próprias conversas."
SCHEDULE_NO_LINK = ("Agendamento só para paciente já vinculado e na sua própria agenda; o primeiro atendimento "
                    "é marcado pelo setor administrativo.")
OUT_OF_SCOPE = "Esta informação não está disponível no seu escopo assistencial."

# Parâmetro do caminho -> (coluna id, coluna do paciente) do recurso.
RESOURCES = {
    "appointment_id": (AppointmentModel.id, AppointmentModel.patient_id),
    "request_id": (ExamRequestModel.id, ExamRequestModel.patient_id),
    "exam_id": (ExamRequestModel.id, ExamRequestModel.patient_id),
    "prescription_id": (PrescriptionModel.id, PrescriptionModel.patient_id),
    "invoice_id": (InvoiceModel.id, InvoiceModel.patient_id),
    "alert_id": (SystemAlertModel.id, SystemAlertModel.patient_id),
    "note_id": (ClinicalNoteModel.id, ClinicalNoteModel.patient_id),
    "conversation_id": (ConversationModel.id, ConversationModel.patient_id),
}
# Escritas cujo paciente vem no corpo: rota -> campo (paciente) ou ("recurso", parâmetro).
BODY_TARGETS = {
    ("POST", f"{V}/appointments"): "patient_id",
    ("POST", f"{V}/clinical/schedule"): "patient_id",
    ("POST", f"{V}/clinical/notes"): "patient_id",
    ("POST", f"{V}/exam-requests"): "patient_id",
    ("POST", f"{V}/prescriptions"): "patient_id",
    ("POST", f"{V}/admin/alerts/"): "patient_id",
    ("POST", f"{V}/conversations"): "patient_id",  # opcional: conversa educativa sem paciente
    ("POST", f"{V}/dispensations"): ("resource", "prescription_id"),
}
# Alvo opcional: sem paciente no corpo ou no recurso, não há dado de paciente envolvido.
OPTIONAL_TARGETS = frozenset({
    ("POST", f"{V}/conversations"), ("GET", f"{V}/conversations/{{conversation_id}}"),
    ("POST", f"{V}/conversations/{{conversation_id}}/messages"),
    ("POST", f"{V}/conversations/{{conversation_id}}/archive"),
})
# POST que só leem (geram resumo ou análise): para o médico valem como leitura.
READ_LIKE_POSTS = frozenset({
    ("POST", f"{V}/ai/patients/{{patient_id}}/summary"), ("POST", f"{V}/ai/patients/{{patient_id}}/insights"),
    ("POST", f"{V}/ai/exams/{{exam_id}}/analysis"), ("POST", f"{V}/conversations"),
    ("POST", f"{V}/conversations/{{conversation_id}}/messages"),
    ("POST", f"{V}/conversations/{{conversation_id}}/archive"),
})
# Listas sem paciente que o endpoint filtra pelos vinculados (perfis com escopo).
FILTERED_LISTS = frozenset({
    ("GET", f"{V}/patients"), ("GET", f"{V}/exam-requests"), ("GET", f"{V}/prescriptions"), ("GET", f"{V}/alerts"),
})
# Listas sem filtro por conjunto: perfis com escopo informam um paciente vinculado (?patient_id=).
PATIENT_QUERY_LISTS = frozenset({("GET", f"{V}/dispensations"), ("GET", f"{V}/conversations")})
APPOINTMENTS = ("GET", f"{V}/appointments")
OWN_PROFESSIONAL = frozenset({
    ("GET", f"{V}/dashboards/professional/{{professional_id}}"),
    ("GET", f"{V}/professionals/{{professional_id}}/activity"),
})
# Laboratório: rota -> "livre" (exames: todo pedido é trabalho do laboratório) ou "com_exame".
# Farmácia: rota -> "livre" (fila de prescrições e dispensação) ou "com_prescricao" (paciente com
# prescrição registrada: alergias e medicações para a conferência da dispensação).
PHARMACY_ROUTES = {
    ("GET", f"{V}/prescriptions"): "livre",
    ("GET", f"{V}/prescriptions/{{prescription_id}}"): "livre",
    ("GET", f"{V}/dispensations"): "livre",
    ("POST", f"{V}/dispensations"): "livre",
    ("GET", f"{V}/alerts"): "livre",  # só categorias de estoque e medicação (care_alert_categories)
    ("GET", f"{V}/patients/{{patient_id}}/allergies"): "com_prescricao",
    ("GET", f"{V}/patients/{{patient_id}}/medications"): "com_prescricao",
}
PHARMACY_ALERT_CATEGORIES = ("ESTOQUE", "MEDICAMENTO")
CONVERSATION_ITEM_ROUTES = frozenset({
    ("GET", f"{V}/conversations/{{conversation_id}}"), ("POST", f"{V}/conversations/{{conversation_id}}/messages"),
    ("POST", f"{V}/conversations/{{conversation_id}}/archive"),
})
APPOINTMENT_CREATE = frozenset({("POST", f"{V}/appointments"), ("POST", f"{V}/clinical/schedule")})
APPOINTMENT_ACTIONS = frozenset(("POST", f"{V}/appointments/{{appointment_id}}/{action}")
                                for action in ("confirm", "start", "complete", "cancel", "no-show", "reschedule"))
LAB_ROUTES = {
    ("GET", f"{V}/exam-requests"): "livre",
    ("GET", f"{V}/exam-requests/{{request_id}}"): "livre",
    **{("POST", f"{V}/exam-requests/{{request_id}}/{action}"): "livre"
       for action in ("schedule", "collect", "start-processing", "results", "validate", "return", "release")},
    ("GET", f"{V}/patients/{{patient_id}}/allergies"): "com_exame",
    ("GET", f"{V}/patients/{{patient_id}}/exams/analytes/{{analyte_code}}/history"): "com_exame",
}


def _uuid(value) -> Optional[uuid.UUID]:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


async def linked_patients(session: AsyncSession, professional_id: Optional[uuid.UUID]) -> frozenset[uuid.UUID]:
    """Pacientes com consulta não cancelada com o profissional (vínculo assistencial)."""
    if professional_id is None:
        return frozenset()
    rows = await session.scalars(select(AppointmentModel.patient_id).distinct().where(
        AppointmentModel.professional_id == professional_id, AppointmentModel.status != "CANCELADA"))
    return frozenset(rows.all())


async def is_linked(session: AsyncSession, professional_id: Optional[uuid.UUID], patient_id: uuid.UUID) -> bool:
    if professional_id is None:
        return False
    found = await session.scalar(select(AppointmentModel.id).where(
        AppointmentModel.professional_id == professional_id, AppointmentModel.patient_id == patient_id,
        AppointmentModel.status != "CANCELADA").limit(1))
    return found is not None


async def _has_exam(session: AsyncSession, patient_id: uuid.UUID) -> bool:
    found = await session.scalar(select(ExamRequestModel.id).where(
        ExamRequestModel.patient_id == patient_id, ExamRequestModel.status != "CANCELADO").limit(1))
    return found is not None


async def _has_prescription(session: AsyncSession, patient_id: uuid.UUID) -> bool:
    found = await session.scalar(select(PrescriptionModel.id).where(PrescriptionModel.patient_id == patient_id).limit(1))
    return found is not None


async def conversation_owner(session: AsyncSession, conversation_id: Optional[uuid.UUID]) -> Optional[uuid.UUID]:
    if conversation_id is None:
        return None
    return await session.scalar(select(ConversationOwnerModel.user_id).where(
        ConversationOwnerModel.conversation_id == conversation_id))


async def _deny(session: AsyncSession, context: AccessContext, route: str, reason: str, detail: str):
    await build_publisher(session).publish(DomainEvent(
        event_type=EventType.ACCESS_DENIED, occurred_at=datetime.now(), entity_type="Acesso",
        entity_id=context.user_id, summary="Acesso negado pelo escopo do perfil.",
        data={"rota": route, "motivo": reason}))
    await session.commit()  # a recusa fica registrada mesmo com a resposta de erro
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


async def _owner(session: AsyncSession, param: str, value, key: tuple[str, str]) -> tuple[bool, Optional[uuid.UUID]]:
    id_column, patient_column = RESOURCES[param]
    resource_id = _uuid(value)
    row = (await session.execute(select(id_column, patient_column).where(id_column == resource_id))).first()         if resource_id else None
    if row is not None and row[1] is None and key in OPTIONAL_TARGETS:
        return False, None  # recurso existente sem paciente (ex.: conversa educativa)
    return True, row[1] if row else None  # inexistente: alvo sem paciente, recusado para quem tem escopo


async def _target_patient(request: Request, session: AsyncSession, key: tuple[str, str]) -> tuple[bool, Optional[uuid.UUID]]:
    """(há alvo?, paciente). Recurso inexistente: alvo sem paciente (recusado para quem tem escopo)."""
    params = request.path_params
    if "patient_id" in params:
        return True, _uuid(params["patient_id"])
    for param in RESOURCES:
        if param in params:
            return await _owner(session, param, params[param], key)
    target = BODY_TARGETS.get(key)
    if target is not None:
        try:
            body = await request.json()
        except Exception:  # corpo inválido: a validação do FastAPI responde 422
            return False, None
        body = body if isinstance(body, dict) else {}
        if isinstance(target, tuple):
            return await _owner(session, target[1], body.get(target[1]), key)
        if body.get(target) is None and key in OPTIONAL_TARGETS:
            return False, None
        return True, _uuid(body.get(target))
    return False, None


async def enforce_care_scope(request: Request, context: AccessContext, rule: RouteRule, path: str,
                             session: AsyncSession) -> None:
    method = request.method.upper()
    key = (method, path)
    route = f"{method} {path}"
    role = context.role or ""

    # Conversas do assistente: cada usuário só as próprias; todas só com conversation:all (ADMIN).
    if not context.can("conversation:all"):
        if key == ("GET", f"{V}/conversations"):
            request.state.conversation_owner = context.user_id
        elif key in CONVERSATION_ITEM_ROUTES:
            owner = await conversation_owner(session, _uuid(request.path_params.get("conversation_id")))
            if owner != context.user_id:
                await _deny(session, context, route, "conversa_de_outro_usuario", NOT_OWNER)

    # Painel e atividade de profissional: só os próprios (atividade também para o Administrativo).
    if key in OWN_PROFESSIONAL:
        own = context.professional_id is not None and _uuid(request.path_params.get("professional_id")) == context.professional_id
        if not own and not context.can("agenda:all"):
            await _deny(session, context, route, "outro_profissional", OTHER_AGENDA)
        return

    if role == LABORATORIO and rule.patient_data:
        kind = LAB_ROUTES.get(key)
        if kind is None:
            await _deny(session, context, route, "fora_do_fluxo_de_exames", LAB_ONLY)
        if kind == "com_exame":
            patient = _uuid(request.path_params.get("patient_id"))
            if patient is None or not await _has_exam(session, patient):
                await _deny(session, context, route, "paciente_sem_exame", LAB_ONLY)
        return

    if role == FARMACIA and rule.patient_data:
        kind = PHARMACY_ROUTES.get(key)
        if kind is None:
            await _deny(session, context, route, "fora_do_fluxo_farmaceutico", PHARMACY_ONLY)
        if kind == "com_prescricao":
            patient = _uuid(request.path_params.get("patient_id"))
            if patient is None or not await _has_prescription(session, patient):
                await _deny(session, context, route, "paciente_sem_prescricao", PHARMACY_ONLY)
        if key == ("GET", f"{V}/alerts"):
            request.state.care_alert_categories = PHARMACY_ALERT_CATEGORIES
        return

    if role not in CARE_ROLES or not rule.patient_data:
        return

    # Agendamento não cria vínculo clínico: profissional de saúde só marca na própria agenda e para
    # paciente já vinculado; ações sobre consulta só na própria agenda (o Administrativo, com
    # agenda:all, marca o primeiro atendimento).
    if not context.can("agenda:all") and (key in APPOINTMENT_CREATE or key in APPOINTMENT_ACTIONS):
        if key in APPOINTMENT_CREATE:
            try:
                body = await request.json()
            except Exception:  # corpo inválido: a validação do FastAPI responde 422
                return
            body = body if isinstance(body, dict) else {}
            patient, professional = _uuid(body.get("patient_id")), _uuid(body.get("professional_id") or body.get("doctor_id"))
            own_agenda = professional is None or professional == context.professional_id
            if patient is None or not own_agenda or not await is_linked(session, context.professional_id, patient):
                await _deny(session, context, route, "agendamento_sem_vinculo", SCHEDULE_NO_LINK)
        else:
            appointment = _uuid(request.path_params.get("appointment_id"))
            owner = await session.scalar(select(AppointmentModel.professional_id).where(AppointmentModel.id == appointment)) \
                if appointment else None
            if owner is None or owner != context.professional_id:
                await _deny(session, context, route, "consulta_de_outra_agenda", OTHER_AGENDA)
        return

    # Agenda: sem paciente, só a própria; agenda de outro profissional, nunca.
    if key == APPOINTMENTS and not context.can("agenda:all"):
        professional = request.query_params.getlist("professional_id")
        patients = request.query_params.getlist("patient_id")
        if professional and (context.professional_id is None
                             or any(_uuid(p) != context.professional_id for p in professional)):
            await _deny(session, context, route, "agenda_de_outro_profissional", OTHER_AGENDA)
        if not patients:
            if not professional:
                await _deny(session, context, route, "sem_filtro", NEED_FILTER)
            return
        if len(patients) != 1 or _uuid(patients[0]) is None:
            await _deny(session, context, route, "sem_filtro", NEED_FILTER)
        if role in SCOPED_ROLES and not await is_linked(session, context.professional_id, _uuid(patients[0])):
            await _deny(session, context, route, "sem_vinculo", NOT_LINKED)
        return

    has_target, patient = await _target_patient(request, session, key)
    writing = method in UNSAFE_METHODS and key not in READ_LIKE_POSTS
    if not has_target and key in OPTIONAL_TARGETS:
        return  # sem paciente: nada a conferir
    if role == MEDICO:
        # Leitura livre; escrita clínica só com vínculo.
        if writing and rule.clinical and has_target:
            if patient is None or not await is_linked(session, context.professional_id, patient):
                await _deny(session, context, route, "escrita_sem_vinculo", NO_LINK_WRITE)
        if key == ("GET", f"{V}/patients"):
            request.state.care_priority_ids = await linked_patients(session, context.professional_id)
        return

    # Profissional de saúde e Enfermagem: só pacientes vinculados.
    if has_target:
        if patient is None or not await is_linked(session, context.professional_id, patient):
            await _deny(session, context, route, "sem_vinculo", NO_LINK_WRITE if writing else NOT_LINKED)
        return
    if key in FILTERED_LISTS:
        request.state.care_patient_ids = await linked_patients(session, context.professional_id)
        return
    if key in PATIENT_QUERY_LISTS:
        values = request.query_params.getlist("patient_id")
        patient = _uuid(values[0]) if len(values) == 1 else None
        if patient is None or not await is_linked(session, context.professional_id, patient):
            await _deny(session, context, route, "sem_vinculo" if patient else "sem_filtro",
                        NOT_LINKED if patient else NEED_FILTER)
        return
    await _deny(session, context, route, "fora_do_escopo", OUT_OF_SCOPE)


def care_patient_ids(request: Request) -> Optional[frozenset[uuid.UUID]]:
    """Pacientes a que a lista deve se limitar (None: sem limite)."""
    return getattr(request.state, "care_patient_ids", None)


def care_priority_ids(request: Request) -> Optional[frozenset[uuid.UUID]]:
    """Pacientes a mostrar primeiro na busca (vinculados ao médico)."""
    return getattr(request.state, "care_priority_ids", None)
