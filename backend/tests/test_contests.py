"""Cobranças que o locador lança sozinho (não comparecimento, diárias extras) podem ser contestadas
pelo cliente; multa do locador que cancela; reembolso de dias não usados."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app import engine, models
from app.config import settings

from .booking_helpers import balance, paid_booking
from .conftest import auth
from .helpers import approved_equipment

RATE = 100_000  # diária R$ 1.000
FEE_BPS = 1850  # MEDIO


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=RATE)


def post(client, user, url, **kw):
    return client.post(url, headers=auth(user), **kw)


def refunded(db, booking_id):
    return db.scalar(select(func.coalesce(func.sum(models.LedgerEntry.amount_cents), 0)).where(
        models.LedgerEntry.booking_id == booking_id, models.LedgerEntry.kind == "REFUND"))


def ledger_sum(db, booking_id):
    return db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(models.LedgerEntry.booking_id == booking_id))


def no_show(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-11T12:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/no-show")
    assert r.status_code == 200, r.text
    return r.json()


def late_return(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    clock.set("2027-03-14T15:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-14"})
    assert r.status_code == 200 and r.json()["extra_days"] == 2, r.text
    return r.json()


FIRST_DAY_PAYOUT = engine.quote(RATE, 1, 1, FEE_BPS)[2]


def test_no_show_payout_waits_for_the_contest_window(client, clock, owner, customer, eq):
    b = no_show(client, clock, owner, customer, eq)
    assert b["charge_contest_until"] is not None
    assert balance(client, owner) == {"pending_cents": FIRST_DAY_PAYOUT, "available_cents": 0}
    clock.set("2027-03-14T13:00:00")  # passou o prazo de 72 h sem contestação
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": FIRST_DAY_PAYOUT}
    r = post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Eu fui buscar"})
    assert r.status_code == 409


def test_customer_contests_no_show_and_admin_reverts_it(client, db, clock, owner, customer, admin, eq):
    b = no_show(client, clock, owner, customer, eq)
    r = post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Fui às 8h e o pátio estava fechado"})
    assert r.status_code == 200 and r.json()["charge_contest"] == "ABERTA", r.text
    assert post(client, owner, f"/bookings/{b['id']}/contest-charge", json={"reason": "xxx"}).status_code == 403
    assert b["id"] in [d["id"] for d in client.get("/admin/disputes", headers=auth(admin)).json()]
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False})
    assert r.status_code == 200, r.text
    assert r.json()["charge_contest"] == "REVERTIDA"
    assert refunded(db, b["id"]) == b["subtotal_cents"]  # cliente recebe tudo de volta
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": 0}
    assert ledger_sum(db, b["id"]) == 0


def test_admin_upholds_no_show(client, clock, owner, customer, admin, eq):
    b = no_show(client, clock, owner, customer, eq)
    post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Atrasei, mas fui"})
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": True})
    assert r.json()["charge_contest"] == "MANTIDA"
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": FIRST_DAY_PAYOUT}


def test_customer_contests_extra_days_and_admin_corrects_the_date(client, db, clock, owner, customer, admin, eq):
    b = late_return(client, clock, owner, customer, eq)
    assert balance(client, owner)["pending_cents"] > 0  # diárias extras e repasse aguardam o prazo
    r = post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Devolvi no dia 12, tenho o recibo"})
    assert r.status_code == 200, r.text
    assert post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False}).status_code == 422
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False, "returned_date": "2027-03-12"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["extra_days"] == 0 and body["returned_date"] == "2027-03-12"
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": b["payout_cents"]}
    assert ledger_sum(db, b["id"]) == 0


def test_admin_who_takes_part_cannot_decide(client, clock, owner, make_user, eq):
    admin_customer = make_user("Admin que alugou", admin=True)
    other_admin = make_user("Outra admin", admin=True)
    b = no_show(client, clock, owner, admin_customer, eq)
    post(client, admin_customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Fui buscar"})
    r = post(client, admin_customer, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False})
    assert r.status_code == 403
    assert post(client, other_admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False}).status_code == 200


def test_admin_who_takes_part_cannot_decide_damage_dispute(client, clock, owner, make_user, eq):
    admin_customer = make_user("Admin que alugou", admin=True)
    b = paid_booking(client, admin_customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 1000, "description": "Risco"}]})
    post(client, admin_customer, f"/bookings/{b['id']}/damage/contest", json={"reason": "Já estava riscado"})
    r = post(client, admin_customer, f"/admin/bookings/{b['id']}/resolve", json={"items": []})
    assert r.status_code == 403


def test_owner_who_cancels_a_paid_booking_pays_a_penalty(client, db, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    r = post(client, owner, f"/bookings/{b['id']}/cancel")
    assert r.status_code == 200, r.text
    penalty = (b["subtotal_cents"] * settings.owner_cancel_penalty_bps + 5000) // 10000
    assert r.json()["owner_penalty_cents"] == penalty
    assert refunded(db, b["id"]) == b["subtotal_cents"]
    assert balance(client, owner)["available_cents"] == -penalty
    assert ledger_sum(db, b["id"]) == 0


def test_owner_cancelling_an_unpaid_hold_pays_nothing(client, owner, customer, eq):
    from .booking_helpers import book

    b = book(client, customer, eq["id"]).json()
    r = post(client, owner, f"/bookings/{b['id']}/cancel")
    assert r.json()["owner_penalty_cents"] == 0


def test_early_return_refunds_unused_days(client, db, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    clock.set("2027-03-11T18:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-11"})
    assert r.status_code == 200, r.text
    body = r.json()
    sub, _fee, payout = engine.quote(RATE, 1, 1, FEE_BPS)
    assert body["unused_days"] == 1 and body["unused_refund_cents"] == sub
    assert refunded(db, b["id"]) == sub
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": b["payout_cents"] - payout}
    assert ledger_sum(db, b["id"]) == 0


class _PayoutSpy:
    is_async = False

    def __init__(self):
        from app.payments.simulated import SimulatedProvider

        self.inner, self.payouts = SimulatedProvider(), []

    def create_charge(self, **kw):
        return self.inner.create_charge(**kw)

    def cancel_charge(self, charge_id):
        return self.inner.cancel_charge(charge_id)

    def refund(self, *a):
        return self.inner.refund(*a)

    def transfer(self, **kw):
        self.payouts.append(kw["amount_cents"])
        return self.inner.transfer(**kw)


def _use(monkeypatch, spy):
    """O provedor vale para a locação e para os repasses por PIX."""
    from app.services import booking as svc
    from app.services import payouts

    monkeypatch.setattr(svc, "get_provider", lambda: spy)
    monkeypatch.setattr(payouts, "get_provider", lambda: spy)


def _customer_pix(client, customer):
    """A multa chega ao cliente por PIX: sem chave, ela espera."""
    r = client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725", "pix_key_type": "CPF", "current_password": "senha-forte"})
    assert r.status_code == 200, r.text


def test_penalty_paid_to_customer_only_from_what_the_owner_has(client, db, owner, customer, eq, monkeypatch):
    from app.services import booking as svc

    spy = _PayoutSpy()
    _use(monkeypatch, spy)
    _customer_pix(client, customer)
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    r = post(client, owner, f"/bookings/{b['id']}/cancel")  # locador sem saldo nenhum
    penalty = r.json()["owner_penalty_cents"]
    assert penalty > 0
    assert sum(spy.payouts) == 0  # a plataforma não paga do próprio bolso
    assert balance(client, owner)["available_cents"] == -penalty  # vira dívida do locador
    pending = db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(
        models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.kind == "COMPENSATION",
        models.LedgerEntry.available.is_(False)))
    assert pending == penalty  # crédito do cliente, a receber quando o locador pagar
    assert ledger_sum(db, b["id"]) == 0


def test_penalty_is_paid_at_once_when_the_owner_has_balance(client, db, clock, owner, customer, make_user, eq, monkeypatch):
    from app.services import booking as svc

    other = make_user("Outro cliente")  # locação concluída antes: o locador tem saldo
    done = paid_booking(client, other, eq["id"], start="2027-03-02", end="2027-03-03")
    clock.set("2027-03-02T12:00:00")
    post(client, owner, f"/bookings/{done['id']}/start")
    clock.set("2027-03-03T18:00:00")
    post(client, owner, f"/bookings/{done['id']}/return", json={"items": [], "returned_date": "2027-03-03"})
    spy = _PayoutSpy()
    _use(monkeypatch, spy)
    _customer_pix(client, customer)
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    penalty = post(client, owner, f"/bookings/{b['id']}/cancel").json()["owner_penalty_cents"]
    assert spy.payouts == [penalty]
    assert balance(client, owner)["available_cents"] == done["payout_cents"] - penalty


def test_closing_the_window_never_overwrites_a_contest(client, db, clock, owner, customer, eq):
    from app.services import booking as svc

    b = no_show(client, clock, owner, customer, eq)
    # a contestação chega no último instante e a varredura roda logo depois, com leitura antiga
    db.execute(models.Booking.__table__.update().where(models.Booking.id == b["id"]).values(
        charge_contest="ABERTA", charge_contest_reason="no limite"))
    db.commit()
    stale_now = clock.now.replace(day=20)
    real_scalars = db.scalars

    def stale_select(stmt):  # devolve a locação como se a contestação ainda não existisse
        rows = real_scalars(stmt).all()
        if not rows:
            row = db.get(models.Booking, b["id"])
            from sqlalchemy.orm.attributes import set_committed_value

            set_committed_value(row, "charge_contest", None)  # leitura antiga em memória (não é alteração)
            rows = [row]
        return type("R", (), {"all": lambda self: rows})()

    db.scalars = stale_select
    try:
        svc.settle_contest_windows(db, stale_now)
    finally:
        db.scalars = real_scalars
    db.expire_all()
    assert db.get(models.Booking, b["id"]).charge_contest == "ABERTA"
    assert balance(client, owner)["available_cents"] == 0


# ---------- Revisão: multa pendente, valor líquido do locador, reembolso no pagamento certo ----------


class _RefundSpy(_PayoutSpy):
    def __init__(self, refund_ok=True):
        super().__init__()
        self.charges, self.refunds, self.refund_ok = [], [], refund_ok

    def create_charge(self, **kw):
        r = self.inner.create_charge(**kw)
        self.charges.append(r.id)
        return r

    def refund(self, payment_id, amount):
        from app.payments.provider import PaymentResult

        self.refunds.append((payment_id, amount))
        return self.inner.refund(payment_id, amount) if self.refund_ok else PaymentResult(False, "", "Reembolso recusado.")


def _conclude_one_day(client, clock, owner, customer, eq_id, day):
    b = paid_booking(client, customer, eq_id, start=day, end=day)
    clock.set(f"{day}T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    clock.set(f"{day}T18:00:00")
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": day})
    return b


def test_pending_penalty_reaches_the_customer_as_the_owner_earns(client, db, clock, owner, customer, make_user, admin, monkeypatch):
    from app.services import booking as svc

    spy = _PayoutSpy()
    _use(monkeypatch, spy)
    _customer_pix(client, customer)
    big = approved_equipment(client, owner, admin, declared_value_cents=20_000_000, daily_rate_cents=RATE)
    small = approved_equipment(client, owner, admin, name="Compactador", declared_value_cents=1_000_000, daily_rate_cents=10_000)
    b = paid_booking(client, customer, big["id"], start="2027-03-20", end="2027-03-22")
    penalty = post(client, owner, f"/bookings/{b['id']}/cancel").json()["owner_penalty_cents"]  # 30.000, sem saldo
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["owner_penalty_paid_cents"] == 0

    other = make_user("Outro cliente")
    first = _conclude_one_day(client, clock, owner, other, small["id"], "2027-03-02")  # repasse pequeno: paga parte
    part = engine.quote(10_000, 1, 1, 2100)[2]  # PEQUENO
    assert spy.payouts == [part]
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["owner_penalty_paid_cents"] == part

    _conclude_one_day(client, clock, owner, other, big["id"], "2027-03-05")  # agora cobre o resto
    assert sum(spy.payouts) == penalty
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["owner_penalty_paid_cents"] == penalty
    assert ledger_sum(db, b["id"]) == 0 and ledger_sum(db, first["id"]) == 0


def test_owner_sees_what_they_actually_receive(client, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    clock.set("2027-03-10T18:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-10"})
    two_days_payout = engine.quote(RATE, 2, 1, FEE_BPS)[2]
    assert r.json()["owner_net_cents"] == b["payout_cents"] - two_days_payout


def test_extra_days_are_refunded_against_the_extra_charge(client, clock, owner, customer, admin, eq, monkeypatch):
    from app.services import booking as svc

    spy = _RefundSpy()
    _use(monkeypatch, spy)
    b = late_return(client, clock, owner, customer, eq)
    extra_payment = spy.charges[-1]
    post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Devolvi no dia 12"})
    post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False, "returned_date": "2027-03-12"})
    assert spy.refunds == [(extra_payment, engine.quote(RATE, 2, 1, FEE_BPS)[0])]


def test_refused_refund_keeps_the_contest_open(client, clock, owner, customer, admin, eq, monkeypatch):
    from app.services import booking as svc

    b = no_show(client, clock, owner, customer, eq)
    post(client, customer, f"/bookings/{b['id']}/contest-charge", json={"reason": "Fui buscar"})
    monkeypatch.setattr(svc, "get_provider", lambda: _RefundSpy(refund_ok=False))
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False})
    assert r.status_code == 502
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["charge_contest"] == "ABERTA"
