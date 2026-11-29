"""Dependências de autenticação e autorização (ADR-031).

`authorize` é aplicada a todos os routers de `/api/v1` em `main.py`. Para cada requisição:
1. procura a regra da rota no catálogo (rota sem regra: 403, negação por padrão);
2. em métodos que alteram dados, exige o cabeçalho próprio e confere `Origin` (CSRF, RS-07);
3. valida a sessão pelo cookie (401 sem sessão válida) e a permissão do perfil (403);
4. aplica o escopo de dados: o do próprio paciente (patient_scope.py) e o assistencial e de função
   dos demais perfis (care_scope.py);
5. confere que o autor informado no corpo é o profissional (ou usuário) da sessão (RS-13).
"""
import ipaddress
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.access_context import AccessContext, current_actor
from app.application.services.permission_catalog import PATIENT_ROLE, ROLES
from app.infrastructure.persistence.database import get_db
from app.infrastructure.security.auth_service import SESSION_COOKIE, AuthService
from app.presentation.api.care_scope import enforce_care_scope
from app.presentation.api.patient_scope import enforce_patient_scope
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


SECRET_KEY_MIN_LENGTH = 32
# Valores publicados no repositório (modelo .env.example, exemplos do README/Dockerfile e testes):
# quem lê o código conhece estas chaves, então elas nunca valem em produção.
KNOWN_SECRET_KEYS = frozenset({
    "troque-por-um-valor-qualquer",
    "dev",
    "test-only-secret",
    "chave-ficticia-somente-testes-0000000000",
})


def secret_key_problem(value: Optional[str]) -> Optional[str]:
    """Motivo para recusar a SECRET_KEY em produção (nunca repete o valor na mensagem)."""
    key = value or ""
    if not key.strip():
        return "SECRET_KEY não pode ser vazia."
    if key.strip().lower() in KNOWN_SECRET_KEYS:
        return "SECRET_KEY usa um valor publicado no repositório; gere um valor aleatório."
    if len(key) < SECRET_KEY_MIN_LENGTH:
        return f"SECRET_KEY deve ter pelo menos {SECRET_KEY_MIN_LENGTH} caracteres aleatórios."
    return None


def production_config_problems(config, forwarded_allow_ips: Optional[str]) -> list[str]:
    """Configurações obrigatórias em ENVIRONMENT=production (a aplicação recusa subir sem elas).

    `forwarded_allow_ips` é a variável FORWARDED_ALLOW_IPS do uvicorn. Em produção o X-Forwarded-For
    não é aceito (--no-proxy-headers; o limite por IP fica desligado): qualquer valor nela faria o
    uvicorn confiar em endereços que o Render não documenta, e por isso é recusado.
    A SECRET_KEY ausente já impede a leitura das configurações; aqui se recusa a vazia, a curta e
    a conhecida.
    """
    problems = []
    key_problem = secret_key_problem(getattr(config, "SECRET_KEY", None))
    if key_problem:
        problems.append(key_problem)
    if not 0 <= getattr(config, "TRUSTED_PROXY_COUNT", 0) <= 3:
        problems.append("TRUSTED_PROXY_COUNT deve ficar entre 0 e 3.")
    if (forwarded_allow_ips or "").strip():
        problems.append("FORWARDED_ALLOW_IPS não deve ser definida em produção: o X-Forwarded-For não é aceito.")
    origins = configured_origins(config.ALLOWED_ORIGINS)
    if not origins:
        problems.append("ALLOWED_ORIGINS deve conter o endereço público do serviço (https://...).")
    elif any(not o.startswith("https://") for o in origins):
        problems.append("ALLOWED_ORIGINS em produção aceita apenas origens https://.")
    if config.COOKIE_SECURE != "true":
        problems.append("COOKIE_SECURE deve ser true em produção.")
    # Produção não é demonstração (adequação para produção, 2026-11-27): sem bloqueio global de
    # somente leitura e sem dados sintéticos criados na inicialização.
    if getattr(config, "DEMO_READ_ONLY", False):
        problems.append("DEMO_READ_ONLY não pode ser ligado em produção (modo de demonstração).")
    if getattr(config, "SEED_DEMO_DATA", False):
        problems.append("SEED_DEMO_DATA não pode ser ligado em produção (não se criam dados na inicialização).")
    # E-mail em produção: só o sandbox do Mailtrap ou nenhum.
    provider = getattr(config, "MAIL_PROVIDER", "disabled")
    if provider == "memory":
        problems.append("MAIL_PROVIDER=memory é só para testes; em produção use disabled ou mailtrap_sandbox.")
    if provider == "mailtrap_sandbox":
        token = (getattr(config, "MAILTRAP_API_TOKEN", None) or "").strip()
        inbox = (getattr(config, "MAILTRAP_INBOX_ID", None) or "").strip()
        if not token or not inbox.isdigit():
            problems.append("MAIL_PROVIDER=mailtrap_sandbox exige MAILTRAP_API_TOKEN e MAILTRAP_INBOX_ID (numérico).")
    return problems


def client_ip(request: Request) -> str:
    """IP do cliente para os limites de tentativa. Sem proxies confiáveis declarados, é o endereço da
    conexão; com TRUSTED_PROXY_COUNT=N, o N-ésimo endereço a partir do fim do X-Forwarded-For (o
    cliente pode inventar os primeiros, não o que o proxy confiável acrescenta no fim)."""
    direct = request.client.host if request.client else "?"
    hops = settings.TRUSTED_PROXY_COUNT
    if hops <= 0:
        return direct
    chain = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if len(chain) < hops:
        return direct
    candidate = chain[-hops]
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return direct
    return candidate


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
    """Perfil de saúde (clínico) da equipe: lê conteúdo clínico dentro do próprio escopo (care_scope.py),
    seja qual for a conta. Também decide a omissão do resumo dos eventos de auditoria e o grupo
    "Exames" da busca. O Paciente usa o escopo próprio (patient_scope.py)."""
    if context is None or context.role == PATIENT_ROLE:
        return False
    definition = ROLES.get(context.role or "")
    return definition is not None and definition.clinical


def demo_write_blocked(context: AccessContext, method: str, path: str) -> bool:
    """Modo de demonstração opcional (DEMO_READ_ONLY, nunca em produção). `is_demo` vem da sessão
    validada no backend (perfil de acesso gravado no banco), nunca de algo enviado pelo cliente."""
    return (settings.DEMO_READ_ONLY and context.is_demo and method.upper() in UNSAFE_METHODS
            and (method.upper(), path) not in DEMO_WRITES_ALLOWED)


def _clinical_gate(context: AccessContext, clinical: bool) -> None:
    """Conteúdo clínico só para perfis de saúde da equipe (o escopo de cada um vem depois)."""
    if clinical and not clinical_content_allowed(context):
        raise _deny(status.HTTP_403_FORBIDDEN, "Conteúdo clínico restrito aos perfis de saúde.")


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
        if context.role == PATIENT_ROLE:
            # Escopo do próprio paciente (patient_scope.py): só leituras dos próprios dados, com o
            # paciente tirado da sessão; o resto continua 403.
            await enforce_patient_scope(request, context, rule, getattr(route, "path", ""), session)
        else:
            _clinical_gate(context, rule.clinical)
            # Escopo assistencial e de função (care_scope.py): vínculo, agenda própria, laboratório.
            await enforce_care_scope(request, context, rule, getattr(route, "path", ""), session)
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
