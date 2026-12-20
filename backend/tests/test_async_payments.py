"""Pagamento por gateway (Asaas): a cobrança fica pendente com um link e só vale quando o
webhook confirma. Cobranças posteriores (diárias extras, dano) seguram o repasse até serem pagas."""

from __future__ import annotations

import itertools

import pytest
from sqlalchemy import func, select

from app import engine, models
from app.config import settings
from app.payments.provider import Charge, PaymentResult, Transfer

from .booking_helpers import balance, book, pay
from .conftest import auth
from .helpers import approved_equipment

TOKEN = "t" * 40
RATE = 100_000
FEE_BPS = 1850


class FakeGateway:
    is_async = True

    def __init__(self) -> None:
        self._n = itertools.count(1)
        self.charges: dict[str, tuple[int, str]] = {}
        self.cancelled: list[str] = []
        self.refunds: list[tuple[str, int]] = []
        self.transfers: list[dict] = []
        self.refuse_refunds = False
        self.methods: list[str | None] = []

    def create_charge(self, *, amount_cents, description, ref, customer, method=None, card_number=None):
        cid = f"pay_{next(self._n)}"
        self.charges[cid] = (amount_cents, ref)
        self.methods.append(method)
        return Charge(cid, "PENDENTE", url=f"https://pagar.test/{cid}", customer_provider_id="cus_1")

    def cancel_charge(self, charge_id):
        self.cancelled.append(charge_id)

    def refund(self, payment_id, amount_cents):
        if self.refuse_refunds:
            return PaymentResult(False, payment_id, "Estorno recusado pelo gateway.")
        self.refunds.append((payment_id, amount_cents))
        return PaymentResult(True, payment_id, "ok")

    def transfer(self, *, amount_cents, pix_key, pix_key_type, ref, description):
        tid = f"tra_{next(self._n)}"
        self.transfers.append({"id": tid, "amount": amount_cents, "key": pix_key, "ref": ref})
        return Transfer(tid, "PENDENTE")

    def charge_for(self, ref: str) -> str:
        return next(cid for cid, (_, r) in self.charges.items() if r == ref)


@pytest.fixture
def gateway(monkeypatch):
    from app.services import booking as svc
    from app.services import payouts

    fake = FakeGateway()
    monkeypatch.setattr(svc, "get_provider", lambda: fake)
    monkeypatch.setattr(payouts, "get_provider", lambda: fake)
    monkeypatch.setattr(settings, "asaas_webhook_token", TOKEN)
    return fake


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=1, declared_value_cents=20_000_000, daily_rate_cents=RATE)


_evt = itertools.count(1)


def webhook(client, event: str, payment_id: str, ref: str, *, evt_id: str | None = None, token: str = TOKEN):
    body = {"id": evt_id or f"evt_{next(_evt)}", "event": event,
            "payment": {"id": payment_id, "status": event.removeprefix("PAYMENT_"), "externalReference": ref, "value": 1}}
    return client.post("/webhooks/asaas", json=body, headers={"asaas-access-token": token})


def with_document(client, user):
    r = client.patch("/me", headers=auth(user), json={"cpf_cnpj": "529.982.247-25"})
    assert r.status_code == 200, r.text


def pending_booking(client, customer, eq_id, **kw) -> dict:
    with_document(client, customer)
    r = book(client, customer, eq_id, **kw)
    assert r.status_code == 201, r.text
    r = pay(client, customer, r.json()["id"])
    assert r.status_code == 200, r.text
    return r.json()


def paid(client, gateway, customer, eq_id, **kw) -> dict:
    b = pending_booking(client, customer, eq_id, **kw)
    assert webhook(client, "PAYMENT_RECEIVED", gateway.charge_for(f"booking:{b['id']}"), f"booking:{b['id']}").status_code == 200
    return client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()


def ledger_rows(db, booking_id, kind=None):
    q = select(func.count()).select_from(models.LedgerEntry).where(models.LedgerEntry.booking_id == booking_id)
    if kind:
        q = q.where(models.LedgerEntry.kind == kind)
    return db.scalar(q)


def test_payment_waits_for_the_webhook(client, db, gateway, owner, customer, eq, outbox):
    b = pending_booking(client, customer, eq["id"])
    assert b["status"] == "PRE_RESERVADA"
    assert b["payment_url"] == f"https://pagar.test/{gateway.charge_for(f'booking:{b['id']}')}"
    assert ledger_rows(db, b["id"]) == 0

    assert webhook(client, "PAYMENT_RECEIVED", gateway.charge_for(f"booking:{b['id']}"), f"booking:{b['id']}").status_code == 200
    after = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert after["status"] == "PAGA" and after["payment_url"] is None
    assert ledger_rows(db, b["id"], "CHARGE") == 1
    assert balance(client, owner)["pending_cents"] == b["payout_cents"]
    subjects = {m.to: m.subject for m in outbox}
    assert "confirmado" in subjects[customer["_email"]].lower()
    assert "nova locação" in subjects[owner["_email"]].lower()


def test_gateway_payment_needs_cpf_or_cnpj(client, gateway, customer, eq):
    r = book(client, customer, eq["id"])
    resp = pay(client, customer, r.json()["id"])
    assert resp.status_code == 422
    assert "CPF ou CNPJ" in resp.json()["detail"]
    assert gateway.charges == {}


def test_paying_twice_reuses_the_same_link(client, gateway, customer, eq):
    b = pending_booking(client, customer, eq["id"])
    again = pay(client, customer, b["id"]).json()
    assert again["payment_url"] == b["payment_url"]
    assert len(gateway.charges) == 1


def test_repeated_or_out_of_order_events_pay_once(client, db, gateway, customer, eq):
    b = pending_booking(client, customer, eq["id"])
    ref, cid = f"booking:{b['id']}", gateway.charge_for(f"booking:{b['id']}")
    assert webhook(client, "PAYMENT_RECEIVED", cid, ref, evt_id="evt_x").status_code == 200
    assert webhook(client, "PAYMENT_RECEIVED", cid, ref, evt_id="evt_x").status_code == 200  # reentrega
    assert webhook(client, "PAYMENT_CONFIRMED", cid, ref).status_code == 200  # fora de ordem
    assert ledger_rows(db, b["id"], "CHARGE") == 1
    assert db.scalar(select(func.count()).select_from(models.WebhookEvent)) == 2


def test_webhook_rejects_wrong_or_missing_token(client, gateway, customer, eq):
    b = pending_booking(client, customer, eq["id"])
    cid = gateway.charge_for(f"booking:{b['id']}")
    assert webhook(client, "PAYMENT_RECEIVED", cid, f"booking:{b['id']}", token="errado").status_code == 401
    r = client.post("/webhooks/asaas", json={"id": "e", "event": "PAYMENT_RECEIVED", "payment": {}})
    assert r.status_code == 401
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "PRE_RESERVADA"


def test_webhook_ignores_unknown_references_and_events(client, gateway):
    assert webhook(client, "PAYMENT_RECEIVED", "pay_x", "booking:999").status_code == 200
    assert webhook(client, "PAYMENT_RECEIVED", "pay_x", "outra-coisa").status_code == 200
    r = client.post("/webhooks/asaas", json={"id": "e1", "event": "ACCOUNT_STATUS_UPDATED"}, headers={"asaas-access-token": TOKEN})
    assert r.status_code == 200


def test_late_payment_with_room_still_confirms(client, gateway, clock, customer, eq):
    b = pending_booking(client, customer, eq["id"])
    clock.now = clock.now.replace(hour=13)  # passou o prazo de 30 min
    webhook(client, "PAYMENT_RECEIVED", gateway.charge_for(f"booking:{b['id']}"), f"booking:{b['id']}")
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "PAGA"
    assert gateway.refunds == []


def test_late_payment_without_room_is_refunded(client, gateway, clock, customer, make_user, eq, outbox):
    first = pending_booking(client, customer, eq["id"])
    clock.now = clock.now.replace(hour=13)
    other = make_user("Outro cliente")
    second = paid(client, gateway, other, eq["id"])  # a única unidade foi para outra pessoa
    assert second["status"] == "PAGA"
    outbox.clear()
    cid = gateway.charge_for(f"booking:{first['id']}")
    webhook(client, "PAYMENT_RECEIVED", cid, f"booking:{first['id']}")
    after = client.get(f"/bookings/{first['id']}", headers=auth(customer)).json()
    assert after["status"] == "EXPIRADA"
    assert gateway.refunds == [(cid, first["subtotal_cents"])]
    assert any("devolvido" in m.subject.lower() for m in outbox if m.to == customer["_email"])


def test_cancelling_a_pending_booking_cancels_the_charge(client, gateway, customer, eq):
    b = pending_booking(client, customer, eq["id"])
    cid = gateway.charge_for(f"booking:{b['id']}")
    assert client.post(f"/bookings/{b['id']}/cancel", headers=auth(customer)).status_code == 200
    assert gateway.cancelled == [cid]
    # se o pagamento chegar mesmo assim, é devolvido
    webhook(client, "PAYMENT_RECEIVED", cid, f"booking:{b['id']}")
    assert gateway.refunds == [(cid, b["subtotal_cents"])]
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "CANCELADA"


def test_expiring_holds_cancels_pending_charges(client, db, gateway, clock, customer, eq):
    from app.services import booking as svc

    b = pending_booking(client, customer, eq["id"])
    clock.now = clock.now.replace(hour=13)
    assert svc.expire_holds(db, clock.now) == 1
    assert gateway.cancelled == [gateway.charge_for(f"booking:{b['id']}")]
    assert svc.expire_holds(db, clock.now) == 0


def _late_return(client, clock, gateway, owner, customer, eq) -> dict:
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    client.post(f"/bookings/{b['id']}/start", headers=auth(owner))
    clock.set("2027-03-14T15:00:00")
    r = client.post(f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-14"}, headers=auth(owner))
    assert r.status_code == 200, r.text
    return r.json()


def test_extra_days_are_charged_by_link_and_hold_the_payout(client, gateway, clock, owner, customer, eq, outbox):
    b = _late_return(client, clock, gateway, owner, customer, eq)
    reqs = b["charge_requests"]
    extra = engine.quote(RATE, 2, 1, FEE_BPS)
    assert [(r["kind"], r["amount_cents"], r["status"]) for r in reqs] == [("DIARIAS_EXTRAS", extra[0], "PENDENTE")]
    assert reqs[0]["payment_url"].startswith("https://pagar.test/")
    assert any("diárias extras" in m.subject.lower() for m in outbox if m.to == customer["_email"])

    clock.set("2027-03-18T15:00:00")  # passou o prazo de contestação, mas a cobrança não foi paga
    assert balance(client, owner)["available_cents"] == 0
    charge_ref = f"charge:{reqs[0]['id']}"
    webhook(client, "PAYMENT_RECEIVED", gateway.charge_for(charge_ref), charge_ref)
    assert balance(client, owner)["available_cents"] == b["payout_cents"] + extra[2]
    after = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert after["charge_requests"][0]["status"] == "PAGA" and after["charge_requests"][0]["payment_url"] is None


def test_reverting_unpaid_extra_days_cancels_the_charge(client, gateway, clock, owner, customer, admin, eq):
    b = _late_return(client, clock, gateway, owner, customer, eq)
    req = b["charge_requests"][0]
    cid = gateway.charge_for(f"charge:{req['id']}")
    client.post(f"/bookings/{b['id']}/contest-charge", json={"reason": "Devolvi no dia 12"}, headers=auth(customer))
    r = client.post(f"/admin/bookings/{b['id']}/resolve-charge", json={"uphold": False, "returned_date": "2027-03-12"},
                    headers=auth(admin))
    assert r.status_code == 200, r.text
    assert gateway.cancelled == [cid] and gateway.refunds == []
    assert r.json()["charge_requests"][0]["status"] == "CANCELADA"
    assert balance(client, owner)["available_cents"] == b["payout_cents"]


def test_damage_is_charged_by_link_and_credited_when_paid(client, db, gateway, clock, owner, customer, eq):
    b = paid(client, gateway, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    client.post(f"/bookings/{b['id']}/start", headers=auth(owner))
    clock.set("2027-03-12T18:00:00")
    client.post(f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]},
                headers=auth(owner))
    r = client.post(f"/bookings/{b['id']}/damage/accept", headers=auth(customer))
    assert r.status_code == 200, r.text
    damage = 20_000_000 * 500 // 10_000
    req = r.json()["charge_requests"][0]
    assert (req["kind"], req["amount_cents"], req["status"]) == ("DANO", damage, "PENDENTE")
    assert balance(client, owner)["available_cents"] == 0  # nem o aluguel: a locação tem cobrança aberta

    webhook(client, "PAYMENT_CONFIRMED", gateway.charge_for(f"charge:{req['id']}"), f"charge:{req['id']}")
    assert balance(client, owner)["available_cents"] == b["payout_cents"] + damage
    assert db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(models.LedgerEntry.booking_id == b["id"])) == 0


# --- revisão final: caminhos de dinheiro real -------------------------------------------


def test_paid_then_cancelled_is_not_refunded_again_by_a_later_paid_event(client, gateway, customer, eq):
    b = paid(client, gateway, customer, eq["id"])
    cid = gateway.charge_for(f"booking:{b['id']}")
    assert client.post(f"/bookings/{b['id']}/cancel", headers=auth(customer)).status_code == 200
    assert gateway.refunds == [(cid, b["subtotal_cents"])]
    # cartão: CONFIRMED na autorização, RECEIVED na liquidação (dias depois)
    assert webhook(client, "PAYMENT_CONFIRMED", cid, f"booking:{b['id']}").status_code == 200
    assert gateway.refunds == [(cid, b["subtotal_cents"])]


def test_no_show_is_not_refunded_again_by_a_later_paid_event(client, gateway, clock, owner, customer, eq):
    b = paid(client, gateway, customer, eq["id"], start="2027-03-02", end="2027-03-04")
    cid = gateway.charge_for(f"booking:{b['id']}")
    clock.now = clock.now.replace(day=3)
    assert client.post(f"/bookings/{b['id']}/no-show", headers=auth(owner)).status_code == 200
    assert len(gateway.refunds) == 1
    webhook(client, "PAYMENT_CONFIRMED", cid, f"booking:{b['id']}")
    assert len(gateway.refunds) == 1


def test_no_show_refund_refused_keeps_the_booking_paid(client, db, gateway, clock, owner, customer, eq):
    b = paid(client, gateway, customer, eq["id"], start="2027-03-02", end="2027-03-04")
    clock.now = clock.now.replace(day=3)
    gateway.refuse_refunds = True
    r = client.post(f"/bookings/{b['id']}/no-show", headers=auth(owner))
    assert r.status_code == 502
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "PAGA"
    assert ledger_rows(db, b["id"], "REFUND") == 0


def test_hold_expired_by_a_page_view_still_gets_its_charge_cancelled(client, db, gateway, clock, customer, eq):
    from app.services import booking as svc

    b = pending_booking(client, customer, eq["id"])
    clock.now = clock.now.replace(hour=13)
    assert client.get("/bookings/mine", headers=auth(customer)).status_code == 200  # expira na leitura
    svc.expire_holds(db, clock.now)
    assert gateway.cancelled == [gateway.charge_for(f"booking:{b['id']}")]
    svc.expire_holds(db, clock.now)
    assert len(gateway.cancelled) == 1  # uma vez só


def test_paid_event_for_an_unknown_charge_of_the_booking_is_refunded(client, gateway, customer, admin, eq, outbox):
    b = pending_booking(client, customer, eq["id"])
    stray = gateway.create_charge(amount_cents=b["subtotal_cents"], description="x", ref=f"booking:{b['id']}", customer=None)
    assert webhook(client, "PAYMENT_RECEIVED", stray.id, f"booking:{b['id']}").status_code == 200
    assert gateway.refunds == [(stray.id, b["subtotal_cents"])]
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "PRE_RESERVADA"


def test_late_payment_after_the_start_date_is_refunded_even_with_room(client, gateway, clock, customer, eq):
    b = pending_booking(client, customer, eq["id"], start="2027-03-02", end="2027-03-04")
    clock.now = clock.now.replace(day=3)
    cid = gateway.charge_for(f"booking:{b['id']}")
    webhook(client, "PAYMENT_RECEIVED", cid, f"booking:{b['id']}")
    assert gateway.refunds == [(cid, b["subtotal_cents"])]
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "EXPIRADA"


def test_gateway_charge_uses_the_chosen_method_not_boleto(client, gateway, customer, eq):
    with_document(client, customer)
    r = book(client, customer, eq["id"])
    assert client.post(f"/bookings/{r.json()['id']}/pay", headers=auth(customer), json={"method": "CARTAO"}).status_code == 200
    assert gateway.methods[-1] == "CARTAO"


def test_stray_payment_is_refunded_once_across_its_events(client, gateway, customer, eq):
    """O Asaas manda RECEIVED e CONFIRMED (ids diferentes) para o mesmo pagamento: o estorno sai uma vez só,
    e um segundo pedido recusado pelo gateway não trava a fila de webhooks com 502."""
    b = pending_booking(client, customer, eq["id"])
    stray = gateway.create_charge(amount_cents=b["subtotal_cents"], description="x", ref=f"booking:{b['id']}", customer=None)
    assert webhook(client, "PAYMENT_CONFIRMED", stray.id, f"booking:{b['id']}").status_code == 200
    gateway.refuse_refunds = True  # já estornado: o gateway recusaria um segundo pedido
    assert webhook(client, "PAYMENT_RECEIVED", stray.id, f"booking:{b['id']}").status_code == 200
    assert gateway.refunds == [(stray.id, b["subtotal_cents"])]
