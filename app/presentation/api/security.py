"""Dependências de autenticação e autorização (ADR-031).

`authorize` é aplicada a todos os routers de `/api/v1` em `main.py`. Para cada requisição:
1. procura a regra da rota no catálogo (rota sem regra: 403, negação por padrão);
2. em métodos que alteram dados, exige o cabeçalho próprio e confere `Origin` (CSRF, RS-07);
3. valida a sessão pelo cookie (401 sem sessão válida) e a permissão do perfil (403);
4. com PATIENT_SCOPE_ENFORCED desligada (Fase 1), aplica o bloqueio provisório de dados de pacientes;
5. confere que o autor informado no corpo é o profissional (ou usuário) da sessão (RS-13).
"""
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext, current_actor
from app.application.services.permission_catalog import PATIENT_ROLE, ROLES
from app.infrastructure.persistence.database import get_db
from app.infrastructure.security.auth_service import SESSION_COOKIE, AuthService
from app.presentation.api.route_permissions import AUTHENTICATED, PUBLIC, rule_for
from config.settings import settings

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "x-healthos-request"
# Única escrita liberada às contas de demonstração no modo somente leitura (o login é público e
# não passa por aqui). Lista fechada: rota nova de escrita fica bloqueada sem precisar de código.
DEMO_WRITES_ALLOWED = frozenset({("POST", "/api/v1/auth/logout")})
DEMO_READ_ONLY_DETAIL = "Demonstração somente leitura: contas de demonstração não alteram dados."


def _deny(code: int, detail: str) -> HTTPException:
    headers = {"WWW-Authenticate": "Cookie"} if code == status.HTTP_401_UNAUTHORIZED else None
    return HTTPException(status_code=code, detail=detail, headers=headers)


def configured_origins(value: str) -> set[str]:
    return {o.strip().rstrip("/") for o in value.split(",") if o.strip() and o.strip() != "*"}


def allowed_origins(request: Request) -> set[str]:
    extra = configured_origins(settings.ALLOWED_ORIGINS)
    if settings.ENVIRONMENT == "production":
        # Atrás do proxy do Render o HTTPS termina no proxy: o esquema e o Host vistos aqui não
        # representam a origem pública. Em produção, só a lista explícita (com https://) vale.
        return extra
    own = f"{request.url.scheme}://{request.headers.get('host', request.url.netloc)}"
    return {own} | extra


def production_config_problems(config) -> list[str]:
    """Configurações obrigatórias em ENVIRONMENT=production (a aplicação recusa subir sem elas)."""
    problems = []
    origins = configured_origins(config.ALLOWED_ORIGINS)
    if not origins:
        problems.append("ALLOWED_ORIGINS deve conter o endereço público do serviço (https://...).")
    elif any(not o.startswith("https://") for o in origins):
        problems.append("ALLOWED_ORIGINS em produção aceita apenas origens https://.")
    if config.COOKIE_SECURE != "true":
        problems.append("COOKIE_SECURE deve ser true em produção.")
    return problems


def check_csrf(request: Request) -> None:
    if request.headers.get(CSRF_HEADER) != "1":
        raise _deny(status.HTTP_403_FORBIDDEN, "Requisição recusada: cabeçalho X-HealthOS-Request ausente.")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise _deny(status.HTTP_403_FORBIDDEN, "Requisição recusada: origem externa.")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in allowed_origins(request):
        raise _deny(status.HTTP_403_FORBIDDEN, "Requisição recusada: origem não permitida.")


def cookie_secure(request: Request) -> bool:
    return settings.COOKIE_SECURE == "true" or (settings.COOKIE_SECURE == "auto" and request.url.scheme == "https")


def set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=settings.SESSION_ABSOLUTE_HOURS * 3600, path="/",
                        httponly=True, samesite="strict", secure=cookie_secure(request))


def clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict", secure=cookie_secure(request))


async def _session_context(request: Request, session: AsyncSession) -> Optional[AccessContext]:
    context = await AuthService(session).authenticate(request.cookies.get(SESSION_COOKIE))
    current_actor.set(context)
    request.state.access = context
    return context


def clinical_content_allowed(context: Optional[AccessContext]) -> bool:
    """Fase 1: conteúdo clínico só para contas de demonstração de perfis clínicos. Também decide
    a omissão do resumo dos eventos de auditoria e o grupo "Exames" da busca."""
    if context is None or context.role == PATIENT_ROLE:
        return False
    definition = ROLES.get(context.role or "")
    return context.is_demo and definition is not None and definition.clinical


def demo_write_blocked(context: AccessContext, method: str, path: str) -> bool:
    """Modo somente leitura (DEMO_READ_ONLY). `is_demo` vem da sessão validada no backend (perfil de
    acesso gravado no banco), nunca de algo enviado pelo cliente."""
    return (settings.DEMO_READ_ONLY and context.is_demo and method.upper() in UNSAFE_METHODS
            and (method.upper(), path) not in DEMO_WRITES_ALLOWED)


def _phase1_gate(context: AccessContext, clinical: bool) -> None:
    """Bloqueio provisório enquanto não há escopo por paciente (SPEC, "Restrições de publicação")."""
    if settings.PATIENT_SCOPE_ENFORCED:
        return
    if context.role == PATIENT_ROLE:
        raise _deny(status.HTTP_403_FORBIDDEN,
                    "Disponível para pacientes só depois da ativação do escopo por paciente (Fase 2).")
    if clinical and not clinical_content_allowed(context):
        raise _deny(status.HTTP_403_FORBIDDEN,
                    "Conteúdo clínico restrito às contas de demonstração clínicas até a Fase 2.")


async def _check_author(request: Request, context: AccessContext, field: str) -> None:
    try:
        body = await request.json()
    except Exception:  # corpo inválido: a validação do FastAPI responde 422
        return
    value = body.get(field) if isinstance(body, dict) else None
    if value is not None and str(value) not in {str(context.professional_id), str(context.user_id)}:
        raise _deny(status.HTTP_403_FORBIDDEN, "O autor informado precisa ser o profissional da sessão.")


async def authorize(request: Request, session: AsyncSession = Depends(get_db)) -> Optional[AccessContext]:
    current_actor.set(None)
    request.state.access = None
    route = request.scope.get("route")
    rule = rule_for(request.method, getattr(route, "path", ""), request.path_params)
    if rule is None:
        raise _deny(status.HTTP_403_FORBIDDEN, "Rota sem permissão declarada.")
    if request.method in UNSAFE_METHODS:
        check_csrf(request)
    if rule.permission == PUBLIC:
        return None
    context = await _session_context(request, session)
    if context is None:
        raise _deny(status.HTTP_401_UNAUTHORIZED, "Sessão ausente ou expirada. Faça login.")
    if demo_write_blocked(context, request.method, getattr(route, "path", "")):
        raise _deny(status.HTTP_403_FORBIDDEN, DEMO_READ_ONLY_DETAIL)
    if rule.permission != AUTHENTICATED and not context.can(rule.permission):
        raise _deny(status.HTTP_403_FORBIDDEN, "Seu perfil não permite esta operação.")
    if rule.patient_data:
        _phase1_gate(context, rule.clinical)
    if rule.author and request.method in UNSAFE_METHODS:
        await _check_author(request, context, rule.author)
    return context


def access_context(request: Request) -> AccessContext:
    """Contexto já validado por `authorize` (uso nos endpoints que precisam da identidade)."""
    context = getattr(request.state, "access", None)
    if context is None:
        raise _deny(status.HTTP_401_UNAUTHORIZED, "Sessão ausente ou expirada. Faça login.")
    return context


def require_permission(permission: str):
    """Para rotas fora de `/api/v1` (ex.: /metrics)."""
    async def dependency(request: Request, session: AsyncSession = Depends(get_db)) -> AccessContext:
        context = await _session_context(request, session)
        if context is None:
            raise _deny(status.HTTP_401_UNAUTHORIZED, "Sessão ausente ou expirada. Faça login.")
        if not context.can(permission):
            raise _deny(status.HTTP_403_FORBIDDEN, "Seu perfil não permite esta operação.")
        return context
    return dependency


async def optional_context(request: Request, session: AsyncSession = Depends(get_db)) -> Optional[AccessContext]:
    return await _session_context(request, session)
