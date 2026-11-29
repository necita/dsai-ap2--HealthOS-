"""Login, logout, identidade e troca de senha (ADR-031). Substitui o login JWT legado.
Cadastro público e recuperação de senha (SPEC 2026-11-27): rotas públicas, com o cabeçalho CSRF."""
from typing import Literal, Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext
from app.infrastructure.mail import mail_enabled
from app.infrastructure.persistence.database import get_db
from app.infrastructure.security.auth_service import DEVICE_COOKIE, DEVICE_LIFETIME, AuthError, AuthService
from app.infrastructure.security.password_reset_service import (
    RESET_REQUESTED, PasswordResetService, send_reset_mail,
)
from app.infrastructure.security.registration_service import SIGNUP_RECEIVED, RegistrationService
from app.presentation.api.security import (
    access_context, clear_session_cookie, client_ip, configured_origins, cookie_secure, set_session_cookie,
)
from config.settings import settings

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
    service = AuthService(session)
    try:
        token, context = await service.login(
            request.email, request.password, client_ip(http_request), http_request.headers.get("user-agent"),
            device_token=http_request.cookies.get(DEVICE_COOKIE))
    except AuthError as error:
        raise _http(error) from None
    set_session_cookie(response, http_request, token)
    if service.new_device_token:  # dispositivo conhecido: só vai às rotas de autenticação
        response.set_cookie(DEVICE_COOKIE, service.new_device_token, max_age=int(DEVICE_LIFETIME.total_seconds()),
                            path="/api/v1/auth", httponly=True, samesite="strict", secure=cookie_secure(http_request))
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


# --- Cadastro público e recuperação de senha (SPEC 2026-11-27) ------------------------------------

class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # campos extras (role, permissions, is_demo...) dão 422


class RegisterDTO(_Strict):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    cpf: str = Field(..., min_length=1, max_length=20)
    phone: str = Field(..., min_length=1, max_length=20)
    account_type: Literal["PACIENTE", "MEDICO"]
    password: str = Field(..., min_length=1, max_length=256)
    password_confirmation: str = Field(..., min_length=1, max_length=256)
    fictitious_data: bool = False
    website: str = Field("", max_length=200)  # campo-armadilha: fica vazio para pessoas


class PasswordResetRequestDTO(_Strict):
    email: str = Field(..., min_length=3, max_length=255)


class PasswordResetConfirmDTO(_Strict):
    token: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=1, max_length=256)


class MessageDTO(BaseModel):
    detail: str


class AuthFeaturesDTO(BaseModel):
    signup_enabled: bool
    password_reset_enabled: bool


def _public_base_url(request: Request) -> str:
    """Endereço do link de recuperação. Em produção, só a origem https configurada (nunca o Host
    enviado pelo cliente); localmente, o endereço da própria requisição."""
    if settings.ENVIRONMENT == "production":
        return sorted(configured_origins(settings.ALLOWED_ORIGINS))[0]
    return str(request.base_url)


@router.get("/features", response_model=AuthFeaturesDTO, summary="Cadastro e recuperação ligados?")
async def features():
    return AuthFeaturesDTO(signup_enabled=settings.PUBLIC_SIGNUP_ENABLED, password_reset_enabled=mail_enabled())


@router.post("/register", response_model=MessageDTO, status_code=status.HTTP_202_ACCEPTED,
             summary="Solicitar cadastro (Paciente ou Médico; aguarda aprovação)")
async def register(request: RegisterDTO, session: AsyncSession = Depends(get_db)):
    try:
        await RegistrationService(session).request_account(
            full_name=request.full_name, email=request.email, cpf=request.cpf, phone=request.phone,
            account_type=request.account_type, password=request.password,
            password_confirmation=request.password_confirmation, fictitious_data=request.fictitious_data,
            website=request.website)
    except AuthError as error:
        raise _http(error) from None
    return MessageDTO(detail=SIGNUP_RECEIVED)


@router.post("/password-reset/request", response_model=MessageDTO, status_code=status.HTTP_202_ACCEPTED,
             summary="Pedir o link de redefinição de senha (resposta sempre igual)")
async def password_reset_request(request: PasswordResetRequestDTO, http_request: Request,
                                 background: BackgroundTasks, session: AsyncSession = Depends(get_db)):
    try:
        mail = await PasswordResetService(session).request_reset(request.email, _public_base_url(http_request))
    except AuthError as error:
        raise _http(error) from None
    await session.commit()  # o token existe antes de a tarefa tentar o envio
    if mail is not None:
        background.add_task(send_reset_mail, mail)
    return MessageDTO(detail=RESET_REQUESTED)


@router.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT,
             summary="Definir a nova senha com o link recebido (encerra todas as sessões)")
async def password_reset_confirm(request: PasswordResetConfirmDTO, session: AsyncSession = Depends(get_db)):
    try:
        await PasswordResetService(session).confirm(request.token, request.new_password)
    except AuthError as error:
        raise _http(error) from None
