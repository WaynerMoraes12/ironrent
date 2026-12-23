"""Política de cancelamento do cliente: quanto mais perto da retirada, mais fica com o locador, que
segurou a máquina e recusou outros clientes. Se a máquina for alugada de novo nas mesmas datas, o
locador não perdeu nada e o valor retido volta ao cliente que cancelou."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app import engine, models

from .booking_helpers import balance, paid_booking
from .conftest import auth
from .helpers import approved_equipment

RATE = 100_000  # diária R$ 1.000
FEE_BPS = 1850  # MEDIO
# Relógio dos testes: 01/03/2027, 9h em Brasília.


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=1, declared_value_cents=20_000_000, daily_rate_cents=RATE)


def cancel(client, user, booking_id):
    r = client.post(f"/bookings/{booking_id}/cancel", headers=auth(user))
    assert r.status_code == 200, r.text
    return r.json()


def refunded(db, booking_id):
    return db.scalar(select(func.coalesce(func.sum(models.LedgerEntry.amount_cents), 0)).where(
        models.LedgerEntry.booking_id == booking_id, models.LedgerEntry.kind == "REFUND"))


def ran(client, clock, owner, booking):
    """A nova locação aconteceu de fato: o locador registrou a retirada no primeiro dia."""
    clock.set(f"{booking['start_date']}T12:00:00")
    r = client.post(f"/bookings/{booking['id']}/start", headers=auth(owner))
    assert r.status_code == 200, r.text


def ledger_sum(db, booking_id):
    return db.scalar(select(func.coalesce(func.sum(models.LedgerEntry.amount_cents), 0)).where(
        models.LedgerEntry.booking_id == booking_id))


def payout_of(cents):
    return engine.quote(cents, 1, 1, FEE_BPS)[2]


def test_cancel_seven_days_ahead_refunds_everything(client, db, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-08", end="2027-03-10")
    out = cancel(client, customer, b["id"])
    assert out["cancel_fee_cents"] == 0
    assert refunded(db, b["id"]) == b["subtotal_cents"]
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": 0}


def test_policy_dates_are_on_the_booking(client, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    assert b["cancel_free_until"] == "2027-03-03"  # até 7 dias antes, de graça
    assert b["cancel_half_until"] == "2027-03-08"  # até 2 dias antes, metade


def test_cancel_four_days_ahead_keeps_half(client, db, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    out = cancel(client, customer, b["id"])
    assert out["status"] == "CANCELADA"
    assert out["cancel_fee_cents"] == 150_000
    assert refunded(db, b["id"]) == 150_000
    assert balance(client, owner) == {"pending_cents": payout_of(150_000), "available_cents": 0}
    assert ledger_sum(db, b["id"]) == 0


def test_cancel_on_the_eve_keeps_everything(client, db, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-02", end="2027-03-04")
    out = cancel(client, customer, b["id"])
    assert out["cancel_fee_cents"] == b["subtotal_cents"]
    assert refunded(db, b["id"]) == 0
    assert ledger_sum(db, b["id"]) == 0


def test_retention_never_passes_one_week_of_rental(client, db, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-02", end="2027-03-31")  # 30 dias
    out = cancel(client, customer, b["id"])
    assert out["cancel_fee_cents"] == 7 * RATE
    assert refunded(db, b["id"]) == b["subtotal_cents"] - 7 * RATE


def test_retained_value_reaches_the_owner_after_the_period(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    clock.set("2027-03-07T20:00:00")  # ainda dentro do período: alguém pode alugar e o cliente receber de volta
    assert balance(client, owner)["available_cents"] == 0
    clock.set("2027-03-08T12:00:00")
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": payout_of(150_000)}


def test_dates_rented_again_give_the_retained_value_back(client, db, clock, owner, customer, make_user, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    other = make_user("Outra construtora")
    ran(client, clock, owner, paid_booking(client, other, eq["id"], start="2027-03-05", end="2027-03-07"))
    clock.set("2027-03-08T12:00:00")  # o período terminou com a máquina alugada de novo
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["cancel_fee_refunded_cents"] == 150_000
    assert refunded(db, b["id"]) == b["subtotal_cents"]
    assert ledger_sum(db, b["id"]) == 0
    assert balance(client, owner)["available_cents"] == 0  # o repasse da nova locação espera a devolução


def test_dates_rented_again_in_part_give_back_in_proportion(client, db, clock, owner, customer, make_user, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    ran(client, clock, owner, paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-06", end="2027-03-06"))
    clock.set("2027-03-08T12:00:00")
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["cancel_fee_refunded_cents"] == 50_000


def test_new_rental_on_a_spare_unit_gives_nothing_back(client, db, clock, owner, admin, customer, make_user):
    two = approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=RATE)
    b = paid_booking(client, customer, two["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    # A segunda unidade já estava livre: o locador continua sem a locação que perdeu.
    ran(client, clock, owner, paid_booking(client, make_user("Outra"), two["id"], start="2027-03-05", end="2027-03-07"))
    clock.set("2027-03-08T12:00:00")
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["cancel_fee_refunded_cents"] == 0


def test_same_freed_dates_are_not_given_back_twice(client, db, clock, owner, customer, make_user, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    ran(client, clock, owner, paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-05", end="2027-03-07"))
    clock.set("2027-03-08T12:00:00")
    client.get(f"/bookings/{b['id']}", headers=auth(customer))
    client.get(f"/bookings/{b['id']}", headers=auth(customer))
    assert refunded(db, b["id"]) == b["subtotal_cents"]
    assert ledger_sum(db, b["id"]) == 0


def test_owner_cancelling_still_refunds_everything_plus_penalty(client, db, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-02", end="2027-03-04")
    out = cancel(client, owner, b["id"])
    assert out["cancel_fee_cents"] == 0
    assert refunded(db, b["id"]) == b["subtotal_cents"]


def test_nothing_comes_back_before_the_period_ends(client, db, customer, make_user, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-05", end="2027-03-07")
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["cancel_fee_refunded_cents"] == 0  # a nova locação ainda pode não acontecer


def test_rebooking_that_is_cancelled_later_gives_nothing_back(client, db, clock, owner, customer, make_user, eq):
    """Achado da revisão de segurança: um parceiro reservava dias lá na frente, o primeiro recebia a
    retenção na hora, e o parceiro cancelava de graça. Agora só conta locação que de fato aconteceu."""
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-04-03")  # 30 dias
    cancel(client, customer, b["id"])  # 4 dias antes: retém uma semana de diárias
    friend = make_user("Parceiro")
    later = paid_booking(client, friend, eq["id"], start="2027-03-25", end="2027-03-30")
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 0
    cancel(client, friend, later["id"])  # mais de 7 dias antes: de graça
    clock.set("2027-04-04T12:00:00")
    got = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert got["cancel_fee_refunded_cents"] == 0
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": payout_of(7 * RATE)}


def test_two_late_cancellations_with_no_rental_give_nothing_back(client, db, clock, owner, customer, make_user, eq):
    """Achado da revisão de segurança: A cancela, B reserva a vaga e cancela também; somadas, as duas
    passavam da frota e A parecia realugado sem ninguém ter usado a máquina."""
    a = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, a["id"])
    friend = make_user("Parceiro")
    b = paid_booking(client, friend, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, friend, b["id"])
    clock.set("2027-03-08T12:00:00")
    assert client.get(f"/bookings/{a['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 0
    assert client.get(f"/bookings/{b['id']}", headers=auth(friend)).json()["cancel_fee_refunded_cents"] == 0


def test_growing_the_fleet_later_does_not_cut_the_give_back(client, db, clock, owner, customer, make_user, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    ran(client, clock, owner, paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-05", end="2027-03-07"))
    r = client.patch(f"/equipments/{eq['id']}", json={"units": 3}, headers=auth(owner))
    assert r.status_code == 200, r.text
    clock.set("2027-03-08T12:00:00")
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 150_000


def test_rebooking_not_picked_up_yet_waits(client, db, clock, owner, customer, make_user, eq):
    """Achado da revisão: reserva paga ainda pode virar não comparecimento; a conta espera a retirada."""
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    other = paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-07", end="2027-03-09")
    clock.set("2027-03-08T09:00:00")
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 0
    assert balance(client, owner)["available_cents"] == 0  # a retenção também espera
    assert client.post(f"/bookings/{other['id']}/start", headers=auth(owner)).status_code == 200
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 50_000


def test_failed_give_back_is_not_retried_and_the_team_is_told(client, db, clock, owner, customer, make_user, eq, outbox, monkeypatch):
    """Achado da revisão: estorno que falha sem resposta clara não pode ser repetido sozinho a cada tarefa
    (poderia devolver duas vezes). Fica para a equipe conferir no gateway."""
    from app.config import settings
    from app.payments import PaymentResult
    from app.services import cancellation

    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    ran(client, clock, owner, paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-05", end="2027-03-07"))
    calls = []

    class Broken:
        def refund(self, payment_id, amount_cents):
            calls.append(amount_cents)
            return PaymentResult(False, payment_id, "tempo esgotado")

    monkeypatch.setattr(cancellation, "get_provider", lambda: Broken())
    monkeypatch.setattr(settings, "admin_email", "equipe@ironrent.dev")
    clock.set("2027-03-08T12:00:00")
    client.get(f"/bookings/{b['id']}", headers=auth(customer))
    client.get(f"/bookings/{b['id']}", headers=auth(customer))
    assert calls == [150_000]
    assert any("equipe@ironrent.dev" in str(m) for m in outbox)
    assert ledger_sum(db, b["id"]) == 0


def test_same_slot_cancelled_twice_beside_an_old_rental_gives_nothing_back(client, db, clock, owner, admin, customer, make_user):
    """Achado da revisão de segurança: frota de 2, uma unidade alugada desde antes, e a outra cancelada
    duas vezes seguidas. Ninguém usou a vaga liberada, então ninguém recebe de volta."""
    two = approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=RATE)
    old = paid_booking(client, make_user("Obra antiga"), two["id"], start="2027-03-05", end="2027-03-07")
    a = paid_booking(client, customer, two["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, a["id"])
    friend = make_user("Parceiro")
    b = paid_booking(client, friend, two["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, friend, b["id"])
    ran(client, clock, owner, old)
    clock.set("2027-03-08T12:00:00")
    assert client.get(f"/bookings/{a['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 0
    assert client.get(f"/bookings/{b['id']}", headers=auth(friend)).json()["cancel_fee_refunded_cents"] == 0


def test_wait_for_pickup_ends_with_the_new_rental_period(client, db, clock, owner, customer, make_user, eq):
    """Achado da revisão: se o locador nunca registra a retirada, a conta não espera para sempre. Passado o
    período da locação nova sem não comparecimento, ela conta como acontecida (foi paga)."""
    b = paid_booking(client, customer, eq["id"], start="2027-03-05", end="2027-03-07")
    cancel(client, customer, b["id"])
    paid_booking(client, make_user("Outra"), eq["id"], start="2027-03-07", end="2027-03-09")
    clock.set("2027-03-09T20:00:00")
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 0
    clock.set("2027-03-10T12:00:00")
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["cancel_fee_refunded_cents"] == 50_000
