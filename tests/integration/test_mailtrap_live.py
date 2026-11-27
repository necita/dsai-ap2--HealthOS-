"""Envio real pelo Email Sandbox do Mailtrap (SPEC 2026-11-27). DESLIGADO por padrão.

Roda só com HOS_MAILTRAP_LIVE=1 e as credenciais no ambiente (nunca no repositório):
  MAILTRAP_API_TOKEN   token da API com acesso à caixa de testes
  MAILTRAP_INBOX_ID    id numérico da caixa de testes (Sandboxes > caixa > URL ou Integration)
  MAILTRAP_ACCOUNT_ID  id numérico da conta (para listar as mensagens capturadas)

Envia uma mensagem para um destinatário de domínio reservado (.test) e confirma, pela API de
mensagens do sandbox, que ela chegou à caixa de testes. Nada é entregue a destinatários reais.
"""
import asyncio
import json
import os
import time
import urllib.request
import uuid

import pytest

from app.infrastructure.mail import MailMessage, MailtrapSandboxBackend, deliver

LIVE = os.environ.get("HOS_MAILTRAP_LIVE") == "1"
pytestmark = pytest.mark.skipif(not LIVE, reason="teste real do Mailtrap desligado (HOS_MAILTRAP_LIVE=1 para rodar)")


def _messages(token: str, account: str, inbox: str) -> list[dict]:
    request = urllib.request.Request(
        f"https://mailtrap.io/api/accounts/{account}/inboxes/{inbox}/messages",
        headers={"Authorization": f"Bearer {token}", "User-Agent": "healthos-ap2"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())


def test_message_reaches_the_mailtrap_sandbox_inbox():
    token, inbox, account = (os.environ[k] for k in ("MAILTRAP_API_TOKEN", "MAILTRAP_INBOX_ID", "MAILTRAP_ACCOUNT_ID"))
    marker = f"HealthOS AP2 teste {uuid.uuid4().hex[:8]}"
    asyncio.run(deliver(MailMessage(to="destinatario@healthos-ap2.test", subject=marker,
                                    text="Mensagem de teste do HealthOS AP2 (dados fictícios)."),
                        MailtrapSandboxBackend(token, inbox)))
    for _ in range(10):
        found = [m for m in _messages(token, account, inbox) if m.get("subject") == marker]
        if found:
            assert found[0].get("to_email") == "destinatario@healthos-ap2.test"
            return
        time.sleep(2)
    pytest.fail("a mensagem não apareceu na caixa de testes do Mailtrap")
