"""Conciliação: o dinheiro de cada locação fecha, e ninguém sacou mais do que recebeu.

Cada operação lança partidas que somam zero (cobrança do cliente = taxa + repasse). A conciliação
confere isso no banco inteiro e aponta a locação que quebrou a regra.
"""

from __future__ import annotations

import logging

from app import models

from .booking_helpers import book, paid_booking
from .conftest import auth
from .helpers import approved_equipment
from .test_withdrawals import concluded, set_pix


def report(client, admin) -> dict:
    r = client.get("/admin/reconciliation", headers=auth(admin))
    assert r.status_code == 200, r.text
    return r.json()


def rules(rep: dict) -> set[tuple[str, int | None]]:
    return {(i["rule"], i.get("booking_id")) for i in rep["issues"]}


def test_real_money_flows_reconcile(client, clock, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=2)
    done = concluded(client, clock, owner, customer, eq["id"], start="2027-03-02", end="2027-03-03")
    clock.set("2027-03-04T12:00:00")
    cancelled = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-22")
    client.post(f"/bookings/{cancelled['id']}/cancel", headers=auth(customer))
    book(client, customer, eq["id"], start="2027-04-01", end="2027-04-02")  # só pré-reservada
    set_pix(client, owner)
    assert client.post("/me/withdrawals", json={"amount_cents": 5_000}, headers=auth(owner)).status_code == 201

    rep = report(client, admin)
    assert rep["ok"] is True, rep["issues"]
    assert rep["issues"] == []
    assert rep["bookings_checked"] == 3
    t = rep["totals"]
    assert t["fees_cents"] == done["fee_cents"]  # a cancelada devolveu a taxa
    assert t["withdrawn_cents"] == 5_000


def _entry(db_sessionmaker, booking_id, kind, amount, user_id=None):
    with db_sessionmaker() as s:
        s.add(models.LedgerEntry(booking_id=booking_id, user_id=user_id, kind=kind, amount_cents=amount))
        s.commit()


def test_entry_without_counterpart_is_flagged(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=1)
    b = paid_booking(client, customer, eq["id"])
    _entry(db_sessionmaker, b["id"], "FEE", 100)  # alguém "criou" R$ 1 de taxa
    rep = report(client, admin)
    assert rep["ok"] is False
    assert ("soma_diferente_de_zero", b["id"]) in rules(rep)
    issue = next(i for i in rep["issues"] if i["rule"] == "soma_diferente_de_zero")
    assert issue["detail"]["sum_cents"] == 100


def test_money_on_an_unpaid_booking_is_flagged(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=1)
    b = book(client, customer, eq["id"]).json()
    _entry(db_sessionmaker, b["id"], "CHARGE", -500, customer["_id"])
    _entry(db_sessionmaker, b["id"], "FEE", 500)
    assert ("lancamento_sem_pagamento", b["id"]) in rules(report(client, admin))


def test_paid_booking_without_charge_is_flagged(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=1)
    b = paid_booking(client, customer, eq["id"])
    with db_sessionmaker() as s:
        s.query(models.LedgerEntry).filter_by(booking_id=b["id"]).delete()
        s.commit()
    assert ("pago_sem_cobranca", b["id"]) in rules(report(client, admin))


def test_booking_amounts_that_do_not_add_up_are_flagged(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=1)
    b = book(client, customer, eq["id"]).json()
    with db_sessionmaker() as s:
        s.get(models.Booking, b["id"]).fee_cents += 1
        s.commit()
    assert ("taxa_mais_repasse_diferente_do_total", b["id"]) in rules(report(client, admin))


def test_withdrawal_above_credits_is_flagged(client, db_sessionmaker, owner, admin):
    with db_sessionmaker() as s:
        s.add(models.Payout(user_id=owner["_id"], kind="SAQUE", amount_cents=999_00, status="CONCLUIDO"))
        s.commit()
    rep = report(client, admin)
    issue = next(i for i in rep["issues"] if i["rule"] == "saque_acima_do_credito")
    assert issue["user_id"] == owner["_id"]
    assert issue["detail"] == {"withdrawn_cents": 999_00, "credited_cents": 0}


def test_only_admins_see_it(client, owner):
    assert client.get("/admin/reconciliation", headers=auth(owner)).status_code == 403


def test_tick_raises_the_alarm(client, db_sessionmaker, owner, admin, customer, monkeypatch, caplog):
    from app.config import settings

    eq = approved_equipment(client, owner, admin, units=1)
    b = paid_booking(client, customer, eq["id"])
    monkeypatch.setattr(settings, "cron_secret", "s" * 20)
    ok = client.post("/tasks/tick", headers={"Authorization": "Bearer " + "s" * 20}).json()
    assert ok["reconciliation_issues"] == 0
    _entry(db_sessionmaker, b["id"], "PAYOUT", 7, owner["_id"])
    caplog.set_level(logging.ERROR, logger="ironrent.reconciliation")
    bad = client.post("/tasks/tick", headers={"Authorization": "Bearer " + "s" * 20}).json()
    assert bad["reconciliation_issues"] == 1
    assert any("conciliação" in r.getMessage() for r in caplog.records if r.name == "ironrent.reconciliation")


def test_the_whole_demo_database_reconciles(db):
    """A carga de demonstração passa por pagamento, devolução, avaliação e repasse liberado."""
    from seed import seed

    from app.services import reconciliation

    seed(db)
    rep = reconciliation.run(db)
    assert rep["bookings_checked"] >= 10
    assert rep["issues"] == []
