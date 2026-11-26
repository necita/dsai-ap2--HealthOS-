"""Login, logout, identidade e troca de senha (ADR-031). Substitui o login JWT legado."""
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext
from app.infrastructure.persistence.database import get_db
from app.infrastructure.security.auth_service import AuthError, AuthService
from app.presentation.api.security import access_context, clear_session_cookie, set_session_cookie

router = APIRouter(prefix="/auth", tags=["Autenticação"])


class LoginDTO(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)


class PasswordChangeDTO(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=1, max_length=256)


class MeDTO(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    role: Optional[str]
    permissions: list[str]
    professional_id: Optional[uuid.UUID]
    patient_id: Optional[uuid.UUID]
    sector: Optional[str]
    is_demo: bool
    must_change_password: bool


def _me(context: AccessContext) -> MeDTO:
    return MeDTO(user_id=context.user_id, full_name=context.full_name, email=context.email, role=context.role,
                 permissions=sorted(context.permissions), professional_id=context.professional_id,
                 patient_id=context.patient_id, sector=context.sector, is_demo=context.is_demo,
                 must_change_password=context.must_change_password)


def _http(error: AuthError) -> HTTPException:
    return HTTPException(status_code=error.status, detail=error.message)


@router.post("/login", response_model=MeDTO, summary="Entrar (cria a sessão no cookie hos_session)")
async def login(request: LoginDTO, http_request: Request, response: Response,
                session: AsyncSession = Depends(get_db)):
    try:
        token, context = await AuthService(session).login(
            request.email, request.password, http_request.client.host if http_request.client else "?",
            http_request.headers.get("user-agent"))
    except AuthError as error:
        raise _http(error) from None
    set_session_cookie(response, http_request, token)
    return _me(context)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sair (revoga a sessão)")
async def logout(http_request: Request, response: Response, session: AsyncSession = Depends(get_db),
                 context: AccessContext = Depends(access_context)):
    await AuthService(session).logout(context)
    clear_session_cookie(response, http_request)


@router.get("/me", response_model=MeDTO, summary="Identidade e permissões da sessão")
async def me(context: AccessContext = Depends(access_context)):
    return _me(context)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT,
             summary="Trocar a própria senha (encerra todas as sessões)")
async def change_password(request: PasswordChangeDTO, http_request: Request, response: Response,
                          session: AsyncSession = Depends(get_db), context: AccessContext = Depends(access_context)):
    try:
        await AuthService(session).change_password(context, request.current_password, request.new_password)
    except AuthError as error:
        raise _http(error) from None
    clear_session_cookie(response, http_request)
