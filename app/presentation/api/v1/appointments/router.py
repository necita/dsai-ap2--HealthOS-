from datetime import date, datetime, time
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos.appointment_dto import (
    AppointmentCancelDTO, AppointmentCompleteDTO, AppointmentCreateDTO, AppointmentRescheduleDTO,
    AppointmentResponseDTO, AvailableSlotDTO, PatientBookingDTO,
)
from app.application.dtos.common import Page
from app.application.interfaces.appointment_repository import AppointmentFilters
from app.application.services.permission_catalog import PATIENT_ROLE
from app.application.use_cases.appointment_use_case import AppointmentUseCase
from app.domain.entities.appointment import AppointmentStatus
from app.infrastructure.persistence.booking_guard import professional_booking_guard
from app.infrastructure.persistence.database import get_db
from app.presentation.api.dependencies import get_events
from app.presentation.api.patient_scope import NO_LINK, deny_patient
from app.presentation.api.security import access_context
from app.infrastructure.persistence.repositories.sqlalchemy_appointment_repository import SQLAlchemyAppointmentRepository
from app.infrastructure.persistence.repositories.sqlalchemy_patient_repository import SQLAlchemyPatientRepository
from app.infrastructure.persistence.repositories.sqlalchemy_professional_repository import (
    SQLAlchemyCatalogRepository, SQLAlchemyProfessionalRepository,
)

router = APIRouter(tags=["Consultas"])


async def get_use_case(session: AsyncSession = Depends(get_db), events=Depends(get_events)) -> AppointmentUseCase:
    return AppointmentUseCase(
        SQLAlchemyAppointmentRepository(session), SQLAlchemyProfessionalRepository(session),
        SQLAlchemyCatalogRepository(session), SQLAlchemyPatientRepository(session), events=events,
    )


@router.get("/professionals/{professional_id}/availability", response_model=list[AvailableSlotDTO],
            summary="Horários livres do profissional (expediente menos consultas ativas)")
async def professional_availability(
    professional_id: uuid.UUID,
    date_from: Optional[date] = Query(None, description="Padrão: hoje"),
    days: int = Query(7, ge=1, le=31),
    duration_minutes: Optional[int] = Query(None, ge=10, le=240),
    use_case: AppointmentUseCase = Depends(get_use_case),
):
    start = datetime.combine(date_from or date.today(), time.min)
    return await use_case.available_slots(professional_id, start, days, duration_minutes)


@router.get("/appointments", response_model=Page[AppointmentResponseDTO])
async def search_appointments(
    patient_id: Optional[uuid.UUID] = None,
    professional_id: Optional[uuid.UUID] = None,
    status_: Optional[list[AppointmentStatus]] = Query(None, alias="status", description="Pode ser repetido"),
    date_from: Optional[date] = None,
    date_to: Optional[date] = Query(None, description="Inclusivo"),
    newest_first: bool = False,
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    use_case: AppointmentUseCase = Depends(get_use_case),
):
    return await use_case.search(AppointmentFilters(
        patient_id=patient_id, professional_id=professional_id, statuses=status_ or [],
        date_from=datetime.combine(date_from, time.min) if date_from else None,
        date_to=datetime.combine(date_to, time.max) if date_to else None,
        newest_first=newest_first, limit=limit, offset=offset,
    ))


@router.post("/appointments", response_model=AppointmentResponseDTO, status_code=status.HTTP_201_CREATED)
async def book_appointment(request: AppointmentCreateDTO, use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.book(request)


@router.post("/me/appointments", response_model=AppointmentResponseDTO, status_code=status.HTTP_201_CREATED,
             summary="Agendamento pelo próprio paciente (o paciente vem da sessão)")
async def book_own_appointment(body: PatientBookingDTO, request: Request,
                               session: AsyncSession = Depends(get_db),
                               use_case: AppointmentUseCase = Depends(get_use_case)):
    """SPEC 2026-12-01-agendamento-pelo-paciente, ADR-033. Só conta PACIENTE vinculada; `patient_id` no
    corpo, se vier, precisa ser o da sessão. O horário é revalidado e a gravação é confirmada dentro da
    trava do profissional, para que reservas simultâneas do mesmo horário gravem uma só consulta."""
    context = access_context(request)
    if context.role != PATIENT_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="O agendamento por esta rota é exclusivo da conta do próprio paciente.")
    route = "POST /api/v1/me/appointments"
    if context.patient_id is None:
        await deny_patient(session, context, route, "sem_vinculo", NO_LINK)
    if body.patient_id is not None and body.patient_id != context.patient_id:
        await deny_patient(session, context, route, "outro_paciente")
    async with professional_booking_guard(session, body.professional_id):
        appointment = await use_case.book_for_patient(context.patient_id, body.professional_id, body.start_time,
                                                      body.reason)
        await session.commit()
    return appointment


@router.get("/appointments/{appointment_id}", response_model=AppointmentResponseDTO)
async def get_appointment(appointment_id: uuid.UUID, use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.get(appointment_id)


@router.post("/appointments/{appointment_id}/confirm", response_model=AppointmentResponseDTO)
async def confirm_appointment(appointment_id: uuid.UUID, use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.confirm(appointment_id)


@router.post("/appointments/{appointment_id}/start", response_model=AppointmentResponseDTO)
async def start_appointment(appointment_id: uuid.UUID, use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.start(appointment_id)


@router.post("/appointments/{appointment_id}/complete", response_model=AppointmentResponseDTO)
async def complete_appointment(appointment_id: uuid.UUID, request: Optional[AppointmentCompleteDTO] = None,
                               use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.complete(appointment_id, request.notes if request else None)


@router.post("/appointments/{appointment_id}/cancel", response_model=AppointmentResponseDTO)
async def cancel_appointment(appointment_id: uuid.UUID, request: AppointmentCancelDTO,
                             use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.cancel(appointment_id, request.reason)


@router.post("/appointments/{appointment_id}/no-show", response_model=AppointmentResponseDTO)
async def mark_no_show(appointment_id: uuid.UUID, use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.mark_no_show(appointment_id)


@router.post("/appointments/{appointment_id}/reschedule", response_model=AppointmentResponseDTO)
async def reschedule_appointment(appointment_id: uuid.UUID, request: AppointmentRescheduleDTO,
                                 use_case: AppointmentUseCase = Depends(get_use_case)):
    return await use_case.reschedule(appointment_id, request.start_time, request.duration_minutes)
