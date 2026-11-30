from fastapi import Depends, FastAPI, HTTPException, Path, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import os
from datetime import datetime, time, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Importação dos Routers
from app.presentation.api.v1.auth.router import router as auth_router
from app.presentation.api.v1.admin.user_router import router as user_router
from app.presentation.api.v1.admin.account_request_router import router as account_request_router
from app.presentation.api.v1.admin.alert_router import router as alert_router
from app.presentation.api.v1.admin.patient_router import router as patient_router
from app.presentation.api.v1.pharmacy.pharmacy_router import router as pharmacy_router
from app.presentation.api.v1.billing.billing_router import router as billing_router
from app.presentation.api.v1.notifications.notification_router import router as notification_router
from app.presentation.api.v1.clinical.router import router as clinical_router
from app.presentation.api.v1.professionals.router import router as professionals_router
from app.presentation.api.v1.appointments.router import router as appointments_router
from app.presentation.api.v1.medical_records.router import router as medical_records_router
from app.presentation.api.v1.clinical_monitoring.router import router as clinical_monitoring_router
from app.presentation.api.v1.pharmacy_v2.router import router as pharmacy_v2_router
from app.presentation.api.v1.engagement.router import router as engagement_router
from app.presentation.api.v1.dashboards.router import router as dashboards_router
from app.presentation.api.v1.assistant.router import router as assistant_router
from app.presentation.api.v1.finance.router import router as finance_router
from app.presentation.api.v1.reports.router import router as reports_router
from app.presentation.api.v1.search.router import router as search_router
from app.infrastructure.scheduler import AlertScheduler
from app.infrastructure.seed.lab_catalog import ensure_lab_catalog
from app.infrastructure.seed.price_table import ensure_price_table
from app.presentation.api.error_handlers import register_error_handlers
from app.infrastructure.persistence.database import engine, AsyncSessionLocal, get_db
from app.infrastructure.security.auth_service import SESSION_COOKIE, AuthService
from app.infrastructure.persistence.models.user_model import Base
from app.infrastructure.persistence.models.user_model import UserModel
from app.infrastructure.persistence.models.schedule_model import ScheduleModel
from app.domain.entities.schedule import ScheduleStatus
from app.presentation.api.system_router import router as system_router, APP_VERSION
from app.infrastructure.observability.request_logging import request_metrics_middleware
import logging
from config.settings import settings
from app.infrastructure.seed.demo_seed import seed_demo_data
from app.infrastructure.seed.access_catalog import ensure_access_catalog, ensure_demo_accounts
from app.infrastructure.security.passwords import UNUSABLE_PASSWORD
from app.presentation.api.security import authorize, optional_context, production_config_problems

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# Registra todos os modelos no metadata antes de criar tabelas.
from app.infrastructure.persistence.models import (
    alert_model,
    assistant_model,
    appointment_model,
    audit_model,
    auth_model,
    billing_model,
    clinical_model,
    clinical_monitoring_model,
    engagement_model,
    finance_model,
    medical_record_model,
    medication_model,
    notification_model,
    patient_model,
    pharmacy_model,
    professional_model,
    role_models,
    schedule_model,
    triage_model,
)

# CPF fictício com dígitos verificadores válidos, usado apenas na demonstração.
DEMO_DOCTOR_CPF = "11144477735"

alert_scheduler = AlertScheduler(settings.ALERT_EVALUATION_INTERVAL_MINUTES)

_PRODUCTION = settings.ENVIRONMENT == "production"
# Falha já na importação: sem origem https:// explícita o login seria recusado atrás do proxy, e
# sem proxies confiáveis todos os visitantes dividiriam o limite de tentativas por IP.
_PRODUCTION_PROBLEMS = (production_config_problems(settings, os.environ.get("FORWARDED_ALLOW_IPS"))
                        if _PRODUCTION else [])
if _PRODUCTION_PROBLEMS:
    raise RuntimeError("Configuração de produção incompleta: " + " ".join(_PRODUCTION_PROBLEMS))

app = FastAPI(
    title="HealthOS - Sistema Integrado de Gestão Hospitalar",
    description="Plataforma de gestão de saúde com Arquitetura Limpa",
    version=APP_VERSION,
    # RS-14: as rotas padrão ficam desligadas; /docs, /redoc e /openapi.json são registradas
    # abaixo e, em produção, só respondem a uma sessão com `system:admin`.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

@app.on_event("startup")
async def initialize_database():
    """Cria tabelas ausentes e os dados de referência (catálogos, perfis e permissões)."""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    # Agenda ilustrativa da agenda legada: só fora de produção (em produção nada é criado na
    # inicialização além dos catálogos de referência).
    if not _PRODUCTION:
        await _ensure_illustrative_schedule()

    # Dados de referência: catálogo de exames/laboratórios e tabela de preços.
    async with AsyncSessionLocal() as session:
        await ensure_lab_catalog(session)
        await ensure_price_table(session)
        await session.commit()

    await _initialize_access_and_data()


async def _ensure_illustrative_schedule():
    """Horários livres da agenda legada para uso local (desenvolvimento)."""
    async with AsyncSessionLocal() as session:
        doctor = await session.scalar(
            select(UserModel).where(UserModel.email == "medico.demo@healthos.local")
        )
        if doctor is None:
            doctor = UserModel(
                email="medico.demo@healthos.local",
                # Dono da agenda legada; não faz login (ADR-031).
                password_hash=UNUSABLE_PASSWORD,
                full_name="Médico da Demonstração",
                cpf=DEMO_DOCTOR_CPF,
                is_active=True,
            )
            session.add(doctor)
            await session.flush()
        elif doctor.cpf == "99999999999":
            # Bancos criados por versões anteriores usavam um CPF que a entidade
            # User rejeita, o que fazia a listagem de usuários falhar.
            doctor.cpf = DEMO_DOCTOR_CPF
        # Senhas herdadas fora do formato scrypt (inclusive "demo-only") não são alteradas aqui:
        # continuam gravadas como estão e nunca autenticam. A migração das credenciais será uma
        # operação explícita e separada (SPEC de autenticação, "Migração de credenciais").

        now = datetime.now().replace(second=0, microsecond=0)
        last_day = now + timedelta(days=14)
        existing_result = await session.execute(
            select(ScheduleModel.start_time).where(
                ScheduleModel.doctor_id == doctor.id,
                ScheduleModel.start_time >= now,
                ScheduleModel.start_time <= last_day,
            )
        )
        existing_starts = set(existing_result.scalars().all())

        for day_offset in range(14):
            day = (now + timedelta(days=day_offset)).date()
            if day.weekday() >= 5:
                continue
            for hour in (9, 10, 11, 14, 15, 16):
                start = datetime.combine(day, time(hour=hour))
                if start <= now or start in existing_starts:
                    continue
                session.add(ScheduleModel(
                    doctor_id=doctor.id,
                    start_time=start,
                    end_time=start + timedelta(minutes=30),
                    status=ScheduleStatus.AVAILABLE.value,
                    notes="Horário de demonstração",
                ))

        await session.commit()


async def _initialize_access_and_data():
    # Perfis e permissões (catálogo no código) e contas fictícias de demonstração (ADR-031).
    async with AsyncSessionLocal() as session:
        await ensure_access_catalog(session)
        await session.commit()

    if settings.SEED_DEMO_DATA:
        # Dados de demonstração nunca devem impedir o sistema de subir: em caso de erro, registra e segue.
        try:
            async with AsyncSessionLocal() as session:
                report = await seed_demo_data(session)
            logging.getLogger("healthos.seed").info("Dados de demonstração: criados=%s", report.created)
        except Exception:
            logging.getLogger("healthos.seed").exception("Falha ao gerar os dados de demonstração; o sistema segue sem eles.")

    # Depois do seed, para as contas se ligarem a profissionais e pacientes fictícios.
    if settings.DEMO_ACCOUNTS_PASSWORD or settings.DEMO_ADMIN_PASSWORD:
        async with AsyncSessionLocal() as session:
            report = await ensure_demo_accounts(session, settings.DEMO_ACCOUNTS_PASSWORD, settings.DEMO_ADMIN_PASSWORD,
                                                production=_PRODUCTION)
            await session.commit()
        logging.getLogger("healthos.access").info("Contas de demonstração: %s", report)

    alert_scheduler.start()


@app.on_event("shutdown")
async def stop_background_tasks():
    await alert_scheduler.stop()

# CORS (RS-08): o frontend é servido pela própria aplicação e não precisa de CORS. Origens extras
# só por lista explícita em ALLOWED_ORIGINS; nunca "*" com credenciais.
_EXTRA_ORIGINS = [o.strip().rstrip("/") for o in settings.ALLOWED_ORIGINS.split(",") if o.strip() and o.strip() != "*"]
if _EXTRA_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_EXTRA_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-HealthOS-Request"],
    )

app.middleware("http")(request_metrics_middleware)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Cabeçalhos de segurança (RS-15). Respostas da API e das páginas não ficam em cache.
    Arquivos de /static podem ficar no navegador, mas são revalidados a cada uso (ETag/Last-Modified):
    depois de um deploy, nenhum módulo JS antigo é reaproveitado sem consultar o servidor."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    else:
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# Observabilidade (fora de /api para facilitar health checks do Render)
app.include_router(system_router)

# Toda rota de /api/v1 passa pela autorização: sessão, permissão do catálogo de rotas e bloqueio
# provisório de conteúdo clínico (ADR-031). Rota sem permissão declarada é negada.
_PROTECTED = [Depends(authorize)]

# Registro de Rotas (Prefixos Únicos)
app.include_router(auth_router, prefix="/api/v1", tags=["Autenticação"], dependencies=_PROTECTED)
app.include_router(user_router, prefix="/api/v1/admin", tags=["Administração de Usuários"], dependencies=_PROTECTED)
app.include_router(account_request_router, prefix="/api/v1/admin", dependencies=_PROTECTED)
app.include_router(patient_router, prefix="/api/v1/admin/patients", tags=["Gestão de Pacientes"],
                   dependencies=_PROTECTED)
app.include_router(alert_router, prefix="/api/v1/admin", tags=["Alertas Críticos"], dependencies=_PROTECTED)
app.include_router(pharmacy_router, prefix="/api/v1", tags=["Farmácia"], dependencies=_PROTECTED)
app.include_router(billing_router, prefix="/api/v1", tags=["Faturamento"], dependencies=_PROTECTED)
app.include_router(notification_router, prefix="/api/v1", tags=["Notificações"], dependencies=_PROTECTED)
app.include_router(clinical_router, prefix="/api/v1", tags=["Serviços Clínicos"], dependencies=_PROTECTED)

# Módulos da expansão didática
register_error_handlers(app)
app.include_router(professionals_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(appointments_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(medical_records_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(clinical_monitoring_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(pharmacy_v2_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(engagement_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(dashboards_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(assistant_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(finance_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(reports_router, prefix="/api/v1", dependencies=_PROTECTED)
app.include_router(search_router, prefix="/api/v1", dependencies=_PROTECTED)

BASE_DIR = os.path.dirname(__file__)

# Módulos JavaScript e páginas do frontend
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

# Portal de atendimento. Só é entregue com sessão válida, conferida no servidor pelo mesmo mecanismo
# das rotas da API (AuthService.authenticate: token no banco, prazos, conta ativa). Sem sessão, ou com
# cookie expirado, revogado ou adulterado, vai direto ao /login, sem depender do JavaScript da página.
# O Location é relativo, então o navegador mantém o esquema (https) da página atual.
@app.get("/", response_class=FileResponse)
async def read_index(request: Request, session: AsyncSession = Depends(get_db)):
    if await AuthService(session).authenticate(request.cookies.get(SESSION_COOKIE)) is None:
        return RedirectResponse("/login", status_code=303)
    return FileResponse(os.path.join(BASE_DIR, "index.html"))

# Página de login (ADR-031). Pública: só o formulário; a autenticação é POST /api/v1/auth/login.
# As demais páginas checam a sessão em /api/v1/auth/me e trazem quem não está autenticado para cá.
@app.get("/login", response_class=FileResponse, include_in_schema=False)
async def read_login():
    return FileResponse(os.path.join(BASE_DIR, "static", "login.html"))

# Cadastro público e recuperação de senha (SPEC 2026-11-27). Páginas públicas: só formulários; as
# regras (ligado ou não, validações, limites) ficam nas rotas da API.
PUBLIC_AUTH_PAGES = {"cadastro": "cadastro.html", "recuperar-senha": "recuperar-senha.html",
                     "redefinir-senha": "redefinir-senha.html"}


@app.get("/cadastro", response_class=FileResponse, include_in_schema=False)
async def read_signup():
    return FileResponse(os.path.join(BASE_DIR, "static", PUBLIC_AUTH_PAGES["cadastro"]))


@app.get("/recuperar-senha", response_class=FileResponse, include_in_schema=False)
async def read_forgot_password():
    return FileResponse(os.path.join(BASE_DIR, "static", PUBLIC_AUTH_PAGES["recuperar-senha"]))


@app.get("/redefinir-senha", response_class=FileResponse, include_in_schema=False)
async def read_reset_password():
    return FileResponse(os.path.join(BASE_DIR, "static", PUBLIC_AUTH_PAGES["redefinir-senha"]))

# Navegadores pedem /favicon.ico por conta própria (inclusive no /docs); as páginas usam o SVG.
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(os.path.join(BASE_DIR, "static", "favicon.svg"), media_type="image/svg+xml")

# Páginas do frontend modular: /app/status -> static/pages/status.html
PAGES_DIR = os.path.join(BASE_DIR, "static", "pages")

@app.get("/app/{page}", response_class=FileResponse, include_in_schema=False)
async def read_page(page: str = Path(..., pattern=r"^[a-z][a-z0-9-]*$")):
    file_path = os.path.join(PAGES_DIR, f"{page}.html")
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Página não encontrada.")
    return FileResponse(file_path)

# Documentação da API (RS-14). Fora de produção é aberta, como antes. Em produção exige sessão com
# `system:admin` (perfil ADMIN_SISTEMA): sem sessão, as páginas levam ao /login e o schema responde
# 401; outros perfis recebem 403. A documentação não dá acesso a nada: cada rota da API continua
# com a própria autorização. O ReDoc fica numa versão fixa: a tag `redoc@next`, padrão do FastAPI
# 0.115, passou a apontar para a 3.0 (módulo ES), que deixa a página em branco.
DOCS_PERMISSION = "system:admin"
REDOC_JS_URL = "https://cdn.jsdelivr.net/npm/redoc@2.5.0/bundles/redoc.standalone.js"


def _docs_denial(context, page: bool):
    """Recusa de acesso à documentação, ou None quando liberada."""
    if settings.ENVIRONMENT != "production" or (context is not None and context.can(DOCS_PERMISSION)):
        return None
    if context is None:
        if page:
            return RedirectResponse("/login", status_code=303)
        raise HTTPException(status_code=401, detail="Sessão ausente ou expirada. Faça login.")
    raise HTTPException(status_code=403, detail="Seu perfil não permite esta operação.")


@app.get("/openapi.json", include_in_schema=False)
async def openapi_schema(context=Depends(optional_context)):
    _docs_denial(context, page=False)
    return JSONResponse(app.openapi())


@app.get("/docs", include_in_schema=False)
async def swagger_docs(context=Depends(optional_context)):
    return _docs_denial(context, page=True) or get_swagger_ui_html(
        openapi_url="/openapi.json", title=f"{app.title} - Swagger UI")


@app.get("/redoc", include_in_schema=False)
async def redoc_docs(context=Depends(optional_context)):
    return _docs_denial(context, page=True) or get_redoc_html(
        openapi_url="/openapi.json", title=f"{app.title} - ReDoc", redoc_js_url=REDOC_JS_URL)


# Atalho local para o Swagger; em produção não é registrado.
if not _PRODUCTION:
    @app.get("/docs-link", include_in_schema=False)
    async def docs_link():
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/docs")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
