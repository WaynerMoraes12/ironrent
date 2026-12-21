"""Tarefas periódicas, chamadas pelo agendamento da Vercel (cabeçalho Authorization: Bearer $CRON_SECRET).

Vencem pré-reservas (cancelando a cobrança no gateway), encerram prazos de contestação
(liberando repasses), enviam PIX da fila, apagam envios diretos ao Blob abandonados e limpam
tentativas antigas do limite de requisições.
"""

from __future__ import annotations

import hmac
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from .. import idempotency, ratelimit
from ..config import settings
from ..deps import get_db, get_now
from ..services import booking as svc
from ..services import media, payouts, reconciliation
from ..storage import BlobError

router = APIRouter(tags=["tarefas"])
log = logging.getLogger(__name__)


def _authorized(authorization: str | None = Header(default=None)) -> None:
    expected = f"Bearer {settings.cron_secret}"
    if not settings.cron_secret or not hmac.compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autorizado.")


@router.api_route("/tasks/tick", methods=["GET", "POST"], dependencies=[Depends(_authorized)])
def tick(db: Session = Depends(get_db), now: datetime = Depends(get_now)) -> dict:
    expired = svc.expire_holds(db, now)
    svc.settle_contest_windows(db, now)
    sent = payouts.dispatch_queued(db, now)
    swept = ratelimit.sweep(db, now)
    keys = idempotency.sweep(db, now)
    issues = reconciliation.check_and_alert(db)
    try:
        uploads = media.sweep_incoming(now)
    except BlobError as exc:  # o resto da tarefa já foi feito; a limpeza tenta de novo em 15 min
        log.warning("limpeza de incoming/ falhou: %s", exc)
        uploads = 0
    return {"expired_holds": expired, "sent_payouts": sent, "swept_attempts": swept, "swept_uploads": uploads,
            "swept_idempotency_keys": keys, "reconciliation_issues": issues}
