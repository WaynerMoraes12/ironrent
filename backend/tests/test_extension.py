"""Prorrogação: a obra atrasou e o cliente precisa da máquina por mais dias. O sistema confere a vaga
com a mesma trava da reserva, cobra os dias novos na diária combinada e só muda o prazo depois do
pagamento; enquanto o pagamento não chega, os dias ficam guardados para ele por 30 minutos."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import engine, models

from .booking_helpers import balance, book, paid_booking
from .conftest import auth
from .helpers import approved_equipment
from .test_async_payments import FakeGateway, gateway, paid, webhook  # noqa: F401

RATE = 100_000  # diária R$ 1.000
FEE_BPS = 1850  # MEDIO


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=1, declared_value_cents=20_000_000, daily_rate_cents=RATE)


def post(client, user, url, **kw):
    return client.post(url, headers=auth(user), **kw)


def ledger_sum(db, booking_id):
    return db.scalar(select(func.coalesce(func.sum(models.LedgerEntry.amount_cents), 0)).where(
        models.LedgerEntry.booking_id == booking_id))


def running(client, clock, owner, customer, eq_id) -> dict:
    b = paid_booking(client, customer, eq_id, start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/start")
    assert r.status_code == 200, r.text
    return r.json()


def extend(client, customer, booking_id, end):
    return post(client, customer, f"/bookings/{booking_id}/extend", json={"end_date": end})


def test_customer_extends_a_running_rental(client, db, clock, owner, customer, eq):
    b = running(client, clock, owner, customer, eq["id"])
    r = extend(client, customer, b["id"], "2027-03-15")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["end_date"] == "2027-03-15" and out["days"] == 6 and out["extended_days"] == 3
    assert [(c["kind"], c["amount_cents"], c["status"]) for c in out["charge_requests"]] == [("PRORROGACAO", 300_000, "PAGA")]
    assert ledger_sum(db, b["id"]) == 0
    assert out["fee_total_cents"] == 2 * engine.quote(RATE, 3, 1, FEE_BPS)[1]  # taxa da reserva + da prorrogação
    expected = engine.quote(RATE, 3, 1, FEE_BPS)[2] + engine.quote(RATE, 3, 1, FEE_BPS)[2]
    assert balance(client, owner) == {"pending_cents": expected, "available_cents": 0}


def test_next_customer_blocks_the_extension_and_the_answer_says_until_when(client, clock, owner, customer, make_user, eq):
    b = running(client, clock, owner, customer, eq["id"])
    paid_booking(client, make_user("Próxima obra"), eq["id"], start="2027-03-14", end="2027-03-16")
    r = extend(client, customer, b["id"], "2027-03-16")
    assert r.status_code == 409
    assert "13/03/2027" in r.json()["detail"]
    assert extend(client, customer, b["id"], "2027-03-13").status_code == 200


def test_extension_must_stay_inside_the_owner_calendar(client, clock, owner, customer, eq):
    b = running(client, clock, owner, customer, eq["id"])
    r = extend(client, customer, b["id"], "2027-07-05")  # o locador liberou até 30/06
    assert r.status_code == 422


def test_new_date_must_be_after_the_current_one(client, clock, owner, customer, eq):
    b = running(client, clock, owner, customer, eq["id"])
    assert extend(client, customer, b["id"], "2027-03-12").status_code == 422


def test_only_the_customer_of_a_running_rental_extends(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    assert extend(client, customer, b["id"], "2027-03-14").status_code == 409  # ainda não retirou
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    assert extend(client, owner, b["id"], "2027-03-14").status_code == 403


def test_early_return_after_extending_refunds_from_the_extension(client, db, clock, owner, customer, eq):
    b = running(client, clock, owner, customer, eq["id"])
    extend(client, customer, b["id"], "2027-03-15")
    clock.set("2027-03-13T18:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-13"})
    assert r.status_code == 200, r.text
    assert r.json()["unused_days"] == 2 and r.json()["unused_refund_cents"] == 200_000
    ext = db.scalar(select(models.ChargeRequest).where(models.ChargeRequest.kind == "PRORROGACAO"))
    assert ext.refunded_cents == 200_000  # sai do pagamento da prorrogação, não do pagamento original
    assert ledger_sum(db, b["id"]) == 0


def test_pending_extension_holds_the_days_until_it_expires(client, db, clock, gateway, owner, customer, make_user, eq):  # noqa: F811
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    r = extend(client, customer, b["id"], "2027-03-14")
    assert r.status_code == 200, r.text
    ext = r.json()["charge_requests"][0]
    assert ext["status"] == "PENDENTE" and ext["payment_url"] and ext["extend_to"] == "2027-03-14"
    assert r.json()["end_date"] == "2027-03-12"  # o prazo só muda com o pagamento
    other = make_user("Outra obra")
    assert book(client, other, eq["id"], start="2027-03-13", end="2027-03-13").status_code == 409
    assert extend(client, customer, b["id"], "2027-03-15").status_code == 409  # já há uma aguardando pagamento
    clock.now += timedelta(minutes=31)
    assert book(client, other, eq["id"], start="2027-03-13", end="2027-03-13").status_code == 201


def test_extension_paid_by_webhook_moves_the_end_date(client, db, clock, gateway, owner, customer, eq):  # noqa: F811
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    ext = extend(client, customer, b["id"], "2027-03-14").json()["charge_requests"][0]
    ref = f"charge:{ext['id']}"
    assert webhook(client, "PAYMENT_RECEIVED", gateway.charge_for(ref), ref).status_code == 200
    assert webhook(client, "PAYMENT_CONFIRMED", gateway.charge_for(ref), ref).status_code == 200  # repetido
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["end_date"] == "2027-03-14" and got["extended_days"] == 2
    assert ledger_sum(db, b["id"]) == 0


def test_late_extension_payment_without_room_is_refunded(client, db, clock, gateway, owner, customer, make_user, eq):  # noqa: F811
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    ext = extend(client, customer, b["id"], "2027-03-14").json()["charge_requests"][0]
    clock.now += timedelta(minutes=31)
    paid(client, gateway, make_user("Outra obra"), eq["id"], start="2027-03-13", end="2027-03-13")
    ref = f"charge:{ext['id']}"
    cid = gateway.charge_for(ref)
    assert webhook(client, "PAYMENT_RECEIVED", cid, ref).status_code == 200
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["end_date"] == "2027-03-12"
    assert got["charge_requests"][0]["status"] == "ESTORNADA"
    assert (cid, 200_000) in gateway.refunds
    assert ledger_sum(db, b["id"]) == 0


def test_return_drops_an_unpaid_extension(client, db, clock, gateway, owner, customer, eq):  # noqa: F811
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    ext = extend(client, customer, b["id"], "2027-03-14").json()["charge_requests"][0]
    clock.set("2027-03-12T18:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-12"})
    assert r.status_code == 200, r.text
    assert r.json()["charge_requests"][0]["status"] == "CANCELADA"
    assert gateway.charge_for(f"charge:{ext['id']}") in gateway.cancelled


def test_unpaid_extension_is_not_an_admin_charge_to_waive(client, db, clock, gateway, owner, customer, admin, eq):  # noqa: F811
    """Achado da revisão: perdoar uma prorrogação pendente lançava um "dano perdoado" no extrato."""
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    ext = extend(client, customer, b["id"], "2027-03-14").json()["charge_requests"][0]
    assert ext["id"] not in [c["id"] for c in client.get("/admin/charges", headers=auth(admin)).json()]
    assert post(client, admin, f"/admin/charges/{ext['id']}/waive").status_code == 409
    assert ledger_sum(db, b["id"]) == 0
