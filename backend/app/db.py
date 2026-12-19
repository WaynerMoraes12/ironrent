from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, TypeDecorator, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


class UTCDateTime(TypeDecorator):
    """Guarda UTC sem fuso (SQLite não tem fuso) e devolve datetime com tzinfo=UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("datetime sem fuso horário")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None):
    url = url or settings.database_url
    # timeout: espera até 15 s pela trava de escrita do SQLite antes de desistir ("database is locked" → 503)
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
    # Postgres (Neon): o banco dorme e o pooler troca conexões; testar antes de usar e sem
    # comandos preparados no servidor (o pooler em modo transação não os mantém).
    return create_engine(
        url, pool_pre_ping=True, pool_recycle=300, pool_size=5, max_overflow=5,
        connect_args={"prepare_threshold": None},
    )


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
