"""Quem é afetado por uma decisão fica sabendo por e-mail: dano registrado, disputa e contestação decididas."""

from __future__ import annotations

import pytest

from .conftest import auth
from .helpers import approved_equipment
from .test_contests import RATE, no_show
from .test_lifecycle import started


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=RATE)


def post(client, user, url, **kw):
    return client.post(url, headers=auth(user), **kw)


def mails_to(outbox, user):
    return [m for m in outbox if m.to == user["_email"]]


def test_customer_is_told_of_the_damage_the_owner_reported(client, clock, owner, customer, eq, outbox):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T18:00:00")
    before = len(mails_to(outbox, customer))
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    sent = mails_to(outbox, customer)[before:]
    assert len(sent) == 1 and "dano" in sent[0].subject.lower()
    assert "R$ 10.000,00" in sent[0].text and f"/booking/{b['id']}" in sent[0].text


def test_both_sides_are_told_how_the_dispute_was_decided(client, clock, owner, customer, admin, eq, outbox):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T18:00:00")
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 4000, "description": "Motor"}]})
    post(client, customer, f"/bookings/{b['id']}/damage/contest", json={"reason": "O motor já tinha esse problema"})
    before = {u["_email"]: len(mails_to(outbox, u)) for u in (owner, customer)}
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve", json={"items": [{"unit_index": 0, "pct_bps": 1000}]})
    assert r.status_code == 200, r.text
    for u in (owner, customer):
        sent = mails_to(outbox, u)[before[u["_email"]]:]
        assert any("decid" in m.subject.lower() and "R$ 20.000,00" in m.text for m in sent), [m.subject for m in sent]


def test_both_sides_are_told_how_the_charge_contest_was_decided(client, clock, owner, customer, admin, eq, outbox):
    b = no_show(client, clock, owner, customer, eq)
    post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Fui às 8h e o pátio estava fechado"})
    before = {u["_email"]: len(mails_to(outbox, u)) for u in (owner, customer)}
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False})
    assert r.status_code == 200, r.text
    for u in (owner, customer):
        sent = mails_to(outbox, u)[before[u["_email"]]:]
        assert any("contestação" in m.subject.lower() and "revertida" in m.text.lower() for m in sent), [m.subject for m in sent]
