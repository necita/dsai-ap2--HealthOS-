"""Solicitações de cadastro público (SPEC 2026-11-27): listar, aprovar e recusar.

Só o administrador do sistema (`user:read` para listar, `role:assign` para decidir; regras no
catálogo de rotas). A aprovação usa `AccountService.assign_role`, que confere o vínculo exigido
pelo perfil e nunca promove a ADMIN_SISTEMA.
"""
from dataclasses import asdict
from datetime import datetime
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext
from app.infrastructure.persistence.database import get_db
from app.infrastructure.security.auth_service import AuthError
from app.infrastructure.security.registration_service import RegistrationService
from app.presentation.api.security import access_context

router = APIRouter(prefix="/account-requests", tags=["Administração de Usuários"])


class AccountRequestDTO(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    requested_role: str
    status: str
    created_at: datetime


class ApproveDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")  # o perfil vem da solicitação, nunca do corpo
    patient_id: Optional[uuid.UUID] = None
    professional_id: Optional[uuid.UUID] = None


class RejectDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Optional[str] = Field(None, max_length=200)


def _http(error: AuthError) -> HTTPException:
    return HTTPException(status_code=error.status, detail=error.message)


@router.get("/", response_model=List[AccountRequestDTO], summary="Solicitações de cadastro (padrão: pendentes)")
async def list_requests(status_filter: Optional[str] = "PENDENTE", session: AsyncSession = Depends(get_db)):
    views = await RegistrationService(session).list_requests(status_filter or None)
    return [AccountRequestDTO(**asdict(v)) for v in views]


@router.post("/{request_id}/approve", response_model=AccountRequestDTO,
             summary="Aprovar: Paciente com patient_id; Médico com professional_id (CRM-UF)")
async def approve(request_id: uuid.UUID, request: ApproveDTO, session: AsyncSession = Depends(get_db),
                  actor: AccessContext = Depends(access_context)):
    try:
        view = await RegistrationService(session).approve(
            actor, request_id, patient_id=request.patient_id, professional_id=request.professional_id)
    except AuthError as error:
        raise _http(error) from None
    return AccountRequestDTO(**asdict(view))


@router.post("/{request_id}/reject", status_code=status.HTTP_204_NO_CONTENT, summary="Recusar a solicitação")
async def reject(request_id: uuid.UUID, request: RejectDTO, session: AsyncSession = Depends(get_db),
                 actor: AccessContext = Depends(access_context)):
    try:
        await RegistrationService(session).reject(actor, request_id, request.note)
    except AuthError as error:
        raise _http(error) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
