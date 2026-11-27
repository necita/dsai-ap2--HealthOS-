import logging
import os
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal, Optional

class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    DEBUG: bool = False
    # Quando verdadeiro, o startup popula o banco com dados fictícios (idempotente).
    SEED_DEMO_DATA: bool = False
    # Intervalo da avaliação automática de alertas (0 desliga; a rota /alerts/evaluate continua disponível).
    ALERT_EVALUATION_INTERVAL_MINUTES: int = 15
    # Assistente: "demo" (respostas determinísticas, sem rede) ou "anthropic" (requer requirements-ai.txt
    # e credenciais do SDK, ex.: ANTHROPIC_API_KEY).
    AI_PROVIDER: Literal["demo", "anthropic"] = "demo"
    AI_MODEL: str = "claude-opus-5-5"
    # Fuso dos horários do sistema (consultas, agendas, vencimentos). Os horários são gravados sem fuso
    # e comparados com o relógio do processo; servidores Linux (Render) rodam em UTC por padrão.
    APP_TIMEZONE: str = "America/Belem"

    # --- Autenticação e controle de acesso (ADR-031) ---------------------------------------
    # "production" desliga /docs, /redoc e /openapi.json.
    ENVIRONMENT: Literal["development", "production"] = "development"
    SESSION_IDLE_MINUTES: int = 30
    SESSION_ABSOLUTE_HOURS: int = 8
    # "auto": cookie Secure quando a requisição chega por HTTPS.
    COOKIE_SECURE: Literal["auto", "true", "false"] = "auto"
    # Origens extras aceitas em requisições que alteram dados (separadas por vírgula). A própria
    # origem do sistema é sempre aceita. Nunca "*".
    ALLOWED_ORIGINS: str = ""
    # Contas fictícias de demonstração: só são criadas quando a senha existe no ambiente.
    DEMO_ACCOUNTS_PASSWORD: Optional[str] = None
    DEMO_ADMIN_PASSWORD: Optional[str] = None
    # Demonstração somente leitura: contas de demonstração (is_demo, gravado no perfil de acesso)
    # recebem 403 em POST, PUT, PATCH e DELETE, exceto logout. Contas operacionais não são afetadas.
    # Padrão seguro: ligado. Desligar (False) só localmente, para exercitar o fluxo completo.
    DEMO_READ_ONLY: bool = True
    # Escopo por paciente e por setor (Fase 2). Desligado, as rotas de conteúdo clínico ficam
    # restritas às contas de demonstração clínicas. Ligar exige a Fase 2 implementada.
    PATIENT_SCOPE_ENFORCED: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

settings = Settings()


def apply_timezone(name: str) -> bool:
    """Faz `datetime.now()` seguir `name` em Linux/macOS. Devolve se o fuso foi aplicado.

    No Windows não há `time.tzset`: o processo usa o fuso configurado na própria máquina.
    """
    if not name or not hasattr(time, "tzset"):
        return False
    # Nomes IANA ("America/Belem") dependem da base de fusos do sistema; a forma POSIX ("<-03>3",
    # UTC-3 fixo) funciona mesmo sem ela.
    if "/" in name:
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            logging.getLogger("healthos.config").warning(
                "APP_TIMEZONE %s não existe neste sistema; use a forma POSIX (ex.: <-03>3). Mantendo o fuso atual.", name)
            return False
    os.environ["TZ"] = name
    time.tzset()
    return True


apply_timezone(settings.APP_TIMEZONE)
