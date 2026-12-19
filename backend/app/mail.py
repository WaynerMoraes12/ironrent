"""Envio de e-mail.

Em desenvolvimento e nos testes, o e-mail vai para o log (e fica numa caixa de saída em
memória). Com RESEND_API_KEY configurada, sai pelo Resend. Uma falha de envio nunca
derruba a ação que pediu o e-mail: ela só fica no log.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from .config import settings

log = logging.getLogger("ironrent.mail")


@dataclass(frozen=True)
class Message:
    to: str
    subject: str
    text: str


class Mailer(Protocol):
    def send(self, message: Message) -> None: ...


class ConsoleMailer:
    def __init__(self) -> None:
        self.outbox: list[Message] = []

    def send(self, message: Message) -> None:
        self.outbox.append(message)
        log.info("e-mail para %s: %s\n%s", message.to, message.subject, message.text)


class ResendMailer:
    URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, sender: str, client: httpx.Client | None = None) -> None:
        self._key = api_key
        self._sender = sender
        self._client = client or httpx.Client(timeout=10)

    def send(self, message: Message) -> None:
        r = self._client.post(
            self.URL,
            headers={"Authorization": f"Bearer {self._key}"},
            json={"from": self._sender, "to": [message.to], "subject": message.subject, "text": message.text},
        )
        r.raise_for_status()


_console = ConsoleMailer()


def get_mailer() -> Mailer:
    if settings.resend_api_key:
        return ResendMailer(settings.resend_api_key, settings.mail_from)
    return _console


def send(to: str, subject: str, text: str) -> bool:
    """Envia sem nunca levantar erro. Devolve se deu certo."""
    message = Message(to=to, subject=subject, text=text + SIGNATURE)
    try:
        get_mailer().send(message)
        return True
    except Exception:  # noqa: BLE001 - e-mail nunca derruba a ação principal
        log.exception("falha ao enviar e-mail para %s (%s)", to, subject)
        return False


SIGNATURE = "\n\n—\nIronRent · locação de máquinas pesadas\nEste e-mail foi enviado automaticamente; não é preciso responder."


def link(path: str) -> str:
    return settings.public_url.rstrip("/") + path
