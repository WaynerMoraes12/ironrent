"""Saque do locador por PIX e multa paga ao cliente por PIX."""

from __future__ import annotations

import pytest

from app import engine
from app.config import settings

from .booking_helpers import balance, paid_booking
from .conftest import auth
from .helpers import approved_equipment
from .test_async_payments import TOKEN, FakeGateway

RATE = 100_000
FEE_BPS = 1850


@pytest.fixture
def eq(client, owner, admin):
    return approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=RATE)


def concluded(client, clock, owner, customer, eq_id, start="2027-03-10", end="2027-03-12") -> dict:
    b = paid_booking(client, customer, eq_id, start=start, end=end)
    clock.set(f"{start}T12:00:00")
    client.post(f"/bookings/{b['id']}/start", headers=auth(owner))
    clock.set(f"{end}T18:00:00")
    r = client.post(f"/bookings/{b['id']}/return", json={"items": []}, headers=auth(owner))
    assert r.json()["status"] == "CONCLUIDA", r.text
    return b


def set_pix(client, user, key="52998224725", kind="CPF"):
    assert client.patch("/me", headers=auth(user), json={"pix_key": key, "pix_key_type": kind, "current_password": "senha-forte"}).status_code == 200


def withdraw(client, user, amount):
    return client.post("/me/withdrawals", headers=auth(user), json={"amount_cents": amount})


def test_withdrawal_needs_pix_key_and_balance(client, clock, owner, customer, eq):
    b = concluded(client, clock, owner, customer, eq["id"])
    available = balance(client, owner)["available_cents"]
    assert available == b["payout_cents"]
    r = withdraw(client, owner, 1000)
    assert r.status_code == 422 and "chave PIX" in r.json()["detail"]
    set_pix(client, owner)
    assert withdraw(client, owner, available + 1).status_code == 409
    assert withdraw(client, owner, 0).status_code == 422
    r = withdraw(client, owner, available - 1000)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "CONCLUIDO" and r.json()["pix_key"] == "52998224725"
    assert balance(client, owner)["available_cents"] == 1000
    assert withdraw(client, owner, 1001).status_code == 409  # o que já saiu não sai de novo
    listed = client.get("/me/withdrawals", headers=auth(owner)).json()
    assert [w["amount_cents"] for w in listed] == [available - 1000]


def gateway_fixture(monkeypatch) -> FakeGateway:
    from app.services import booking as svc
    from app.services import payouts

    fake = FakeGateway()
    monkeypatch.setattr(payouts, "get_provider", lambda: fake)
    monkeypatch.setattr(svc, "get_provider", lambda: fake)
    monkeypatch.setattr(settings, "asaas_webhook_token", TOKEN)
    return fake


def transfer_event(client, event, transfer_id, ref, reason=None):
    body = {"id": f"evt_{transfer_id}_{event}", "event": event,
            "transfer": {"id": transfer_id, "status": event.removeprefix("TRANSFER_"), "externalReference": ref,
                         "failReason": reason}}
    return client.post("/webhooks/asaas", json=body, headers={"asaas-access-token": TOKEN})


def test_failed_transfer_returns_money_to_balance(client, clock, owner, customer, eq, monkeypatch, outbox):
    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    available = balance(client, owner)["available_cents"]
    fake = gateway_fixture(monkeypatch)
    r = withdraw(client, owner, available)
    assert r.json()["status"] == "PENDENTE"
    assert balance(client, owner)["available_cents"] == 0
    t = fake.transfers[0]
    assert transfer_event(client, "TRANSFER_FAILED", t["id"], t["ref"], reason="Chave PIX não encontrada").status_code == 200
    w = client.get("/me/withdrawals", headers=auth(owner)).json()[0]
    assert w["status"] == "FALHOU" and w["fail_reason"] == "Chave PIX não encontrada"
    assert balance(client, owner)["available_cents"] == available
    assert any("não foi concluído" in m.subject for m in outbox if m.to == owner["_email"])

    # nova tentativa e sucesso
    withdraw(client, owner, available)
    t2 = fake.transfers[1]
    transfer_event(client, "TRANSFER_DONE", t2["id"], t2["ref"])
    assert client.get("/me/withdrawals", headers=auth(owner)).json()[0]["status"] == "CONCLUIDO"
    assert balance(client, owner)["available_cents"] == 0


def test_transfer_validation_approves_only_our_transfers(client, clock, owner, customer, eq, monkeypatch):
    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    fake = gateway_fixture(monkeypatch)
    withdraw(client, owner, 5000)
    t = fake.transfers[0]
    url = "/webhooks/asaas/transfer-validation"
    hdr = {"asaas-access-token": TOKEN}
    ok = client.post(url, headers=hdr, json={"type": "TRANSFER", "transfer": {"id": t["id"], "value": 50.0, "externalReference": t["ref"]}})
    assert ok.json() == {"status": "APPROVED"}
    wrong_value = client.post(url, headers=hdr, json={"type": "TRANSFER", "transfer": {"id": t["id"], "value": 5000.0, "externalReference": t["ref"]}})
    assert wrong_value.json()["status"] == "REFUSED"
    unknown = client.post(url, headers=hdr, json={"type": "TRANSFER", "transfer": {"id": "tra_x", "value": 1.0, "externalReference": "payout:999"}})
    assert unknown.json()["status"] == "REFUSED"
    assert client.post(url, json={"type": "TRANSFER", "transfer": {}}).status_code == 401


def test_owner_penalty_reaches_customer_by_pix(client, clock, owner, customer, eq, outbox):
    concluded(client, clock, owner, customer, eq["id"], start="2027-03-02", end="2027-03-03")  # dá saldo ao locador
    b = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-22")
    r = client.post(f"/bookings/{b['id']}/cancel", headers=auth(owner))
    penalty = r.json()["owner_penalty_cents"]
    assert penalty and r.json()["owner_penalty_paid_cents"] == 0  # cliente sem chave PIX: fica esperando
    assert any("chave PIX" in m.text for m in outbox if m.to == customer["_email"])

    set_pix(client, customer, "cliente@teste.dev", "EMAIL")  # cadastrar a chave libera o pagamento
    after = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert after["owner_penalty_paid_cents"] == penalty
    payouts = client.get("/me/withdrawals", headers=auth(customer)).json()
    assert [(p["kind"], p["amount_cents"], p["status"]) for p in payouts] == [("MULTA", penalty, "CONCLUIDO")]


def test_compensation_does_not_touch_owner_withdrawable_twice(client, clock, owner, customer, eq):
    concluded(client, clock, owner, customer, eq["id"], start="2027-03-02", end="2027-03-03")
    set_pix(client, customer, "cliente@teste.dev", "EMAIL")
    before = balance(client, owner)["available_cents"]
    b = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-22")
    penalty = client.post(f"/bookings/{b['id']}/cancel", headers=auth(owner)).json()["owner_penalty_cents"]
    assert balance(client, owner)["available_cents"] == before - penalty
    set_pix(client, owner)
    assert withdraw(client, owner, before - penalty + 1).status_code == 409
    assert withdraw(client, owner, before - penalty).status_code == 201
    assert engine.quote(RATE, 1, 1, FEE_BPS)[2] > 0


class _OneShot:
    """Provedor cuja primeira transferência devolve o resultado dado; as demais concluem."""

    is_async = True

    def __init__(self, first):
        self.first, self.sent = first, []

    def transfer(self, *, amount_cents, pix_key, pix_key_type, ref, description):
        from app.payments.provider import Transfer

        self.sent.append(ref)
        return self.first if len(self.sent) == 1 else Transfer(f"tra_{len(self.sent)}", "CONCLUIDO", "")


def test_unanswered_transfer_keeps_money_out_until_asaas_says(client, clock, owner, customer, eq, monkeypatch):
    from app.payments.provider import Transfer
    from app.services import payouts

    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    available = balance(client, owner)["available_cents"]
    gateway_fixture(monkeypatch)
    monkeypatch.setattr(payouts, "get_provider", lambda: _OneShot(Transfer("", "PENDENTE", "sem resposta")))
    assert withdraw(client, owner, available).json()["status"] == "PENDENTE"
    assert balance(client, owner)["available_cents"] == 0  # pode ter saído: não volta ao saldo
    w = client.get("/me/withdrawals", headers=auth(owner)).json()[0]
    hdr = {"asaas-access-token": TOKEN}
    ref = f"payout:{w['id']}"
    ok = client.post("/webhooks/asaas/transfer-validation", headers=hdr,
                     json={"type": "TRANSFER", "transfer": {"id": "tra_9", "value": available / 100, "externalReference": ref}})
    assert ok.json() == {"status": "APPROVED"}
    transfer_event(client, "TRANSFER_DONE", "tra_9", ref)
    assert client.get("/me/withdrawals", headers=auth(owner)).json()[0]["status"] == "CONCLUIDO"


def test_done_event_wins_over_a_local_failure(client, clock, owner, customer, eq, monkeypatch):
    from app.payments.provider import Transfer
    from app.services import payouts

    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    available = balance(client, owner)["available_cents"]
    gateway_fixture(monkeypatch)
    monkeypatch.setattr(payouts, "get_provider", lambda: _OneShot(Transfer("", "FALHOU", "recusada")))
    assert withdraw(client, owner, available).json()["status"] == "FALHOU"
    w = client.get("/me/withdrawals", headers=auth(owner)).json()[0]
    transfer_event(client, "TRANSFER_DONE", "tra_7", f"payout:{w['id']}")  # o dinheiro saiu mesmo assim
    assert client.get("/me/withdrawals", headers=auth(owner)).json()[0]["status"] == "CONCLUIDO"
    assert balance(client, owner)["available_cents"] == 0


def test_penalty_waiting_for_key_is_sent_once_even_if_retried_meanwhile(client, clock, owner, customer, eq, monkeypatch, db_sessionmaker):
    from app.models import User
    from app.payments.provider import Transfer
    from app.services import payouts

    concluded(client, clock, owner, customer, eq["id"], start="2027-03-02", end="2027-03-03")
    b = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-22")
    client.post(f"/bookings/{b['id']}/cancel", headers=auth(owner))  # multa espera a chave do cliente
    with db_sessionmaker() as s:
        s.get(User, customer["_id"]).pix_key, s.get(User, customer["_id"]).pix_key_type = "cliente@teste.dev", "EMAIL"
        s.commit()

    import threading

    def other_request():
        with db_sessionmaker() as other:
            payouts.retry_waiting(other, other.get(User, customer["_id"]), clock.now)

    others: list[threading.Thread] = []

    class Concurrent(_OneShot):
        def transfer(self, **kw):  # outra requisição chega enquanto o PIX está sendo pedido
            if not others:
                others.append(threading.Thread(target=other_request))
                others[0].start()
                others[0].join(0.3)  # sem trava, ela mandaria o PIX agora
            return super().transfer(**kw)

    gw = Concurrent(Transfer("tra_1", "CONCLUIDO", ""))
    monkeypatch.setattr(payouts, "get_provider", lambda: gw)
    with db_sessionmaker() as s:
        payouts.retry_waiting(s, s.get(User, customer["_id"]), clock.now)
    others[0].join(15)
    assert len(gw.sent) == 1


# --- revisão final: o PIX só sai depois de registrado ------------------------------------


def test_transfer_validation_during_the_request_finds_the_payout(client, clock, owner, customer, eq, monkeypatch, db_sessionmaker):
    from app.services import payouts

    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    fake = gateway_fixture(monkeypatch)
    seen: list[bool] = []
    original = fake.transfer

    def transfer(**kw):  # o Asaas chama a validação antes de responder ao pedido
        with db_sessionmaker() as other:
            seen.append(payouts.validate_transfer(other, {"id": "tra_v", "value": kw["amount_cents"] / 100,
                                                           "externalReference": kw["ref"], "pixAddressKey": kw["pix_key"]}))
        return original(**kw)

    fake.transfer = transfer
    assert withdraw(client, owner, 5000).status_code == 201
    assert seen == [True]


def test_transfer_validation_refuses_another_pix_key(client, clock, owner, customer, eq, monkeypatch):
    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    fake = gateway_fixture(monkeypatch)
    withdraw(client, owner, 5000)
    t = fake.transfers[0]
    url, hdr = "/webhooks/asaas/transfer-validation", {"asaas-access-token": TOKEN}
    base = {"id": t["id"], "value": 50.0, "externalReference": t["ref"]}
    other = client.post(url, headers=hdr, json={"type": "TRANSFER", "transfer": {**base, "pixAddressKey": "ladrao@x.com"}})
    assert other.json()["status"] == "REFUSED"
    same = client.post(url, headers=hdr, json={"type": "TRANSFER", "transfer": {**base, "pixAddressKey": "529.982.247-25"}})
    assert same.json() == {"status": "APPROVED"}


def test_compensation_freed_by_a_page_view_is_sent_by_the_tick_once(client, clock, owner, customer, make_user, eq, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "s" * 32)
    set_pix(client, customer, "cliente@teste.dev", "EMAIL")
    b = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-22")
    r = client.post(f"/bookings/{b['id']}/cancel", headers=auth(owner))
    penalty = r.json()["owner_penalty_cents"]
    assert penalty and r.json()["owner_penalty_paid_cents"] == 0  # locador sem saldo: vira dívida
    other = make_user("Outro cliente")
    late = paid_booking(client, other, eq["id"], start="2027-03-05", end="2027-03-06")
    clock.set("2027-03-05T12:00:00")
    assert client.post(f"/bookings/{late['id']}/start", headers=auth(owner)).status_code == 200
    clock.set("2027-03-08T18:00:00")  # devolveu 2 dias depois: diárias extras com prazo de contestação
    assert client.post(f"/bookings/{late['id']}/return", json={"items": []}, headers=auth(owner)).status_code == 200
    clock.set("2027-03-12T12:00:00")
    client.get("/bookings/mine", headers=auth(other))  # a leitura encerra o prazo e libera o repasse
    sent = client.get("/me/withdrawals", headers=auth(customer)).json()
    assert [(p["kind"], p["status"]) for p in sent] == [("MULTA", "FILA")]  # na fila, sem PIX numa leitura
    hdr = {"Authorization": f"Bearer {'s' * 32}"}
    assert client.post("/tasks/tick", headers=hdr).status_code == 200
    assert client.post("/tasks/tick", headers=hdr).status_code == 200
    sent = client.get("/me/withdrawals", headers=auth(customer)).json()
    assert [(p["kind"], p["status"]) for p in sent] == [("MULTA", "CONCLUIDO")]
