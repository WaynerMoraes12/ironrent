"""Proteções contra corrida e abuso nas reservas."""

from datetime import datetime, timezone

from fastapi import HTTPException
import pytest
from sqlalchemy import func, select

from app import models
from app.services import booking as svc

from .booking_helpers import book
from .helpers import approved_equipment


def test_max_active_prereservations_per_customer(client, owner, admin, customer):
    eqs = [approved_equipment(client, owner, admin, name=f"Compactador {i}") for i in range(4)]
    for e in eqs[:3]:
        assert book(client, customer, e["id"]).status_code == 201
    r = book(client, customer, eqs[3]["id"])
    assert r.status_code == 429
    assert "pré-reservas" in r.json()["detail"]


def test_pay_with_stale_status_does_not_charge(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin)
    b = book(client, customer, eq["id"]).json()
    now = datetime(2027, 3, 1, 12, 5, tzinfo=timezone.utc)
    with db_sessionmaker() as s1, db_sessionmaker() as s2:
        stale = s1.get(models.Booking, b["id"])
        user = s1.get(models.User, customer["_id"])
        s2.get(models.Booking, b["id"]).status = "CANCELADA"  # outra requisição cancelou antes
        s2.commit()
        with pytest.raises(HTTPException) as exc:
            svc.pay(s1, stale, user, "PIX", None, now)
        assert exc.value.status_code == 409
        count = s1.scalar(select(func.count()).select_from(models.LedgerEntry).where(models.LedgerEntry.booking_id == b["id"]))
        assert count == 0


def test_cancel_with_stale_status_does_not_refund_twice(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin)
    b = book(client, customer, eq["id"]).json()
    from .booking_helpers import pay

    pay(client, customer, b["id"])
    now = datetime(2027, 3, 1, 12, 5, tzinfo=timezone.utc)
    with db_sessionmaker() as s1, db_sessionmaker() as s2:
        stale = s1.get(models.Booking, b["id"])
        user = s1.get(models.User, customer["_id"])
        assert stale.status == "PAGA"
        svc.cancel(s2, s2.get(models.Booking, b["id"]), s2.get(models.User, customer["_id"]), now)
        with pytest.raises(HTTPException) as exc:
            svc.cancel(s1, stale, user, now)
        assert exc.value.status_code == 409
        refunds = s1.scalar(select(func.count()).select_from(models.LedgerEntry).where(
            models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.kind == "REFUND"))
        assert refunds == 1
