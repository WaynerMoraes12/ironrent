"""Horímetro: na locação de máquina pesada, a diária inclui um número de horas de uso (8 h é o comum).
O locador anota o horímetro na retirada e na devolução; o que passar da franquia é cobrado por hora,
e o cliente pode contestar a leitura."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app import engine, models

from .booking_helpers import balance, paid_booking
from .conftest import auth
from .helpers import approved_equipment

RATE = 100_000  # diária R$ 1.000
HOUR = 20_000  # hora extra R$ 200
FEE_BPS = 1850  # MEDIO


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=1, declared_value_cents=20_000_000, daily_rate_cents=RATE,
                              hours_per_day=8, extra_hour_cents=HOUR)


def post(client, user, url, **kw):
    return client.post(url, headers=auth(user), **kw)


def ledger_sum(db, booking_id):
    return db.scalar(select(func.coalesce(func.sum(models.LedgerEntry.amount_cents), 0)).where(
        models.LedgerEntry.booking_id == booking_id))


def picked_up(client, clock, owner, customer, eq_id, meter=1000.0, **kw):
    b = paid_booking(client, customer, eq_id, start="2027-03-10", end="2027-03-12", **kw)
    clock.set("2027-03-10T12:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/start", json={"meter_start": meter})
    assert r.status_code == 200, r.text
    return r.json()


def give_back(client, clock, owner, b, meter_end, day="2027-03-12"):
    clock.set(f"{day}T18:00:00")
    return post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": day, "meter_end": meter_end})


def test_equipment_states_the_hours_included_per_day(client, eq):
    got = client.get(f"/equipments/{eq['id']}").json()
    assert got["hours_per_day"] == 8 and got["extra_hour_cents"] == HOUR


def test_pickup_reading_is_on_the_booking(client, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"], meter=1234.5)
    assert b["meter_start"] == 1234.5
    assert b["hours_per_day"] == 8 and b["extra_hour_cents"] == HOUR


def test_hours_within_the_allowance_cost_nothing(client, db, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    r = give_back(client, clock, owner, b, 1020.0)  # 20 h de 24 h
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CONCLUIDA"
    assert r.json()["extra_hours"] == 0 and r.json()["extra_hours_cents"] == 0


def test_hours_over_the_allowance_are_charged(client, db, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    r = give_back(client, clock, owner, b, 1030.5)  # 30,5 h; franquia de 3 diárias × 8 h = 24 h
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["meter_end"] == 1030.5
    assert out["extra_hours"] == 6.5
    assert out["extra_hours_cents"] == 130_000
    assert [(c["kind"], c["amount_cents"]) for c in out["charge_requests"]] == [("HORAS_EXTRAS", 130_000)]
    assert out["charge_contest_until"] is not None  # o cliente pode contestar a leitura
    assert ledger_sum(db, b["id"]) == 0
    clock.set("2027-03-16T12:00:00")  # prazo de contestação vencido
    expected = engine.quote(RATE, 3, 1, FEE_BPS)[2] + engine.quote(130_000, 1, 1, FEE_BPS)[2]
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": expected}


def test_extra_hour_defaults_to_the_daily_rate_over_the_included_hours(client, clock, owner, admin, customer):
    plain = approved_equipment(client, owner, admin, units=1, declared_value_cents=20_000_000, daily_rate_cents=RATE)
    b = picked_up(client, clock, owner, customer, plain["id"])
    out = give_back(client, clock, owner, b, 1025.0).json()  # 1 h além das 24
    assert out["extra_hour_cents"] == 12_500 and out["extra_hours_cents"] == 12_500


def test_late_return_also_extends_the_allowance(client, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    out = give_back(client, clock, owner, b, 1030.0, day="2027-03-13").json()  # 4 dias × 8 h = 32 h
    assert out["extra_days"] == 1 and out["extra_hours"] == 0


def test_meter_cannot_go_backwards(client, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    r = give_back(client, clock, owner, b, 999.0)
    assert r.status_code == 422 and "menor" in r.json()["detail"]


def test_more_hours_than_the_period_has_is_refused(client, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    r = give_back(client, clock, owner, b, 1080.0)  # 80 h em 3 dias: confira a leitura
    assert r.status_code == 422 and "leitura" in r.json()["detail"]


def test_return_needs_the_meter_when_pickup_had_it(client, clock, owner, customer, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    clock.set("2027-03-12T18:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-12"})
    assert r.status_code == 422 and "horímetro" in r.json()["detail"]


def test_pickup_without_meter_keeps_working(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    assert post(client, owner, f"/bookings/{b['id']}/start").status_code == 200
    out = give_back(client, clock, owner, b, None).json()
    assert out["status"] == "CONCLUIDA" and out["meter_start"] is None


def test_meter_is_per_machine(client, clock, owner, admin, customer):
    two = approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=RATE)
    b = paid_booking(client, customer, two["id"], start="2027-03-10", end="2027-03-12", units=2)
    clock.set("2027-03-10T12:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/start", json={"meter_start": 10.0})
    assert r.status_code == 422


def test_customer_contests_the_reading_and_admin_corrects_it(client, db, clock, owner, customer, admin, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    give_back(client, clock, owner, b, 1030.5)
    r = post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Devolvi com 1026 h, tenho foto"})
    assert r.status_code == 200, r.text
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False, "meter_end": 1026.0})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["charge_contest"] == "REVERTIDA"
    assert out["extra_hours"] == 2 and out["extra_hours_cents"] == 40_000
    refunds = db.scalar(select(func.coalesce(func.sum(models.LedgerEntry.amount_cents), 0)).where(
        models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.kind == "REFUND"))
    assert refunds == 90_000
    assert ledger_sum(db, b["id"]) == 0


def test_admin_correction_must_lower_the_reading(client, clock, owner, customer, admin, eq):
    b = picked_up(client, clock, owner, customer, eq["id"])
    give_back(client, clock, owner, b, 1030.5)
    post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Leitura errada"})
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False, "meter_end": 1031.0})
    assert r.status_code == 422



def test_dispute_without_registered_return_still_charges_the_hours(client, db, clock, owner, customer, admin, eq):
    """Achado da revisão: o cliente informava a devolução, a administração decidia, e as horas além da
    franquia nunca eram cobradas."""
    b = picked_up(client, clock, owner, customer, eq["id"])
    clock.set("2027-03-13T12:00:00")
    assert post(client, customer, f"/bookings/{b['id']}/report-return", json={"reason": "Devolvi dia 12"}).status_code == 200
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve", json={"items": [], "returned_date": "2027-03-12"})
    assert r.status_code == 422 and "horímetro" in r.json()["detail"]
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve",
             json={"items": [], "returned_date": "2027-03-12", "meter_end": 1030.5})
    assert r.status_code == 200, r.text
    assert r.json()["extra_hours_cents"] == 130_000
    assert ledger_sum(db, b["id"]) == 0
