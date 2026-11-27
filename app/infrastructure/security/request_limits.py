"""Limites do cadastro público e da recuperação de senha, por e-mail e globais, em janela de 1 hora.

Em produção não há IP de cliente confiável (README, "Proxy e limite de tentativas"), então os
limites são por e-mail (HMAC com a SECRET_KEY, como as tentativas de login) e um teto global.
"""
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.models.auth_model import AuthRequestEventModel

WINDOW = timedelta(hours=1)
SIGNUP = "SIGNUP"
RESET_REQUEST = "RESET_REQUEST"
RESET_CONFIRM_FAILURE = "RESET_CONFIRM_FAIL"
# tipo -> (limite por e-mail, limite global) na janela
LIMITS: dict[str, tuple[Optional[int], int]] = {
    SIGNUP: (5, 30),
    RESET_REQUEST: (3, 50),
    RESET_CONFIRM_FAILURE: (None, 20),
}


async def _count(session: AsyncSession, kind: str, now: datetime, key_hash: Optional[str] = None) -> int:
    query = select(func.count()).select_from(AuthRequestEventModel).where(
        AuthRequestEventModel.kind == kind, AuthRequestEventModel.occurred_at >= now - WINDOW)
    if key_hash is not None:
        query = query.where(AuthRequestEventModel.key_hash == key_hash)
    return await session.scalar(query) or 0


async def over_limit(session: AsyncSession, kind: str, now: datetime, key_hash: str = "") -> bool:
    per_key, overall = LIMITS[kind]
    if await _count(session, kind, now) >= overall:
        return True
    return per_key is not None and bool(key_hash) and await _count(session, kind, now, key_hash) >= per_key


def record(session: AsyncSession, kind: str, now: datetime, key_hash: str = "") -> None:
    session.add(AuthRequestEventModel(kind=kind, key_hash=key_hash, occurred_at=now))
