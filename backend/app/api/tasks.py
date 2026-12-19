"""Tarefas periódicas, chamadas pelo agendamento da Vercel (cabeçalho Authorization: Bearer $CRON_SECRET).

Vencem pré-reservas (cancelando a cobrança no gateway), encerram prazos de contestação
(liberando repasses) e limpam tentativas antigas do limite de requisições.
"""

from __future__ import annotations

import hmac
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from .. import ratelimit
from ..config import settings
from ..deps import get_db, get_now
from ..services import booking as svc

router = APIRouter(tags=["tarefas"])


def _authorized(authorization: str | None = Header(default=None)) -> None:
    expected = f"Bearer {settings.cron_secret}"
    if not settings.cron_secret or not hmac.compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autorizado.")


@router.api_route("/tasks/tick", methods=["GET", "POST"], dependencies=[Depends(_authorized)])
def tick(db: Session = Depends(get_db), now: datetime = Depends(get_now)) -> dict:
    expired = svc.expire_holds(db, now)
    svc.settle_contest_windows(db, now)
    swept = ratelimit.sweep(db, now)
    return {"expired_holds": expired, "swept_attempts": swept}
