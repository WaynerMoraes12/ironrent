"""Pequenos problemas da revisão final: cada teste reproduz um deles."""

from __future__ import annotations

import io
from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import select

from app import engine, engine_fallback, models
from app.config import Settings, validate_settings
from app.services import booking as svc

from .booking_helpers import paid_booking
from .conftest import auth
from .helpers import CAMPINAS, CURITIBA, SP, approved_equipment


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=100_000)


class _CountingProvider:
    def __init__(self):
        from app.payments.simulated import SimulatedProvider

        self.inner = SimulatedProvider()
        self.charges = 0

    is_async = False

    def create_charge(self, **kw):
        self.charges += 1
        return self.inner.create_charge(**kw)

    def cancel_charge(self, charge_id):
        return None

    def refund(self, *a):
        return self.inner.refund(*a)

    def transfer(self, **kw):
        return self.inner.transfer(**kw)


def test_stale_dispute_resolution_does_not_charge_again(client, db, clock, owner, customer, admin, eq, monkeypatch):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    client.post(f"/bookings/{b['id']}/start", headers=auth(owner))
    clock.set("2027-03-15T12:00:00")
    client.post(f"/bookings/{b['id']}/report-return", json={"reason": "Devolvi"}, headers=auth(customer))
    stale = db.get(models.Booking, b["id"])  # leitura feita antes da outra decisão
    r = client.post(f"/admin/bookings/{b['id']}/resolve", json={"items": [], "returned_date": "2027-03-14"}, headers=auth(admin))
    assert r.status_code == 200, r.text
    counting = _CountingProvider()
    monkeypatch.setattr(svc, "get_provider", lambda: counting)
    with pytest.raises(HTTPException) as exc:
        svc.resolve_dispute(db, stale, db.get(models.User, admin["_id"]), [], date(2027, 3, 14), clock.now)
    assert exc.value.status_code == 409
    assert counting.charges == 0


def test_units_cannot_drop_below_what_is_booked(client, customer, owner, eq):
    paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12", units=2)
    r = client.patch(f"/equipments/{eq['id']}", json={"units": 1}, headers=auth(owner))
    assert r.status_code == 409
    assert "2 unidade" in r.json()["detail"]
    assert client.patch(f"/equipments/{eq['id']}", json={"units": 3}, headers=auth(owner)).status_code == 200


def test_search_finds_the_nearest_even_past_the_candidate_cap(client, owner, admin, monkeypatch):
    from app.api import search

    monkeypatch.setattr(search, "MAX_CANDIDATES", 2)
    for name, (lat, lon) in (("Longe A", CURITIBA), ("Longe B", CURITIBA), ("Perto", CAMPINAS)):
        approved_equipment(client, owner, admin, name=name, lat=lat, lon=lon)
    r = client.get("/search", params={"lat": CAMPINAS[0], "lon": CAMPINAS[1]})
    assert [e["name"] for e in r.json()][0] == "Perto"


def test_simultaneous_registration_with_same_email_is_409(client, db_sessionmaker, monkeypatch):
    from app.api import auth as auth_api

    real_hash = auth_api.hash_password

    def racing_hash(pw):  # outro cadastro com o mesmo e-mail termina enquanto este calcula o hash
        with db_sessionmaker() as s:
            s.add(models.User(email="corrida@teste.dev", name="Outro", password_hash="x"))
            s.commit()
        return real_hash(pw)

    monkeypatch.setattr(auth_api, "hash_password", racing_hash)
    r = client.post("/auth/register", json={"email": "corrida@teste.dev", "name": "Eu", "password": "senha-forte-123"})
    assert r.status_code == 409


def test_public_media_is_served_with_nosniff(client):
    from app.config import settings

    settings.media_dir.mkdir(parents=True, exist_ok=True)
    (settings.media_dir / "x.jpg").write_bytes(b"<html>")
    r = client.get("/media/x.jpg")
    assert r.headers.get("x-content-type-options") == "nosniff"


def test_production_refuses_wildcard_cors():
    cfg = Settings(env="production", secret_key="s" * 40, cors_origins=["*"], cron_secret="k" * 32)
    with pytest.raises(RuntimeError, match="IRONRENT_CORS"):
        validate_settings(cfg)
    validate_settings(Settings(env="production", secret_key="s" * 40, cors_origins=["https://ironrent.app"], cron_secret="k" * 32))


def test_16bit_grayscale_png_keeps_its_brightness():
    from app.services import photos

    buf = io.BytesIO()
    Image.new("I;16", (600, 480), 32768).save(buf, "PNG")  # cinza médio em 16 bits
    img = photos._open(buf.getvalue())
    assert img.mode == "RGB"
    assert 120 <= img.getpixel((10, 10))[0] <= 136


def test_unexpected_decoder_error_is_a_rejection_not_a_500(monkeypatch):
    from app.services import photos

    def boom(img):
        raise ValueError("arquivo malformado")

    monkeypatch.setattr(photos.ImageOps, "exif_transpose", boom)
    buf = io.BytesIO()
    Image.new("RGB", (600, 480), (100, 100, 100)).save(buf, "JPEG")
    with pytest.raises(photos.PhotoRejected):
        photos._open(buf.getvalue())


def test_one_day_no_show_records_no_zero_rows(client, db, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-10")
    clock.set("2027-03-11T12:00:00")
    assert client.post(f"/bookings/{b['id']}/no-show", headers=auth(owner)).status_code == 200
    rows = db.scalars(select(models.LedgerEntry).where(models.LedgerEntry.booking_id == b["id"])).all()
    assert rows and all(r.amount_cents != 0 for r in rows)


@pytest.mark.parametrize("quote", [engine.quote, engine_fallback.quote])
def test_fee_rounds_exact_half_cent_up(quote):
    # R$ 1,00 a 18,5% = 18,5 centavos → 19 (meio centavo arredonda para cima)
    assert tuple(quote(100, 1, 1, 1850)) == (100, 19, 81)
