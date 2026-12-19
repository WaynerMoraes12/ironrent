"""Trava por usuário para operações de saldo (saque, multa).

No Postgres usa uma trava consultiva da transação (pg_advisory_xact_lock), que vale entre
instâncias da API e cai sozinha no commit ou rollback. No SQLite (desenvolvimento e testes) há
um único processo escrevendo, e uma trava de processo basta.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session

_LOCAL = threading.RLock()
_NAMESPACE = 0x1A0  # separa estas travas de outras que o banco possa ter


@contextmanager
def user_lock(db: Session, user_id: int) -> Iterator[None]:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:ns, :id)"), {"ns": _NAMESPACE, "id": user_id})
        yield
        return
    with _LOCAL:
        yield
