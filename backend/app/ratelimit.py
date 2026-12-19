"""Limite de requisições com janela deslizante, por IP ou por usuário.

As tentativas ficam no banco (tabela rate_hits), então o limite vale entre várias instâncias
da API. No Postgres, uma trava consultiva por chave impede que duas instâncias contem ao mesmo
tempo; no SQLite há um só processo escrevendo e uma trava de processo basta.

Atrás de proxy, o IP do cliente vem de X-Forwarded-For apenas quando o proxy é confiável
(uvicorn --forwarded-allow-ips, ver Dockerfile); senão todos dividiriam o IP do proxy.
"""

from __future__ import annotations

import hashlib
import math
import threading
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from .config import settings
from .db import utcnow
from .deps import current_user, get_db
from .models import RateHit, User

_LOCAL = threading.Lock()
_NAMESPACE = 0x1A1


def hashed(value: str) -> str:
    """Chave curta e sem o texto original (IP, e-mail) guardado."""
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def hit(db: Session, key: str, limit: int, window_s: float, now: datetime | None = None) -> float:
    """Registra uma tentativa. Devolve 0 se permitida, senão os segundos até liberar."""
    now = now or utcnow()
    h = hashed(key)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:ns, hashtext(:k))"), {"ns": _NAMESPACE, "k": h})
        return _count(db, h, limit, window_s, now)
    with _LOCAL:
        return _count(db, h, limit, window_s, now)


def _count(db: Session, h: str, limit: int, window_s: float, now: datetime) -> float:
    try:
        since = now - timedelta(seconds=window_s)
        n, oldest = db.execute(
            select(func.count(RateHit.id), func.min(RateHit.at)).where(RateHit.key == h, RateHit.at > since)
        ).one()
        if n >= limit:
            return max(0.001, (oldest + timedelta(seconds=window_s) - now).total_seconds())
        db.add(RateHit(key=h, at=now, expires_at=now + timedelta(seconds=window_s)))
        return 0.0
    finally:
        db.commit()  # grava a tentativa e solta a trava antes da requisição seguir


def sweep(db: Session, now: datetime) -> int:
    """Apaga tentativas cuja janela já passou (chamado pela tarefa periódica)."""
    n = db.execute(delete(RateHit).where(RateHit.expires_at <= now)).rowcount
    db.commit()
    return n


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def check(db: Session, name: str, who: str) -> None:
    limit, window = settings.rate_limits[name]
    wait = hit(db, f"{name}:{who}", limit, window)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas em pouco tempo. Tente de novo em instantes.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


def by_ip(name: str):
    def dep(request: Request, db: Session = Depends(get_db)) -> None:
        ip = client_ip(request)
        if ip:  # sem IP conhecido não há chave própria; nunca usar uma chave compartilhada
            check(db, name, ip)

    return dep


def by_user(name: str):
    def dep(user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
        check(db, name, str(user.id))

    return dep
