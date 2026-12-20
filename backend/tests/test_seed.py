from datetime import datetime, timezone

from sqlalchemy import func, select

from app import models
from app.security import verify_password
from seed import DEMO_PASSWORD, seed

NOW = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)


def count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_seed_creates_demo_data(db):
    seed(db, NOW)
    assert count(db, models.User) == 6
    admin = db.scalar(select(models.User).where(models.User.email == "admin@ironrent.dev"))
    assert admin.is_admin and verify_password(DEMO_PASSWORD, admin.password_hash)
    assert count(db, models.Equipment, models.Equipment.status == "APROVADO") >= 18
    assert count(db, models.Equipment, models.Equipment.status == "EM_ANALISE") >= 1
    statuses = set(db.scalars(select(models.Booking.status)))
    assert {"PAGA", "EM_ANDAMENTO", "DEVOLVIDA", "EM_DISPUTA", "CONCLUIDA"} <= statuses
    # extrato consistente: cada locação soma zero
    sums = db.execute(select(models.LedgerEntry.booking_id, func.sum(models.LedgerEntry.amount_cents)).group_by(models.LedgerEntry.booking_id)).all()
    assert sums and all(total == 0 for _, total in sums)


def test_seed_is_idempotent(db):
    seed(db, NOW)
    seed(db, NOW)
    assert count(db, models.User) == 6


def test_seeded_data_is_searchable(client, db_sessionmaker):
    with db_sessionmaker() as s:
        seed(s, NOW)
    res = client.get("/search", params={"q": "retroescavadeira", "lat": -23.55, "lon": -46.63}).json()
    assert len(res) >= 2
    assert res == sorted(res, key=lambda r: r["distance_km"])


def test_seed_refuses_production(db, monkeypatch):
    import pytest

    from app.config import settings
    from seed import seed_allowed

    monkeypatch.setattr(settings, "env", "production")
    assert seed_allowed() is False
    monkeypatch.setattr(settings, "env", "development")
    assert seed_allowed() is True


def test_production_demo_needs_strong_password(monkeypatch):
    from app.config import settings
    from seed import demo_password

    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "demo", True)
    monkeypatch.delenv("IRONRENT_DEMO_PASSWORD", raising=False)
    assert demo_password() is None  # sem senha própria: recusa (demo1234 é pública)
    monkeypatch.setenv("IRONRENT_DEMO_PASSWORD", "curta")
    assert demo_password() is None
    monkeypatch.setenv("IRONRENT_DEMO_PASSWORD", "uma-senha-bem-longa")
    assert demo_password() == "uma-senha-bem-longa"
    monkeypatch.setattr(settings, "demo", False)
    assert demo_password() is None  # produção de verdade: nunca


def test_development_uses_known_password_unless_overridden(monkeypatch):
    from app.config import settings
    from seed import demo_password

    monkeypatch.setattr(settings, "env", "development")
    monkeypatch.delenv("IRONRENT_DEMO_PASSWORD", raising=False)
    assert demo_password() == DEMO_PASSWORD
    monkeypatch.setenv("IRONRENT_DEMO_PASSWORD", "outra-senha-qualquer")
    assert demo_password() == "outra-senha-qualquer"


def test_seed_uses_given_password(db):
    seed(db, NOW, password="uma-senha-bem-longa")
    admin = db.scalar(select(models.User).where(models.User.email == "admin@ironrent.dev"))
    assert verify_password("uma-senha-bem-longa", admin.password_hash)
    assert not verify_password(DEMO_PASSWORD, admin.password_hash)
