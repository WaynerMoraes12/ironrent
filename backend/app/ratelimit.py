"""Limite de requisições em memória (janela deslizante), por IP ou por usuário.

Vale por processo: com vários processos, cada um conta o seu. Para isso basta um
proxy (nginx limit_req) na frente; aqui o objetivo é barrar abuso óbvio.

Atrás de proxy, o IP do cliente vem de X-Forwarded-For apenas quando o proxy é confiável
(uvicorn --forwarded-allow-ips, ver Dockerfile); senão todos dividiriam o IP do proxy.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status

from .config import settings
from .deps import current_user
from .models import User


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic, sweep_every: int = 1000) -> None:
        self._hits: dict[str, tuple[float, deque[float]]] = {}  # chave → (janela, horários)
        self._lock = threading.Lock()
        self._clock = clock
        self._sweep_every = sweep_every
        self._calls = 0

    def hit(self, key: str, limit: int, window_s: float) -> float:
        """Registra uma tentativa. Devolve 0 se permitida, senão os segundos até liberar."""
        now = self._clock()
        with self._lock:
            self._calls += 1
            if self._calls % self._sweep_every == 0:
                self._sweep(now)
            _, q = self._hits.setdefault(key, (window_s, deque()))
            while q and q[0] <= now - window_s:
                q.popleft()
            if len(q) >= limit:
                return q[0] + window_s - now
            q.append(now)
            return 0.0

    def _sweep(self, now: float) -> None:
        """Esquece chaves sem tentativa dentro da janela (a memória não cresce com chaves novas)."""
        stale = [k for k, (window, q) in self._hits.items() if not q or q[-1] <= now - window]
        for k in stale:
            del self._hits[k]

    def size(self) -> int:
        return len(self._hits)

    def keys(self) -> list[str]:
        with self._lock:
            return list(self._hits)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def hashed(value: str) -> str:
    """Chave curta e sem o texto digitado (e-mail) guardado em memória."""
    return hashlib.sha256(value.encode()).hexdigest()[:24]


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
