from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import models

from .booking_helpers import balance, book, paid_booking, pay
from .conftest import auth
from .helpers import approved_equipment


@pytest.fixture
def eq(client, owner, admin):
    # R$ 350 mil → MEDIO, 18,5%; diária R$ 1.200; 2 unidades
    return approved_equipment(client, owner, admin, units=2)


def test_terms_endpoint(client):
    body = client.get("/terms").json()
    assert body["version"] and "dano" in body["text"].lower()


def test_prereservation_snapshot_and_quote(client, customer, eq):
    r = book(client, customer, eq["id"], start="2027-03-10", end="2027-03-12", units=2)
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["status"] == "PRE_RESERVADA"
    assert b["days"] == 3
    assert b["subtotal_cents"] == 120_000 * 3 * 2
    assert b["fee_bps"] == 1850
    assert b["fee_cents"] == 133_200
    assert b["payout_cents"] == 720_000 - 133_200
    assert b["size_class"] == "MEDIO"
    assert b["expires_at"].startswith("2027-03-01T12:30")


def test_requires_terms(client, customer, eq):
    assert book(client, customer, eq["id"], accept_terms=False).status_code == 422
    assert book(client, customer, eq["id"], term_version="2020-01-v0").status_code == 422


@pytest.mark.parametrize(
    "start, end, units",
    [
        ("2027-03-12", "2027-03-10", 1),  # fim < início
        ("2027-02-20", "2027-02-22", 1),  # passado
        ("2027-07-01", "2027-07-03", 1),  # fora da janela
        ("2027-03-10", "2027-03-12", 3),  # mais unidades que o total
        ("2027-03-10", "2027-03-12", 0),
    ],
)
def test_invalid_dates_rejected(client, customer, eq, start, end, units):
    r = book(client, customer, eq["id"], start=start, end=end, units=units)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]


def test_last_unit_race_second_gets_409(client, owner, admin, customer, make_user):
    one = approved_equipment(client, owner, admin, units=1)
    other = make_user("Outra construtora")
    assert book(client, customer, one["id"], start="2027-03-10", end="2027-03-12").status_code == 201
    r = book(client, other, one["id"], start="2027-03-12", end="2027-03-14")
    assert r.status_code == 409
    assert book(client, other, one["id"], start="2027-03-13", end="2027-03-14").status_code == 201


def test_cannot_book_own_equipment(client, owner, eq):
    assert book(client, owner, eq["id"]).status_code == 422


def test_cannot_book_unapproved(client, owner, customer):
    from .helpers import create_equipment

    pending = create_equipment(client, owner)
    assert book(client, customer, pending["id"]).status_code == 404


def test_snapshot_survives_owner_price_change(client, owner, customer, eq):
    b = book(client, customer, eq["id"]).json()
    client.patch(f"/equipments/{eq['id']}", json={"daily_rate_cents": 999_999}, headers=auth(owner))
    again = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert again["daily_rate_cents"] == 120_000
    assert again["subtotal_cents"] == b["subtotal_cents"]


def test_pix_payment_marks_paid_and_ledger_balances(client, db, owner, customer, eq):
    b = book(client, customer, eq["id"]).json()
    r = pay(client, customer, b["id"])
    assert r.status_code == 200
    assert r.json()["status"] == "PAGA"
    total = db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(models.LedgerEntry.booking_id == b["id"]))
    assert total == 0
    assert balance(client, owner) == {"pending_cents": b["payout_cents"], "available_cents": 0}


def test_declined_card_keeps_prereservation(client, customer, eq):
    b = book(client, customer, eq["id"]).json()
    r = pay(client, customer, b["id"], method="CARTAO", card_number="4000 0000 0000 0002")
    assert r.status_code == 402
    assert "recusad" in r.json()["detail"].lower()
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "PRE_RESERVADA"
    assert pay(client, customer, b["id"], method="CARTAO", card_number="4242424242424242").status_code == 200


def test_card_requires_number(client, customer, eq):
    b = book(client, customer, eq["id"]).json()
    assert pay(client, customer, b["id"], method="CARTAO").status_code == 422


def test_pay_after_expiry_gone(client, clock, customer, eq):
    b = book(client, customer, eq["id"]).json()
    clock.now += timedelta(minutes=31)
    assert pay(client, customer, b["id"]).status_code == 410
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "EXPIRADA"


def test_only_customer_pays(client, owner, customer, eq):
    b = book(client, customer, eq["id"]).json()
    assert pay(client, owner, b["id"]).status_code == 403


def test_pay_twice_conflict(client, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    assert pay(client, customer, b["id"]).status_code == 409


def test_customer_cancel_refunds(client, db, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    r = client.post(f"/bookings/{b['id']}/cancel", headers=auth(customer))
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELADA"
    assert r.json()["cancelled_by"] == "CLIENTE"
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": 0}
    refund = db.scalar(select(models.LedgerEntry).where(models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.kind == "REFUND"))
    assert refund.amount_cents == b["subtotal_cents"]
    # unidades liberadas
    assert book(client, customer, eq["id"], units=2).status_code == 201


def test_customer_cannot_cancel_on_start_day(client, clock, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    assert client.post(f"/bookings/{b['id']}/cancel", headers=auth(customer)).status_code == 409


def test_owner_can_cancel_before_pickup(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    r = client.post(f"/bookings/{b['id']}/cancel", headers=auth(owner))
    assert r.status_code == 200
    assert r.json()["cancelled_by"] == "LOCADOR"


def test_stranger_cannot_see_or_cancel(client, customer, make_user, eq):
    b = book(client, customer, eq["id"]).json()
    stranger = make_user("Curioso")
    assert client.get(f"/bookings/{b['id']}", headers=auth(stranger)).status_code == 403
    assert client.post(f"/bookings/{b['id']}/cancel", headers=auth(stranger)).status_code == 403


def test_lists_mine_and_received(client, owner, customer, eq):
    b = book(client, customer, eq["id"]).json()
    mine = client.get("/bookings/mine", headers=auth(customer)).json()
    received = client.get("/bookings/received", headers=auth(owner)).json()
    assert [x["id"] for x in mine] == [b["id"]]
    assert [x["id"] for x in received] == [b["id"]]
    assert mine[0]["equipment_name"] == eq["name"]
    assert client.get("/bookings/mine", headers=auth(owner)).json() == []
