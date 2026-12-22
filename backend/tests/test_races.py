"""Corridas de verdade: pedidos simultâneos contra Postgres.

Rodam no job "API contra Postgres" do CI (e localmente com IRONRENT_TEST_DATABASE_URL). No SQLite
em memória os testes compartilham uma conexão só, então não há paralelismo real para provar.
"""

from __future__ import annotations

import threading
from collections import Counter
from contextlib import nullcontext

import pytest
from sqlalchemy import func, select

from app import models
from app.config import settings

from .booking_helpers import book, pay
from .conftest import PG_URL, auth
from .helpers import approved_equipment

pytestmark = pytest.mark.skipif(not PG_URL, reason="corrida real só contra Postgres (IRONRENT_TEST_DATABASE_URL)")


def together(n: int, fn) -> list:
    """Dispara ``fn(i)`` em ``n`` threads que largam juntas; devolve os resultados na ordem."""
    gate = threading.Barrier(n)
    out: list = [None] * n

    def worker(i: int) -> None:
        gate.wait()
        try:
            out[i] = fn(i)
        except Exception as exc:  # noqa: BLE001 - o teste examina o que deu errado
            out[i] = exc

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    return out


def _codes(responses) -> Counter:
    return Counter(r.status_code if hasattr(r, "status_code") else repr(r) for r in responses)


def _active(db_sessionmaker, eq_id) -> int:
    with db_sessionmaker() as s:
        return s.scalar(select(func.count()).select_from(models.Booking).where(
            models.Booking.equipment_id == eq_id, models.Booking.status.in_(("PRE_RESERVADA", "PAGA"))))


def slow_window(monkeypatch):
    """Alarga a janela entre "conferir a vaga" e "gravar a reserva", onde mora a corrida."""
    import time

    from app.services import availability

    original = availability.check

    def check(*a, **kw):
        ok = original(*a, **kw)
        time.sleep(0.2)
        return ok

    monkeypatch.setattr(availability, "check", check)


@pytest.fixture(autouse=True)
def many_signups(monkeypatch):
    monkeypatch.setitem(settings.rate_limits, "register", (100, 60))
    monkeypatch.setitem(settings.rate_limits, "login", (100, 60))


def test_ten_customers_racing_for_the_last_unit(client, db_sessionmaker, make_user, owner, admin, monkeypatch):
    eq = approved_equipment(client, owner, admin, units=1)
    customers = [make_user(f"Construtora {i}") for i in range(10)]
    slow_window(monkeypatch)
    res = together(10, lambda i: book(client, customers[i], eq["id"]))
    assert _codes(res) == Counter({201: 1, 409: 9})
    assert _active(db_sessionmaker, eq["id"]) == 1


def test_last_unit_holds_across_api_instances(client, db_sessionmaker, make_user, owner, admin, monkeypatch):
    """Sem a trava de processo (como em várias instâncias na Vercel), só o banco segura a vaga."""
    from app.services import booking as svc

    monkeypatch.setattr(svc, "_booking_lock", nullcontext())
    slow_window(monkeypatch)
    eq = approved_equipment(client, owner, admin, units=2)
    customers = [make_user(f"Obra {i}") for i in range(8)]
    res = together(8, lambda i: book(client, customers[i], eq["id"]))
    assert _codes(res) == Counter({201: 2, 409: 6})
    assert _active(db_sessionmaker, eq["id"]) == 2


def test_double_tap_with_the_same_idempotency_key_books_once(client, db_sessionmaker, owner, admin, customer):
    from app.terms import TERM_VERSION

    eq = approved_equipment(client, owner, admin, units=5)
    body = {"equipment_id": eq["id"], "start_date": "2027-03-10", "end_date": "2027-03-12", "units": 1,
            "accept_terms": True, "term_version": TERM_VERSION}
    headers = {**auth(customer), "Idempotency-Key": "toque-duplo"}
    res = together(6, lambda i: client.post("/bookings", json=body, headers=headers))
    codes = _codes(res)
    assert set(codes) <= {201, 409}, codes
    assert _active(db_sessionmaker, eq["id"]) == 1
    ids = {r.json()["id"] for r in res if r.status_code == 201}
    assert len(ids) == 1  # quem recebeu 201 recebeu a mesma reserva


def test_parallel_withdrawals_never_overdraw(client, clock, db_sessionmaker, owner, admin, customer):
    from .booking_helpers import balance
    from .test_withdrawals import concluded, set_pix

    eq = approved_equipment(client, owner, admin, units=1)
    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    available = balance(client, owner)["available_cents"]
    res = together(5, lambda i: client.post("/me/withdrawals", json={"amount_cents": available}, headers=auth(owner)))
    assert _codes(res) == Counter({201: 1, 409: 4})
    assert balance(client, owner)["available_cents"] == 0


def test_confirmed_and_received_webhooks_together_charge_once(client, db_sessionmaker, owner, admin, customer, monkeypatch):
    """O Asaas manda PAYMENT_CONFIRMED e PAYMENT_RECEIVED quase juntos, cada um com seu id."""
    from .test_async_payments import TOKEN, FakeGateway

    from app.services import booking as svc

    fake = FakeGateway()
    monkeypatch.setattr(svc, "get_provider", lambda: fake)
    monkeypatch.setattr(settings, "asaas_webhook_token", TOKEN)
    eq = approved_equipment(client, owner, admin, units=1)
    client.patch("/me", headers=auth(customer), json={"cpf_cnpj": "529.982.247-25"})
    b = book(client, customer, eq["id"]).json()
    assert pay(client, customer, b["id"]).status_code == 200
    charge = fake.charge_for(f"booking:{b['id']}")

    def deliver(i: int):
        event = ("PAYMENT_CONFIRMED", "PAYMENT_RECEIVED")[i % 2]
        body = {"id": f"evt_{i}", "event": event, "payment": {"id": charge, "externalReference": f"booking:{b['id']}"}}
        return client.post("/webhooks/asaas", json=body, headers={"asaas-access-token": TOKEN})

    res = together(4, deliver)
    assert all(getattr(r, "status_code", 500) < 500 for r in res), _codes(res)
    with db_sessionmaker() as s:
        charges = s.scalar(select(func.count()).select_from(models.LedgerEntry).where(
            models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.kind == "CHARGE"))
        status = s.get(models.Booking, b["id"]).status
    assert status == "PAGA"
    assert charges == 1


def test_extension_and_new_booking_racing_for_the_same_day(client, clock, db_sessionmaker, make_user, owner, admin, customer, monkeypatch):
    """A obra atrasou e o cliente prorroga no mesmo instante em que outras obras reservam o dia seguinte.
    Sem a trava de processo, o FOR UPDATE na máquina decide: o dia fica com um só."""
    import time

    from app.services import availability
    from app.services import booking as svc

    from .booking_helpers import paid_booking

    eq = approved_equipment(client, owner, admin, units=1)
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    assert client.post(f"/bookings/{b['id']}/start", headers=auth(owner)).status_code == 200
    others = [make_user(f"Obra vizinha {i}") for i in range(5)]

    monkeypatch.setattr(svc, "_booking_lock", nullcontext())
    original = availability.occupying

    def slow(*a, **kw):
        spans = original(*a, **kw)
        time.sleep(0.2)
        return spans

    monkeypatch.setattr(availability, "occupying", slow)

    def go(i):
        if i == 0:
            return client.post(f"/bookings/{b['id']}/extend", json={"end_date": "2027-03-13"}, headers=auth(customer))
        return book(client, others[i - 1], eq["id"], start="2027-03-13", end="2027-03-13")

    res = together(6, go)
    winners = [r for r in res if getattr(r, "status_code", None) in (200, 201)]
    assert len(winners) == 1, _codes(res)
    assert all(getattr(r, "status_code", None) in (200, 201, 409) for r in res), _codes(res)
