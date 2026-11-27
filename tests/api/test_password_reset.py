"""Recuperação de senha (SPEC 2026-11-27): token seguro, temporário e de uso único, e-mail capturado
no backend em memória (nunca sai da máquina), resposta genérica e sessões revogadas. Dados fictícios."""
import hashlib
import logging
import re

from sqlalchemy import create_engine, text
import pytest

from app.infrastructure import mail as mail_module
from app.infrastructure.security import request_limits
from app.infrastructure.security.password_reset_service import INVALID_LINK, RESET_REQUESTED, RESET_UNAVAILABLE
from config.settings import settings

API = "/api/v1"
REQUEST = f"{API}/auth/password-reset/request"
CONFIRM = f"{API}/auth/password-reset/confirm"
LOGIN = f"{API}/auth/login"
NEW_PASSWORD = "Nova-Senha-Ficticia-2026"
TOKEN = re.compile(r"/redefinir-senha#token=([A-Za-z0-9_-]+)")


def _sql(statement: str, **params):
    assert "healthos-tests-" in settings.DATABASE_URL  # só o banco descartável dos testes
    engine = create_engine(settings.DATABASE_URL)
    with engine.begin() as conn:
        result = conn.execute(text(statement), params)
        rows = result.all() if result.returns_rows else None
    engine.dispose()
    return rows


@pytest.fixture
def outbox(client, monkeypatch):
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "memory")
    mail_module.MEMORY_OUTBOX.outbox.clear()
    _sql("DELETE FROM auth_request_events")
    return mail_module.MEMORY_OUTBOX.outbox


@pytest.fixture
def operational(accounts):
    """Conta operacional (não é de demonstração), elegível para recuperar a senha."""
    return accounts.make(is_demo=False)


def _token_for(outbox, email) -> str:
    messages = [m for m in outbox if m.to == email]
    assert messages, "nenhum e-mail capturado"
    return TOKEN.search(messages[-1].text).group(1)


def _production_logs(caplog):
    """O que sairia nos logs de produção: nível INFO (main.py) e tudo dos loggers da aplicação."""
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.DEBUG, logger="healthos")


def _ask(anonymous, email):
    response = anonymous.post(REQUEST, json={"email": email})
    assert response.status_code == 202 and response.json()["detail"] == RESET_REQUESTED, response.text
    return response


def test_existing_and_unknown_emails_get_the_same_answer(outbox, anonymous, operational):
    known = anonymous.post(REQUEST, json={"email": operational})
    unknown = anonymous.post(REQUEST, json={"email": "ninguem-cadastrado@clinica.test"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (202, {"detail": RESET_REQUESTED})
    assert [m.to for m in outbox] == [operational]  # só a conta existente recebe


def test_token_is_random_and_only_its_hash_is_stored(outbox, anonymous, operational):
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    assert len(token) >= 43  # 256 bits em base64url
    rows = _sql("SELECT t.token_hash, t.expires_at, t.created_at FROM password_reset_tokens t JOIN users u "
                "ON u.id = t.user_id WHERE u.email = :e", e=operational)
    assert rows[-1][0] == hashlib.sha256(token.encode()).hexdigest()
    assert not _sql("SELECT 1 FROM password_reset_tokens WHERE token_hash = :t", t=token)
    _ask(anonymous, operational)
    assert _token_for(outbox, operational) != token  # um token novo a cada pedido


def test_valid_token_changes_the_password_and_revokes_sessions(outbox, anonymous, operational, accounts):
    old_session = accounts.login(accounts.new_client(), operational)
    assert old_session.get(f"{API}/auth/me").status_code == 200
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    assert anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 204
    assert old_session.get(f"{API}/auth/me").status_code == 401  # sessões antigas revogadas
    assert anonymous.post(LOGIN, json={"email": operational, "password": accounts.password}).status_code == 401
    assert anonymous.post(LOGIN, json={"email": operational, "password": NEW_PASSWORD}).status_code == 200
    reasons = _sql("SELECT revoked_reason FROM auth_sessions s JOIN users u ON u.id = s.user_id WHERE u.email = :e",
                   e=operational)
    assert ("SENHA_REDEFINIDA",) in reasons


def test_token_is_single_use(outbox, anonymous, operational):
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    assert anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 204
    again = anonymous.post(CONFIRM, json={"token": token, "new_password": "Outra-Senha-Ficticia-9"})
    assert again.status_code == 400 and again.json()["detail"] == INVALID_LINK


def test_expired_token_is_refused(outbox, anonymous, operational):
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    _sql("UPDATE password_reset_tokens SET expires_at = '2000-01-01 00:00:00.000000' WHERE token_hash = :h",
         h=hashlib.sha256(token.encode()).hexdigest())
    response = anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    assert response.status_code == 400 and response.json()["detail"] == INVALID_LINK


def test_validity_is_30_minutes(outbox, anonymous, operational):
    _ask(anonymous, operational)
    created, expires = _sql("SELECT t.created_at, t.expires_at FROM password_reset_tokens t JOIN users u "
                            "ON u.id = t.user_id WHERE u.email = :e ORDER BY t.created_at DESC", e=operational)[0]
    from datetime import datetime
    delta = datetime.fromisoformat(str(expires)) - datetime.fromisoformat(str(created))
    assert settings.PASSWORD_RESET_MINUTES == 30 and delta.total_seconds() == 30 * 60


@pytest.mark.parametrize("token", ["token-inventado-0000000000000000000000000", "x", "a" * 199])
def test_invalid_token_is_refused(outbox, anonymous, token):
    response = anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    assert response.status_code == 400 and response.json()["detail"] == INVALID_LINK


def test_new_request_invalidates_the_previous_token(outbox, anonymous, operational):
    _ask(anonymous, operational)
    first = _token_for(outbox, operational)
    _ask(anonymous, operational)
    second = _token_for(outbox, operational)
    assert anonymous.post(CONFIRM, json={"token": first, "new_password": NEW_PASSWORD}).status_code == 400
    assert anonymous.post(CONFIRM, json={"token": second, "new_password": NEW_PASSWORD}).status_code == 204


@pytest.mark.parametrize("weak, message", [("curta", "pelo menos"), ("senha12345", "muito comum")])
def test_new_password_must_follow_the_policy_and_keeps_the_token(outbox, anonymous, operational, weak, message):
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    refused = anonymous.post(CONFIRM, json={"token": token, "new_password": weak})
    assert refused.status_code == 400 and message in refused.json()["detail"]
    assert anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 204


def test_shared_demo_accounts_cannot_be_reset(outbox, anonymous, accounts):
    demo = accounts.make(is_demo=True)
    _ask(anonymous, demo)
    _ask(anonymous, accounts.admin_email)
    assert outbox == []


def test_pending_or_inactive_accounts_cannot_be_reset(outbox, anonymous, accounts, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_SIGNUP_ENABLED", True)
    pending = "pendente-recuperacao@clinica.test"
    response = anonymous.post(f"{API}/auth/register", json={
        "full_name": "Pessoa Pendente Fictícia", "email": pending, "cpf": "529.982.247-25",
        "phone": "(91) 97777-6666", "account_type": "PACIENTE", "password": NEW_PASSWORD,
        "password_confirmation": NEW_PASSWORD, "fictitious_data": True})
    assert response.status_code == 202
    _ask(anonymous, pending)
    _ask(anonymous, accounts.make(is_demo=False, active=False))
    assert outbox == []


def test_legacy_owner_of_the_schedule_is_never_reset(outbox, anonymous):
    _ask(anonymous, "medico.demo@healthos.local")
    assert outbox == []


def test_requests_are_limited_per_email_and_globally(outbox, anonymous, operational, accounts, monkeypatch):
    monkeypatch.setitem(request_limits.LIMITS, request_limits.RESET_REQUEST, (2, 4))
    for _ in range(3):
        _ask(anonymous, operational)  # a resposta não muda quando o limite é atingido
    assert len([m for m in outbox if m.to == operational]) == 2
    other = accounts.make(is_demo=False)
    _ask(anonymous, other)
    _ask(anonymous, other)
    assert len([m for m in outbox if m.to == other]) == 1  # teto global: 4 pedidos na janela


def test_invalid_token_attempts_are_limited(outbox, anonymous, monkeypatch):
    monkeypatch.setitem(request_limits.LIMITS, request_limits.RESET_CONFIRM_FAILURE, (None, 3))
    for _ in range(3):
        assert anonymous.post(CONFIRM, json={"token": "chute-0000000000000000000000",
                                             "new_password": NEW_PASSWORD}).status_code == 400
    blocked = anonymous.post(CONFIRM, json={"token": "chute-0000000000000000000000", "new_password": NEW_PASSWORD})
    assert blocked.status_code == 429


def test_reset_is_unavailable_without_a_mail_provider(client, anonymous, monkeypatch):
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "disabled")
    response = anonymous.post(REQUEST, json={"email": "qualquer@clinica.test"})
    assert response.status_code == 403 and response.json()["detail"] == RESET_UNAVAILABLE
    assert anonymous.get(f"{API}/auth/features").json()["password_reset_enabled"] is False


def test_reset_requires_the_csrf_header(outbox, operational):
    from fastapi.testclient import TestClient
    import main
    bare = TestClient(main.app)
    assert bare.post(REQUEST, json={"email": operational}).status_code == 403
    assert bare.post(CONFIRM, json={"token": "x", "new_password": NEW_PASSWORD}).status_code == 403
    assert outbox == []


def test_mail_failure_invalidates_the_token_and_leaks_nothing(outbox, anonymous, operational, monkeypatch, caplog):
    sent = {}

    class Broken:
        async def send(self, message):
            sent["text"] = message.text
            raise mail_module.MailDeliveryError("HTTP 401")

    monkeypatch.setattr(mail_module, "mail_backend", lambda: Broken())
    _production_logs(caplog)
    _ask(anonymous, operational)
    token = TOKEN.search(sent["text"]).group(1)
    assert anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 400
    assert "e-mail não enviado (HTTP 401)" in caplog.text
    assert token not in caplog.text and operational not in caplog.text


def test_no_password_or_token_in_logs_or_audit(outbox, anonymous, operational, caplog, db_rows):
    _production_logs(caplog)
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    anonymous.post(CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    rows = db_rows("SELECT event_type, summary, data FROM audit_events WHERE event_type IN "
                   "('RECUPERACAO_SOLICITADA', 'SENHA_REDEFINIDA')")
    assert {r[0] for r in rows} == {"RECUPERACAO_SOLICITADA", "SENHA_REDEFINIDA"}
    recorded = " ".join(str(v) for row in rows for v in row) + caplog.text
    for secret in (token, NEW_PASSWORD, hashlib.sha256(token.encode()).hexdigest()):
        assert secret not in recorded


def test_link_uses_the_configured_public_origin_in_production(outbox, anonymous, operational, monkeypatch):
    """Em produção o link nunca usa o Host enviado pelo cliente (evita link para outro domínio)."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://healthos-ap2.example")
    anonymous.post(REQUEST, json={"email": operational}, headers={"Origin": "https://healthos-ap2.example",
                                                                   "Host": "atacante.example"})
    assert outbox and outbox[-1].text.count("https://healthos-ap2.example/redefinir-senha#token=") == 1


# --- concorrência (revisão de 27/11) ---------------------------------------------------------

import asyncio
from datetime import datetime
from unittest.mock import patch
import uuid

from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.infrastructure.persistence.database import async_database_url
from app.infrastructure.security.auth_service import AuthError
from app.infrastructure.security.password_reset_service import PasswordResetService, account_for_update


async def _with_sessions(work):
    """Sessões próprias no event loop do teste, sobre o banco descartável (o engine da aplicação
    pertence ao event loop do TestClient)."""
    engine = create_async_engine(async_database_url(settings.DATABASE_URL), poolclass=NullPool)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        return await work(factory)
    finally:
        await engine.dispose()


async def _confirm(factory, token, password):
    async with factory() as session:
        try:
            await PasswordResetService(session).confirm(token, password)
            await session.commit()
            return "ok"
        except AuthError as error:
            await session.rollback()
            return error.status


def _race(token, passwords, consume=None):
    """As confirmações terminam a leitura (token livre para todas) antes de qualquer escrita."""
    barrier = asyncio.Barrier(len(passwords))
    original = PasswordResetService._eligible

    async def eligible_then_wait(self, user):
        result = await original(self, user)
        await asyncio.wait_for(barrier.wait(), 10)
        return result

    async def work(factory):
        patches = [patch.object(PasswordResetService, "_eligible", eligible_then_wait)]
        if consume is not None:
            patches.append(patch.object(PasswordResetService, "_consume", consume))
        for item in patches:
            item.start()
        try:
            return await asyncio.gather(*(_confirm(factory, token, pw) for pw in passwords))
        finally:
            for item in patches:
                item.stop()
    return asyncio.run(_with_sessions(work))


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def test_concurrent_confirmations_consume_the_token_only_once(outbox, anonymous, operational, accounts):
    session_before = accounts.login(accounts.new_client(), operational)
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    first, second = "Senha-Corrida-Ficticia-1", "Senha-Corrida-Ficticia-2"
    results = _race(token, [first, second])
    assert sorted(map(str, results)) == ["400", "ok"], results
    winner, loser = (first, second) if results[0] == "ok" else (second, first)
    assert anonymous.post(LOGIN, json={"email": operational, "password": winner}).status_code == 200
    assert anonymous.post(LOGIN, json={"email": operational, "password": loser}).status_code == 401
    assert _sql("SELECT used_at FROM password_reset_tokens WHERE token_hash = :h", h=_digest(token))[0][0] is not None
    assert session_before.get(f"{API}/auth/me").status_code == 401  # sessões revogadas na mesma transação


def test_three_concurrent_confirmations_only_one_wins(outbox, anonymous, operational):
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    results = _race(token, ["Senha-Tripla-Ficticia-1", "Senha-Tripla-Ficticia-2", "Senha-Tripla-Ficticia-3"])
    assert results.count("ok") == 1 and results.count(400) == 2, results


def test_race_control_non_atomic_consumption_would_let_both_succeed(outbox, anonymous, operational):
    """Controle: com um consumo que não confere o estado (o comportamento anterior), a mesma
    corrida deixa as duas requisições trocarem a senha. É isso que o consumo atômico impede."""
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)

    async def always_consumes(self, token_id, now):
        return True
    results = _race(token, ["Senha-Controle-Ficticia-1", "Senha-Controle-Ficticia-2"], consume=always_consumes)
    assert results == ["ok", "ok"]


@pytest.mark.parametrize("change", [
    "UPDATE password_reset_tokens SET expires_at = '2000-01-01 00:00:00.000000' WHERE token_hash = :h",
    "UPDATE password_reset_tokens SET invalidated_at = '2026-01-01 00:00:00.000000' WHERE token_hash = :h",
    "UPDATE password_reset_tokens SET used_at = '2026-01-01 00:00:00.000000' WHERE token_hash = :h",
])
def test_consumption_is_conditioned_on_validity(outbox, anonymous, operational, change):
    """O UPDATE de consumo só altera token livre, não invalidado e dentro da validade."""
    _ask(anonymous, operational)
    token = _token_for(outbox, operational)
    token_id = uuid.UUID(str(_sql("SELECT id FROM password_reset_tokens WHERE token_hash = :h", h=_digest(token))[0][0]))
    _sql(change, h=_digest(token))

    async def work(factory):
        async with factory() as session:
            consumed = await PasswordResetService(session)._consume(token_id, datetime.now())
            await session.rollback()
            return consumed
    assert asyncio.run(_with_sessions(work)) is False


def test_concurrent_requests_leave_only_the_newest_token_active(outbox, operational):
    async def work(factory):
        async def one():
            async with factory() as session:
                mail = await PasswordResetService(session).request_reset(operational, "http://testserver")
                await session.commit()
                return mail
        return await asyncio.gather(*(one() for _ in range(3)))
    mails = asyncio.run(_with_sessions(work))
    assert all(m is not None for m in mails)
    rows = _sql("SELECT t.created_at, t.used_at IS NULL AND t.invalidated_at IS NULL FROM password_reset_tokens t "
                "JOIN users u ON u.id = t.user_id WHERE u.email = :e", e=operational)
    active = [r for r in rows if r[1]]
    assert len(rows) == 3 and len(active) == 1
    assert active[0][0] == max(r[0] for r in rows)  # só o mais recente continua válido


def test_request_locks_the_account_row_on_postgresql(outbox):
    """O pedido lê a conta com SELECT ... FOR UPDATE (PostgreSQL): pedidos simultâneos da mesma conta
    esperam um ao outro, e cada um invalida o token do anterior. No SQLite a cláusula é omitida."""
    query = account_for_update("pessoa@clinica.test")
    assert str(query.compile(dialect=postgresql.dialect())).rstrip().endswith("FOR UPDATE")
    assert "FOR UPDATE" not in str(query.compile(dialect=sqlite.dialect()))
    calls = []

    def spy(email):
        calls.append(email)
        return account_for_update(email)

    async def work(factory):
        with patch("app.infrastructure.security.password_reset_service.account_for_update", spy):
            async with factory() as session:
                await PasswordResetService(session).request_reset("ninguem-lock@clinica.test", "http://testserver")
                await session.rollback()
    asyncio.run(_with_sessions(work))
    assert calls == ["ninguem-lock@clinica.test"]
