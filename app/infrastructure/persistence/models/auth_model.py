"""Tabelas novas da autenticação (ADR-031). Só tabelas novas, sem alterar as existentes (ADR-003)."""
from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.models.user_model import Base


class UserAccessProfileModel(Base):
    """Vínculo 1:1 da conta com profissional, paciente ou setor, e estado da conta."""
    __tablename__ = "user_access_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    professional_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("professionals.id"), unique=True)
    patient_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("patients.id"), unique=True)
    sector: Mapped[Optional[str]] = mapped_column(String(30))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class AuthSessionModel(Base):
    """Sessão no servidor. O token nunca é gravado, só o SHA-256 dele."""
    __tablename__ = "auth_sessions"
    __table_args__ = (Index("ix_auth_sessions_user", "user_id", "revoked_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    revoked_reason: Mapped[Optional[str]] = mapped_column(String(40))
    user_agent: Mapped[Optional[str]] = mapped_column(String(200))


class AuthLoginAttemptModel(Base):
    """Tentativas de login para o limite por conta e por IP. Só hashes (HMAC), nunca e-mail ou IP."""
    __tablename__ = "auth_login_attempts"
    __table_args__ = (Index("ix_auth_attempts_email", "email_hash", "attempted_at"),
                      Index("ix_auth_attempts_ip", "ip_hash", "attempted_at"))

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AuditEventActorModel(Base):
    """Autor (usuário e perfil) de cada evento de auditoria, 1:1 com `audit_events`."""
    __tablename__ = "audit_event_actors"

    audit_event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audit_events.id", ondelete="CASCADE"),
                                                      primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    role: Mapped[Optional[str]] = mapped_column(String(40))
