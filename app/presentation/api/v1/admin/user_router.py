"""Administração de usuários (perfil ADMIN_SISTEMA; permissões no catálogo de rotas, ADR-031)."""
from dataclasses import asdict
from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos.user_dto import RoleAssignDTO, UserCreateDTO, UserResponseDTO, UserUpdateDTO
from app.application.services.access_context import AccessContext
from app.infrastructure.persistence.database import get_db
from app.infrastructure.security.auth_service import AccountService, AuthError
from app.presentation.api.security import access_context

router = APIRouter(prefix="/users", tags=["Administração de Usuários"])


def _dto(view) -> UserResponseDTO:
    return UserResponseDTO(**asdict(view))


def _http(error: AuthError) -> HTTPException:
    return HTTPException(status_code=error.status, detail=error.message)


@router.post("/", response_model=UserResponseDTO, status_code=status.HTTP_201_CREATED)
async def create_user(request: UserCreateDTO, session: AsyncSession = Depends(get_db),
                      actor: AccessContext = Depends(access_context)):
    try:
        view = await AccountService(session).create(
            actor, full_name=request.full_name, email=str(request.email), cpf=request.cpf,
            password=request.password, phone=request.phone, role=request.role,
            professional_id=request.professional_id, patient_id=request.patient_id, sector=request.sector)
    except AuthError as error:
        raise _http(error) from None
    return _dto(view)


@router.get("/", response_model=List[UserResponseDTO])
async def list_users(session: AsyncSession = Depends(get_db)):
    return [_dto(v) for v in await AccountService(session).list_accounts()]


@router.patch("/{user_id}", response_model=UserResponseDTO)
async def update_user(user_id: uuid.UUID, request: UserUpdateDTO, session: AsyncSession = Depends(get_db),
                      actor: AccessContext = Depends(access_context)):
    try:
        view = await AccountService(session).update(actor, user_id, full_name=request.full_name,
                                                    phone=request.phone, is_active=request.is_active)
    except AuthError as error:
        raise _http(error) from None
    return _dto(view)


@router.put("/{user_id}/role", response_model=UserResponseDTO, summary="Atribui o perfil e os vínculos")
async def assign_role(user_id: uuid.UUID, request: RoleAssignDTO, session: AsyncSession = Depends(get_db),
                      actor: AccessContext = Depends(access_context)):
    try:
        view = await AccountService(session).assign_role(
            actor, user_id, request.role, request.professional_id, request.patient_id, request.sector)
    except AuthError as error:
        raise _http(error) from None
    return _dto(view)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(user_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                          actor: AccessContext = Depends(access_context)):
    try:
        await AccountService(session).deactivate(actor, user_id)
    except AuthError as error:
        raise _http(error) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
