"""Backends de e-mail (SPEC 2026-11-27). Sem rede: a API do Mailtrap é simulada por um `opener`
falso que recebe a requisição montada (endereço, cabeçalhos e corpo) e devolve a resposta escolhida."""
import asyncio
import io
import json
import urllib.error

import pytest

from app.infrastructure import mail
from app.infrastructure.mail import (
    MailDeliveryError, MailMessage, MailtrapSandboxBackend, deliver, is_test_address,
)

TOKEN = "token-ficticio-do-teste-0000"
MESSAGE = MailMessage(to="pessoa@clinica.test", subject="Assunto", text="Link secreto: /redefinir-senha#token=abc")


class FakeResponse:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def recording_opener(calls, status=200, error=None):
    def opener(request, timeout):
        calls.append((request, timeout))
        if error:
            raise error
        return FakeResponse(status)
    return opener


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("email, ok", [
    ("a@example.com", True), ("a@example.org", True), ("a@example.net", True), ("a@hospital.example", True),
    ("a@clinica.test", True), ("a@a.test", True), ("a@EXAMPLE.COM", True),
    ("a@gmail.com", False), ("a@example.com.br", False), ("a@notexample.com", False), ("a@.test", False),
    ("a@test", False), ("a@example", False), ("sem-arroba", False), ("", False), ("a@healthos.local", False),
])
def test_only_reserved_test_domains_are_accepted(email, ok):
    assert is_test_address(email) is ok


def test_mailtrap_sandbox_request_uses_https_sandbox_host_and_bearer_token():
    calls = []
    backend = MailtrapSandboxBackend(TOKEN, "4242", opener=recording_opener(calls))
    run(backend.send(MESSAGE))
    (request, timeout), = calls
    assert request.full_url == "https://sandbox.api.mailtrap.io/api/send/4242"
    assert request.get_method() == "POST" and timeout == mail.TIMEOUT_SECONDS
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    body = json.loads(request.data)
    assert body["to"] == [{"email": "pessoa@clinica.test"}] and body["subject"] == "Assunto"
    assert body["from"]["email"].endswith("@healthos.example")


def test_the_real_sending_host_is_never_used():
    """O host de envio real do Mailtrap (send.api) não existe no código: só o sandbox."""
    source = open(mail.__file__, encoding="utf-8").read()
    assert "send.api.mailtrap.io" not in source and "bulk.api.mailtrap.io" not in source
    assert mail.MAILTRAP_SANDBOX_URL.startswith("https://sandbox.api.mailtrap.io/")


@pytest.mark.parametrize("token, inbox, reason", [
    (None, "4242", "credenciais do Mailtrap ausentes"), ("", "4242", "credenciais do Mailtrap ausentes"),
    (TOKEN, None, "credenciais do Mailtrap ausentes"), (TOKEN, "../outra", "MAILTRAP_INBOX_ID inválido"),
])
def test_missing_or_malformed_credentials_fail_before_any_request(token, inbox, reason):
    calls = []
    with pytest.raises(MailDeliveryError, match=reason):
        run(MailtrapSandboxBackend(token, inbox, opener=recording_opener(calls)).send(MESSAGE))
    assert calls == []


@pytest.mark.parametrize("error, reason", [
    (urllib.error.HTTPError("https://sandbox.api.mailtrap.io", 401, "Unauthorized", {}, io.BytesIO(b"bad token")), "HTTP 401"),
    (urllib.error.HTTPError("https://sandbox.api.mailtrap.io", 500, "Erro", {}, io.BytesIO(b"x")), "HTTP 500"),
    (urllib.error.URLError("sem rede"), "falha de comunicação com o Mailtrap"),
    (TimeoutError("tempo esgotado"), "falha de comunicação com o Mailtrap"),
])
def test_failures_become_short_reasons_without_private_data(error, reason):
    with pytest.raises(MailDeliveryError) as raised:
        run(MailtrapSandboxBackend(TOKEN, "4242", opener=recording_opener([], error=error)).send(MESSAGE))
    text = str(raised.value)
    assert text == reason
    for secret in (TOKEN, MESSAGE.to, MESSAGE.text, "token=abc"):
        assert secret not in text and secret not in repr(raised.value)


def test_non_2xx_status_is_a_failure():
    with pytest.raises(MailDeliveryError, match="HTTP 302"):
        run(MailtrapSandboxBackend(TOKEN, "4242", opener=recording_opener([], status=302)).send(MESSAGE))


def test_deliver_refuses_real_recipients_before_any_backend():
    calls = []
    backend = MailtrapSandboxBackend(TOKEN, "4242", opener=recording_opener(calls))
    with pytest.raises(MailDeliveryError, match="domínios reservados"):
        run(deliver(MailMessage(to="pessoa.real@gmail.com", subject="x", text="y"), backend))
    assert calls == []


def test_memory_backend_captures_and_disabled_backend_sends_nothing():
    memory = mail.MemoryMailBackend()
    run(deliver(MESSAGE, memory))
    assert memory.outbox == [MESSAGE]
    with pytest.raises(MailDeliveryError, match="desligado"):
        run(deliver(MESSAGE, mail.DisabledMailBackend()))


def test_message_repr_hides_recipient_and_text():
    assert "clinica.test" not in repr(MESSAGE) and "token=abc" not in repr(MESSAGE)


def test_backend_selection_follows_mail_provider(monkeypatch):
    from config.settings import settings
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "disabled")
    assert isinstance(mail.mail_backend(), mail.DisabledMailBackend) and not mail.mail_enabled()
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "memory")
    assert mail.mail_backend() is mail.MEMORY_OUTBOX
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "mailtrap_sandbox")
    monkeypatch.setattr(settings, "MAILTRAP_API_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "MAILTRAP_INBOX_ID", "4242")
    backend = mail.mail_backend()
    assert isinstance(backend, MailtrapSandboxBackend) and backend.inbox_id == "4242"
