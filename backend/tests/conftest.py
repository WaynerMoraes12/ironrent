from __future__ import annotations

import itertools
import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from argon2 import PasswordHasher

from app import deps, models, security
from app.config import settings
from app.main import create_app
from app.security import hash_password


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    # argon2 com custo mínimo só nos testes (produção usa os padrões seguros)
    monkeypatch.setattr(security, "_hasher", PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1))


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)

    def set(self, iso: str) -> None:
        self.now = datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Caixa de saída de e-mail limpa a cada teste."""
    from app import mail

    mailer = mail.ConsoleMailer()
    monkeypatch.setattr(mail, "get_mailer", lambda: mailer)
    return mailer.outbox


@pytest.fixture(autouse=True)
def isolated_media(tmp_path, monkeypatch):
    """Nenhum teste grava na pasta de mídia de verdade (a carga de demonstração copia fotos)."""
    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    monkeypatch.setattr(settings, "private_media_dir", tmp_path / "media_private")


@pytest.fixture
def clock() -> Clock:
    return Clock()


# Com IRONRENT_TEST_DATABASE_URL (Postgres), a suíte roda contra ele (job do CI); senão, SQLite em memória.
PG_URL = os.environ.get("IRONRENT_TEST_DATABASE_URL", "")


@pytest.fixture(scope="session")
def _pg_engine():
    if not PG_URL:
        yield None
        return
    from app.config import database_url

    # espera de trava vira erro (lock_timeout) em vez de travar a suíte
    engine = create_engine(database_url(PG_URL), connect_args={"prepare_threshold": None, "options": "-c lock_timeout=10000"})
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    models.Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_sessionmaker(_pg_engine):
    if _pg_engine is not None:
        tables = ", ".join(t.name for t in models.Base.metadata.sorted_tables)
        with _pg_engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        yield sessionmaker(bind=_pg_engine, expire_on_commit=False)
        return
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    models.Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def db(db_sessionmaker):
    with db_sessionmaker() as s:
        yield s


@pytest.fixture
def client(db_sessionmaker, clock, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    monkeypatch.setattr(settings, "private_media_dir", tmp_path / "media_private")
    app = create_app(create_tables=False, warm_up_models=False)

    def _get_db():
        with db_sessionmaker() as s:
            yield s

    app.dependency_overrides[deps.get_db] = _get_db
    app.dependency_overrides[deps.get_now] = lambda: clock.now
    with TestClient(app) as c:
        yield c


_seq = itertools.count()


@pytest.fixture
def make_user(client, db_sessionmaker):
    """Cria um usuário pela API (ou admin direto no banco) e devolve headers de auth."""

    def _make(name: str = "Usuário", admin: bool = False) -> dict:
        email = f"u{next(_seq)}@teste.dev"
        if admin:
            with db_sessionmaker() as s:
                s.add(models.User(email=email, name=name, password_hash=hash_password("senha-forte"), is_admin=True))
                s.commit()
        else:
            r = client.post("/auth/register", json={"email": email, "name": name, "password": "senha-forte"})
            assert r.status_code == 201, r.text
        r = client.post("/auth/login", json={"email": email, "password": "senha-forte"})
        assert r.status_code == 200, r.text
        body = r.json()
        return {"Authorization": f"Bearer {body['token']}", "_id": body["user"]["id"], "_email": email}

    return _make


def auth(h: dict) -> dict:
    return {"Authorization": h["Authorization"]}


@pytest.fixture
def owner(make_user):
    return make_user("Locadora Terra")


@pytest.fixture
def customer(make_user):
    return make_user("Construtora Cliente")


@pytest.fixture
def admin(make_user):
    return make_user("Admin", admin=True)
