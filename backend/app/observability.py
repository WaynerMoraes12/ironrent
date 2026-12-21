"""Rastreio de requisições em produção.

- Cada requisição ganha um id (ou mantém o ``X-Request-ID`` que veio da Vercel/do app, se seguro).
  Ele volta no cabeçalho da resposta e entra em todo log escrito durante a requisição.
- Uma linha JSON por requisição no logger ``ironrent.access``: método, modelo da rota
  (``/bookings/{booking_id}``, não o id), status e duração. Sem cabeçalhos nem corpo.
- ``Server-Timing`` mostra o tempo da API no DevTools do navegador.
- Erro inesperado vira 500 com o id, para o cliente informar ao suporte, e o traceback vai ao log.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from contextvars import ContextVar

from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_access = logging.getLogger("ironrent.access")
_errors = logging.getLogger("ironrent.errors")


class RequestIdFilter(logging.Filter):
    """Põe o id da requisição atual em todo registro de log (``record.request_id``)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "request_id": getattr(record, "request_id", None),
        }
        msg = record.getMessage()
        try:
            parsed = json.loads(msg) if msg.startswith("{") else None
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):  # campos do evento, sem trocar nível, origem nem id
            out.update({k: v for k, v in parsed.items() if k not in out})
        else:
            out["msg"] = msg
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


_configured = False


def configure_logging(level: int = logging.INFO) -> None:
    """Logs da aplicação (``app.*`` e ``ironrent.*``) saem em JSON, uma linha por evento."""
    global _configured
    if _configured:
        return
    _configured = True
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIdFilter())
    for name in ("app", "ironrent"):
        logger = logging.getLogger(name)
        logger.setLevel(level)
        logger.addHandler(handler)
        logger.propagate = True


def _incoming_id(scope: Scope) -> str:
    for key, value in scope.get("headers") or ():
        if key == b"x-request-id":
            raw = value.decode("latin-1")
            if _SAFE_ID.fullmatch(raw):
                return raw
            break
    return uuid.uuid4().hex


class RequestContextMiddleware:
    """ASGI puro (sem BaseHTTPMiddleware): não quebra streaming nem o contexto das dependências."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rid = _incoming_id(scope)
        token = request_id.set(rid)
        started = time.perf_counter()
        state = {"status": 500, "sent": False}

        def elapsed_ms() -> float:
            return round((time.perf_counter() - started) * 1000, 2)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                state["status"], state["sent"] = message["status"], True
                headers = list(message.get("headers") or [])
                headers.append((b"x-request-id", rid.encode()))
                headers.append((b"server-timing", f"app;dur={elapsed_ms()}".encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            _errors.exception("erro não tratado em %s %s", scope.get("method"), _route(scope))
            if state["sent"]:
                raise
            body = json.dumps({"detail": "Erro interno. Informe este código ao suporte.", "request_id": rid}).encode()
            await send_with_headers({"type": "http.response.start", "status": 500,
                                     "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
        finally:
            _access.info(json.dumps({
                "event": "request", "request_id": rid, "method": scope.get("method"), "route": _route(scope),
                "status": state["status"], "duration_ms": elapsed_ms(),
            }))
            request_id.reset(token)


def _route(scope: Scope) -> str:
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path or "<sem rota>"
