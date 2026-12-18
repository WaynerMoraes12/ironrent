from datetime import date, datetime, timedelta, timezone

from app import models

from .conftest import auth
from .helpers import approved_equipment, create_equipment


def add_booking(db, eq_id, customer_id, start, end, units=1, status="PAGA", expires_at=None):
    b = models.Booking(
        equipment_id=eq_id, customer_id=customer_id, start_date=date.fromisoformat(start), end_date=date.fromisoformat(end),
        units=units, status=status, daily_rate_cents=100_000, declared_value_cents=35_000_000, size_class="MEDIO",
        fee_bps=1850, subtotal_cents=0, fee_cents=0, payout_cents=0, term_version="t",
        term_accepted_at=datetime(2027, 3, 1, tzinfo=timezone.utc), expires_at=expires_at,
    )
    db.add(b)
    db.commit()
    return b


def calendar(client, eq_id, start, end, headers=None):
    r = client.get(f"/equipments/{eq_id}/calendar", params={"from": start, "to": end}, headers=headers or {})
    assert r.status_code == 200, r.text
    return [d["free_units"] for d in r.json()]


def test_window_create_and_validate(client, owner):
    eq = create_equipment(client, owner)
    ok = client.post(f"/equipments/{eq['id']}/windows", json={"start_date": "2027-03-10", "end_date": "2027-03-20"}, headers=auth(owner))
    assert ok.status_code == 201
    bad = client.post(f"/equipments/{eq['id']}/windows", json={"start_date": "2027-03-20", "end_date": "2027-03-10"}, headers=auth(owner))
    assert bad.status_code == 422
    past = client.post(f"/equipments/{eq['id']}/windows", json={"start_date": "2027-01-01", "end_date": "2027-02-01"}, headers=auth(owner))
    assert past.status_code == 422


def test_window_by_non_owner_forbidden(client, owner, customer):
    eq = create_equipment(client, owner)
    r = client.post(f"/equipments/{eq['id']}/windows", json={"start_date": "2027-03-10", "end_date": "2027-03-20"}, headers=auth(customer))
    assert r.status_code == 403


def test_calendar_decreases_with_bookings(client, db, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, windows=[("2027-03-10", "2027-03-20")], units=2)
    assert calendar(client, eq["id"], "2027-03-09", "2027-03-12") == [0, 2, 2, 2]
    add_booking(db, eq["id"], customer["_id"], "2027-03-11", "2027-03-12", units=1)
    assert calendar(client, eq["id"], "2027-03-09", "2027-03-12") == [0, 2, 1, 1]
    add_booking(db, eq["id"], customer["_id"], "2027-03-12", "2027-03-12", units=1)
    assert calendar(client, eq["id"], "2027-03-09", "2027-03-12") == [0, 2, 1, 0]
    # canceladas e concluídas não ocupam
    add_booking(db, eq["id"], customer["_id"], "2027-03-10", "2027-03-10", units=2, status="CANCELADA")
    assert calendar(client, eq["id"], "2027-03-10", "2027-03-10") == [2]


def test_expired_prereservation_frees_units(client, db, clock, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, windows=[("2027-03-10", "2027-03-20")])
    b = add_booking(db, eq["id"], customer["_id"], "2027-03-10", "2027-03-11", status="PRE_RESERVADA",
                    expires_at=clock.now + timedelta(minutes=30))
    assert calendar(client, eq["id"], "2027-03-10", "2027-03-11") == [0, 0]
    clock.now += timedelta(minutes=31)
    assert calendar(client, eq["id"], "2027-03-10", "2027-03-11") == [1, 1]
    db.expire_all()
    assert db.get(models.Booking, b.id).status == "EXPIRADA"


def test_running_late_booking_keeps_occupying(client, db, clock, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, windows=[("2027-03-01", "2027-03-31")])
    add_booking(db, eq["id"], customer["_id"], "2027-03-02", "2027-03-04", status="EM_ANDAMENTO")
    clock.set("2027-03-07T15:00:00")  # devolução atrasada: hoje é 07/03
    assert calendar(client, eq["id"], "2027-03-05", "2027-03-08") == [0, 0, 0, 1]


def test_calendar_range_limit(client, owner, admin):
    eq = approved_equipment(client, owner, admin)
    r = client.get(f"/equipments/{eq['id']}/calendar", params={"from": "2027-03-01", "to": "2028-03-01"})
    assert r.status_code == 422


def test_delete_window_blocked_by_active_booking(client, db, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, windows=[("2027-03-10", "2027-03-20")])
    wid = eq["windows"][0]["id"]
    add_booking(db, eq["id"], customer["_id"], "2027-03-12", "2027-03-13")
    assert client.delete(f"/equipments/{eq['id']}/windows/{wid}", headers=auth(owner)).status_code == 409


def test_delete_window(client, owner, admin):
    eq = approved_equipment(client, owner, admin, windows=[("2027-03-10", "2027-03-20")])
    wid = eq["windows"][0]["id"]
    assert client.delete(f"/equipments/{eq['id']}/windows/{wid}", headers=auth(owner)).status_code == 204
    assert calendar(client, eq["id"], "2027-03-10", "2027-03-10") == [0]
