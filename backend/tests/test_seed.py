from datetime import datetime, timezone

from sqlalchemy import func, select

from app import models
from app.security import verify_password
from seed import DEMO_PASSWORD, attach_demo_photos, seed

NOW = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)


def count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_seed_creates_demo_data(db):
    seed(db, NOW)
    assert count(db, models.User) == 9
    admin = db.scalar(select(models.User).where(models.User.email == "admin@ironrent.dev"))
    assert admin.is_admin and verify_password(DEMO_PASSWORD, admin.password_hash)
    assert count(db, models.Equipment, models.Equipment.status == "APROVADO") >= 18
    assert count(db, models.Equipment, models.Equipment.status == "EM_ANALISE") >= 1
    statuses = set(db.scalars(select(models.Booking.status)))
    assert {"PAGA", "EM_ANDAMENTO", "DEVOLVIDA", "EM_DISPUTA", "CONCLUIDA"} <= statuses
    # extrato consistente: cada locação soma zero
    sums = db.execute(select(models.LedgerEntry.booking_id, func.sum(models.LedgerEntry.amount_cents)).group_by(models.LedgerEntry.booking_id)).all()
    assert sums and all(total == 0 for _, total in sums)


def test_demo_reviews_come_from_finished_rentals(db):
    seed(db, NOW)
    reviews = list(db.scalars(select(models.Review)))
    assert len(reviews) >= 8
    assert len({r.author_id for r in reviews}) >= 4
    for r in reviews:
        b = db.get(models.Booking, r.booking_id)
        assert b.status == "CONCLUIDA" and b.customer_id == r.author_id and b.equipment_id == r.equipment_id
        assert r.created_at > b.returned_at
    assert any(r.owner_reply for r in reviews)
    for eq in db.scalars(select(models.Equipment)):
        mine = [r.rating for r in reviews if r.equipment_id == eq.id]
        assert (eq.rating_count, eq.rating_sum) == (len(mine), sum(mine))


def test_demo_rental_has_a_conversation(db):
    seed(db, NOW)
    msgs = list(db.scalars(select(models.BookingMessage).order_by(models.BookingMessage.id)))
    assert len(msgs) >= 3
    b = db.get(models.Booking, msgs[0].booking_id)
    assert b.status == "PAGA"
    assert {m.sender_id for m in msgs} == {b.customer_id, b.equipment.owner_id}
    assert all(m.created_at < NOW for m in msgs)


def test_seed_is_idempotent(db):
    seed(db, NOW)
    seed(db, NOW)
    assert count(db, models.User) == 9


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


def test_every_demo_machine_gets_a_real_photo_with_credit(db):
    from app.storage import get_storage

    seed(db, NOW)
    approved = list(db.scalars(select(models.Equipment).where(models.Equipment.status == "APROVADO")))
    assert approved and all(eq.photos for eq in approved)
    for eq in approved:
        photo = eq.photos[0]
        assert photo.review_status == "APROVADA"  # já aparece para clientes
        assert photo.credit and "Wikimedia Commons" in photo.credit
        assert photo.credit_url.startswith("https://commons.wikimedia.org/wiki/File:")
        for name in (photo.original_path, photo.treated_path):
            assert get_storage().get(name, private=False)  # o arquivo foi copiado para a mídia


def test_machine_in_review_gets_its_photo_in_the_queue(db):
    seed(db, NOW)
    pending = db.scalar(select(models.Equipment).where(models.Equipment.status == "EM_ANALISE"))
    assert pending.photos and pending.photos[0].review_status == "PENDENTE"


def test_attach_demo_photos_fills_an_older_demo_database(db):
    seed(db, NOW)
    for photo in list(db.scalars(select(models.EquipmentPhoto))):
        db.delete(photo)
    db.commit()
    added = attach_demo_photos(db)
    assert added == count(db, models.Equipment)
    assert attach_demo_photos(db) == 0  # roda de novo sem duplicar
    assert count(db, models.EquipmentPhoto) == added


def test_attach_demo_photos_keeps_photos_the_owner_sent(db):
    seed(db, NOW)
    eq = db.scalar(select(models.Equipment).where(models.Equipment.status == "APROVADO"))
    db.delete(eq.photos[0])
    db.add(models.EquipmentPhoto(equipment_id=eq.id, original_path="a.jpg", treated_path="b.jpg", treatment="AJUSTADA"))
    db.commit()
    attach_demo_photos(db)
    db.refresh(eq)
    assert [p.original_path for p in eq.photos] == ["a.jpg"]


def test_photo_credit_is_in_the_public_listing(client, db_sessionmaker):
    with db_sessionmaker() as s:
        seed(s, NOW)
    res = client.get("/search", params={"q": "retroescavadeira"}).json()
    eq = client.get(f"/equipments/{res[0]['id']}").json()
    assert "Wikimedia Commons" in eq["photos"][0]["credit"]
    assert eq["photos"][0]["credit_url"].startswith("https://commons.wikimedia.org/")
