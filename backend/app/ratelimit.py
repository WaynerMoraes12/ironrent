"""Limite de requisições em memória (janela deslizante), por IP ou por usuário.

Vale por processo: com vários processos, cada um conta o seu. Para isso basta um
proxy (nginx limit_req) na frente; aqui o objetivo é barrar abuso óbvio.

Atrás de proxy, o IP do cliente vem de X-Forwarded-For apenas quando o proxy é confiável
(uvicorn --forwarded-allow-ips, ver Dockerfile); senão todos dividiriam o IP do proxy.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from fastapi import Depends, HTTPException, Request, status

from .config import settings
from .deps import current_user
from .models import User


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_s: float) -> float:
        """Registra uma tentativa. Devolve 0 se permitida, senão os segundos até liberar."""
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - window_s:
                q.popleft()
            if len(q) >= limit:
                return q[0] + window_s - now
            q.append(now)
            return 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def check(name: str, who: str) -> None:
    limit, window = settings.rate_limits[name]
    wait = limiter.hit(f"{name}:{who}", limit, window)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas em pouco tempo. Tente de novo em instantes.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


def by_ip(name: str):
    def dep(request: Request) -> None:
        ip = client_ip(request)
        if ip:  # sem IP conhecido não há chave própria; nunca usar uma chave compartilhada
            check(name, ip)

    return dep


def by_user(name: str):
    def dep(user: User = Depends(current_user)) -> None:
        check(name, str(user.id))

    return dep
