"""Envio de e-mail da recuperação de senha (SPEC 2026-11-27, cadastro e recuperação de senha).

Três backends, escolhidos por MAIL_PROVIDER:
- `disabled` (padrão): nada é enviado.
- `memory`: guarda as mensagens em `MEMORY_OUTBOX` (testes e uso local; recusado em produção).
- `mailtrap_sandbox`: API HTTPS do Email Sandbox do Mailtrap (porta 443). O endereço do sandbox é
  fixo no código: as mensagens ficam numa caixa de testes e nunca chegam a destinatários reais.

Em todos os casos, `deliver` só aceita destinatários de domínios reservados para testes
(RFC 2606/6761). Falhas viram `MailDeliveryError` com um motivo curto, sem token, corpo ou e-mail.
"""
import asyncio
from dataclasses import dataclass, field
import json
from typing import Callable, Optional
import urllib.error
import urllib.request

from config.settings import settings

RESERVED_TEST_DOMAINS = frozenset({"example.com", "example.org", "example.net"})
RESERVED_TEST_SUFFIXES = (".example", ".test")
SENDER = {"email": "nao-responda@healthos.example", "name": "HealthOS AP2 (demonstração)"}
MAILTRAP_SANDBOX_URL = "https://sandbox.api.mailtrap.io/api/send/{inbox_id}"
TIMEOUT_SECONDS = 10


def is_test_address(email: str) -> bool:
    """E-mail de domínio reservado para testes: example.com/.org/.net ou terminado em .example/.test."""
    domain = (email or "").rsplit("@", 1)[-1].strip().lower() if "@" in (email or "") else ""
    if domain in RESERVED_TEST_DOMAINS:
        return True
    return any(domain.endswith(suffix) and len(domain) > len(suffix) and not domain.startswith(".")
               for suffix in RESERVED_TEST_SUFFIXES)


@dataclass(frozen=True)
class MailMessage:
    # Fora do repr: o texto leva o link com o token, e o destinatário é dado pessoal. Assim nada
    # vaza em logs que imprimem objetos (ex.: avisos de tarefas lentas do asyncio em depuração).
    to: str = field(repr=False)
    subject: str
    text: str = field(repr=False)


class MailDeliveryError(Exception):
    """Falha no envio. A mensagem é só o motivo (ex.: "HTTP 401"), nunca dados da mensagem."""


class DisabledMailBackend:
    name = "disabled"

    async def send(self, message: MailMessage) -> None:
        raise MailDeliveryError("envio de e-mail desligado (MAIL_PROVIDER=disabled)")


class MemoryMailBackend:
    """Caixa de saída em memória, para os testes automatizados e o uso local."""
    name = "memory"

    def __init__(self) -> None:
        self.outbox: list[MailMessage] = []

    async def send(self, message: MailMessage) -> None:
        self.outbox.append(message)


MEMORY_OUTBOX = MemoryMailBackend()


class MailtrapSandboxBackend:
    """Email Sandbox do Mailtrap: POST https://sandbox.api.mailtrap.io/api/send/{inbox_id},
    com `Authorization: Bearer <token>`. `opener` existe para os testes simularem a API."""
    name = "mailtrap_sandbox"

    def __init__(self, token: Optional[str], inbox_id: Optional[str],
                 opener: Callable = urllib.request.urlopen) -> None:
        self.token = (token or "").strip()
        self.inbox_id = (inbox_id or "").strip()
        self.opener = opener

    def _request(self, message: MailMessage) -> urllib.request.Request:
        if not self.token or not self.inbox_id:
            raise MailDeliveryError("credenciais do Mailtrap ausentes")
        if not self.inbox_id.isdigit():
            raise MailDeliveryError("MAILTRAP_INBOX_ID inválido")
        body = json.dumps({"from": SENDER, "to": [{"email": message.to}], "subject": message.subject,
                           "text": message.text, "category": "healthos-ap2"}).encode("utf-8")
        return urllib.request.Request(
            MAILTRAP_SANDBOX_URL.format(inbox_id=self.inbox_id), data=body, method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
                     "User-Agent": "healthos-ap2"})

    def _send_sync(self, message: MailMessage) -> None:
        request = self._request(message)
        try:
            with self.opener(request, timeout=TIMEOUT_SECONDS) as response:
                status = getattr(response, "status", 200)
                if status >= 300:
                    raise MailDeliveryError(f"HTTP {status}")
        except urllib.error.HTTPError as error:
            raise MailDeliveryError(f"HTTP {error.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise MailDeliveryError("falha de comunicação com o Mailtrap") from None

    async def send(self, message: MailMessage) -> None:
        await asyncio.to_thread(self._send_sync, message)


def mail_backend():
    if settings.MAIL_PROVIDER == "memory":
        return MEMORY_OUTBOX
    if settings.MAIL_PROVIDER == "mailtrap_sandbox":
        return MailtrapSandboxBackend(settings.MAILTRAP_API_TOKEN, settings.MAILTRAP_INBOX_ID)
    return DisabledMailBackend()


def mail_enabled() -> bool:
    return settings.MAIL_PROVIDER != "disabled"


async def deliver(message: MailMessage, backend=None) -> None:
    """Envia pela configuração atual. Recusa destinatário fora dos domínios de teste."""
    if not is_test_address(message.to):
        raise MailDeliveryError("destinatário fora dos domínios reservados para testes")
    await (backend or mail_backend()).send(message)
