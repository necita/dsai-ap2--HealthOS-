"""Serialização das reservas de um mesmo profissional (SPEC 2026-12-01-agendamento-pelo-paciente, ADR-033).

A reserva confere os horários livres e depois grava. Sem serialização, duas requisições simultâneas
para o mesmo horário passam pela conferência antes de qualquer gravação e as duas são gravadas.

Duas camadas, ambas mantidas até a gravação ser confirmada (quem usa a trava faz o commit dentro dela):
- trava por profissional no processo. É um `threading.Lock` tentado sem bloquear o loop, para valer
  também entre loops e threads diferentes (o TestClient usa um loop por requisição);
- no PostgreSQL, `SELECT ... FOR UPDATE` na linha do profissional, que serializa também entre
  processos e instâncias. O SQLite não tem bloqueio por linha; a trava do processo cobre a instância
  única usada nos testes e no desenvolvimento.
"""
import asyncio
import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.exceptions.common import ConflictError
from app.infrastructure.persistence.models.professional_model import ProfessionalModel

WAIT_SECONDS = 10.0
_POLL_SECONDS = 0.01
_locks: dict[uuid.UUID, threading.Lock] = {}
_registry = threading.Lock()


def _lock_for(professional_id: uuid.UUID) -> threading.Lock:
    with _registry:
        return _locks.setdefault(professional_id, threading.Lock())


@asynccontextmanager
async def professional_booking_guard(session: AsyncSession, professional_id: uuid.UUID,
                                     wait_seconds: float = WAIT_SECONDS) -> AsyncIterator[None]:
    lock = _lock_for(professional_id)
    deadline = time.monotonic() + wait_seconds
    while not lock.acquire(blocking=False):
        if time.monotonic() >= deadline:
            raise ConflictError("A agenda deste médico está sendo atualizada. Tente novamente em instantes.")
        await asyncio.sleep(_POLL_SECONDS)
    try:
        if session.get_bind().dialect.name == "postgresql":
            await session.execute(
                select(ProfessionalModel.id).where(ProfessionalModel.id == professional_id).with_for_update())
        yield
    finally:
        lock.release()
