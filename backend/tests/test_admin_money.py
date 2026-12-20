"""Ferramentas do admin para o dinheiro que travou: cobrança que o cliente não paga segura o repasse do locador,
e transferência sem resposta do meio de pagamento fica em andamento."""

from __future__ import annotations

from sqlalchemy import func, select

from app import engine, models

from .booking_helpers import balance
from .conftest import auth
from .test_async_payments import FEE_BPS, RATE, _late_return, eq, gateway, paid  # noqa: F401 (fixtures)
from .test_withdrawals import concluded, gateway_fixture, set_pix, withdraw


def get(client, user, url):
    return client.get(url, headers=auth(user))


def post(client, user, url, **kw):
    return client.post(url, headers=auth(user), **kw)


def test_admin_waives_unpaid_extra_days_and_frees_the_rental_payout(client, db, gateway, clock, owner, customer, admin, eq, outbox):
    b = _late_return(client, clock, gateway, owner, customer, eq)
    req = b["charge_requests"][0]
    clock.set("2027-03-25T12:00:00")
    assert balance(client, owner)["available_cents"] == 0  # cliente não pagou as extras: tudo preso

    listed = get(client, admin, "/admin/charges").json()
    assert [(c["id"], c["booking_id"], c["status"]) for c in listed] == [(req["id"], b["id"], "PENDENTE")]
    assert get(client, owner, "/admin/charges").status_code == 403

    r = post(client, admin, f"/admin/charges/{req['id']}/waive")
    assert r.status_code == 200, r.text
    assert gateway.cancelled == [gateway.charge_for(f"charge:{req['id']}")]
    assert r.json()["charge_requests"][0]["status"] == "CANCELADA"
    assert balance(client, owner)["available_cents"] == b["payout_cents"]  # o aluguel sai; as extras não
    assert db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(models.LedgerEntry.booking_id == b["id"])) == 0
    assert post(client, admin, f"/admin/charges/{req['id']}/waive").status_code == 409  # não perdoa duas vezes
    assert any("cobrança" in m.subject.lower() for m in outbox if m.to == owner["_email"])


def test_admin_waives_unpaid_damage(client, db, gateway, clock, owner, customer, admin, eq):
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    clock.set("2027-03-12T18:00:00")
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    req = post(client, customer, f"/bookings/{b['id']}/damage/accept").json()["charge_requests"][0]
    r = post(client, admin, f"/admin/charges/{req['id']}/waive")
    assert r.status_code == 200, r.text
    assert balance(client, owner)["available_cents"] == b["payout_cents"]
    assert db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(models.LedgerEntry.booking_id == b["id"])) == 0


def test_waive_waits_for_an_open_contest(client, gateway, clock, owner, customer, admin, eq):
    b = _late_return(client, clock, gateway, owner, customer, eq)
    post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Devolvi no dia 12"})
    r = post(client, admin, f"/admin/charges/{b['charge_requests'][0]['id']}/waive")
    assert r.status_code == 409 and "contestação" in r.json()["detail"]


def test_admin_settles_a_transfer_that_got_no_answer(client, clock, owner, customer, admin, eq, outbox, monkeypatch):
    b = concluded(client, clock, owner, customer, eq["id"])
    gateway_fixture(monkeypatch)  # transferência fica sem resposta
    set_pix(client, owner)
    p = withdraw(client, owner, b["payout_cents"]).json()
    assert p["status"] == "PENDENTE"
    listed = get(client, admin, "/admin/payouts").json()
    assert [x["id"] for x in listed] == [p["id"]] and listed[0]["user_email"] == owner["_email"]

    r = post(client, admin, f"/admin/payouts/{p['id']}/settle", json={"done": False, "reason": "Recusada no painel do Asaas"})
    assert r.status_code == 200 and r.json()["status"] == "FALHOU", r.text
    assert balance(client, owner)["available_cents"] == b["payout_cents"]  # saque que não saiu volta ao saldo
    assert any("saque" in m.subject.lower() for m in outbox if m.to == owner["_email"])
    assert post(client, admin, f"/admin/payouts/{p['id']}/settle", json={"done": True}).status_code == 409
    assert get(client, admin, "/admin/payouts").json() == []


def test_admin_confirms_a_transfer_that_went_out(client, clock, owner, customer, admin, eq, monkeypatch):
    b = concluded(client, clock, owner, customer, eq["id"])
    gateway_fixture(monkeypatch)
    set_pix(client, owner)
    p = withdraw(client, owner, b["payout_cents"]).json()
    r = post(client, admin, f"/admin/payouts/{p['id']}/settle", json={"done": True})
    assert r.status_code == 200 and r.json()["status"] == "CONCLUIDO"
    assert balance(client, owner)["available_cents"] == 0
