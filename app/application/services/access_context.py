"""Identidade da requisição, sempre derivada da sessão validada no servidor (ADR-031, RS-13)."""
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Optional
import uuid


@dataclass(frozen=True)
class AccessContext:
    user_id: uuid.UUID
    session_id: uuid.UUID
    full_name: str
    email: str
    role: Optional[str]
    permissions: frozenset[str]
    professional_id: Optional[uuid.UUID] = None
    patient_id: Optional[uuid.UUID] = None
    sector: Optional[str] = None
    is_demo: bool = False
    must_change_password: bool = False

    def can(self, permission: str) -> bool:
        return permission in self.permissions


# Autor das ações da requisição atual, lido pela auditoria. Definido pela dependência de
# autorização; fica vazio em tarefas sem usuário (ex.: avaliação periódica de alertas).
current_actor: ContextVar[Optional[AccessContext]] = ContextVar("healthos_current_actor", default=None)
