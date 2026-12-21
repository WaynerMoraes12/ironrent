"""Pedido repetido (clique duplo, rede caindo no 3G da obra) não cria reserva nem cobrança em dobro.

O cliente manda o cabeçalho Idempotency-Key; o mesmo pedido com a mesma chave devolve a
resposta guardada da primeira vez.
"""

from __future__ import annotations

from datetime import timedelta

from app.models import Booking, IdempotencyKey, LedgerEntry, Payout
from app.terms import TERM_VERSION

from .conftest import auth
from .helpers import approved_equipment


def _book(client, customer, eq_id, key=None, start="2027-03-10", end="2027-03-12"):
    headers = auth(customer)
    if key:
        headers["Idempotency-Key"] = key
    body = {"equipment_id": eq_id, "start_date": start, "end_date": end, "units": 1,
            "accept_terms": True, "term_version": TERM_VERSION}
    return client.post("/bookings", json=body, headers=headers)


def _count(db_sessionmaker, model) -> int:
    with db_sessionmaker() as s:
        return s.query(model).count()


def test_same_key_twice_creates_one_booking(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=3)
    first = _book(client, customer, eq["id"], key="reserva-abc-1")
    again = _book(client, customer, eq["id"], key="reserva-abc-1")
    assert first.status_code == 201, first.text
    assert again.status_code == 201
    assert again.json()["id"] == first.json()["id"]
    assert again.headers.get("Idempotent-Replayed") == "true"
    assert first.headers.get("Idempotent-Replayed") is None
    assert _count(db_sessionmaker, Booking) == 1


def test_without_key_each_request_is_new(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=3)
    assert _book(client, customer, eq["id"]).status_code == 201
    assert _book(client, customer, eq["id"]).status_code == 201
    assert _count(db_sessionmaker, Booking) == 2


def test_same_key_with_other_body_is_refused(client, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=3)
    assert _book(client, customer, eq["id"], key="k-1").status_code == 201
    r = _book(client, customer, eq["id"], key="k-1", end="2027-03-15")
    assert r.status_code == 422
    assert "outro pedido" in r.json()["detail"]


def test_keys_are_per_user(client, make_user, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=3)
    other = make_user("Outro Cliente")
    a = _book(client, customer, eq["id"], key="mesma")
    b = _book(client, other, eq["id"], key="mesma")
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] != b.json()["id"]


def test_failed_request_can_be_retried_with_the_same_key(client, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=1)
    bad = _book(client, customer, eq["id"], key="k-2", start="2027-02-01", end="2027-02-02")  # data passada
    assert bad.status_code == 422
    ok = _book(client, customer, eq["id"], key="k-2", start="2027-02-01", end="2027-02-02")
    assert ok.status_code == 422  # roda de novo (erro não fica guardado)
    assert ok.headers.get("Idempotent-Replayed") is None


def test_request_still_running_answers_409(client, db_sessionmaker, owner, admin, customer, clock):
    eq = approved_equipment(client, owner, admin, units=3)
    body = {"equipment_id": eq["id"], "start_date": "2027-03-10", "end_date": "2027-03-12", "units": 1,
            "accept_terms": True, "term_version": TERM_VERSION}
    from app import idempotency

    with db_sessionmaker() as s:
        s.add(IdempotencyKey(user_id=customer["_id"], key="k-3", scope="POST /bookings",
                             request_hash=idempotency.fingerprint("POST /bookings", body),
                             created_at=clock.now, expires_at=clock.now + timedelta(hours=24)))
        s.commit()
    r = _book(client, customer, eq["id"], key="k-3")
    assert r.status_code == 409
    assert "processando" in r.json()["detail"]


def test_claim_left_by_a_crash_says_to_check_before_retrying(client, db_sessionmaker, owner, admin, customer, clock):
    """Processo caiu no meio: a chave fica sem resposta. Depois de uns minutos, o aviso muda."""
    eq = approved_equipment(client, owner, admin, units=3)
    body = {"equipment_id": eq["id"], "start_date": "2027-03-10", "end_date": "2027-03-12", "units": 1,
            "accept_terms": True, "term_version": TERM_VERSION}
    from app import idempotency

    with db_sessionmaker() as s:
        s.add(IdempotencyKey(user_id=customer["_id"], key="k-4", scope="POST /bookings",
                             request_hash=idempotency.fingerprint("POST /bookings", body),
                             created_at=clock.now - timedelta(minutes=5), expires_at=clock.now + timedelta(hours=23)))
        s.commit()
    r = _book(client, customer, eq["id"], key="k-4")
    assert r.status_code == 409
    assert "Confira" in r.json()["detail"]
    assert _count(db_sessionmaker, Booking) == 0


def test_withdrawal_that_breaks_after_saving_is_not_repeated(client, db_sessionmaker, owner, admin, customer, clock, monkeypatch):
    """O saque ficou gravado e o envio do PIX quebrou: repetir com a mesma chave não cria outro saque."""
    from app.services import payouts

    from .test_withdrawals import concluded, set_pix

    eq = approved_equipment(client, owner, admin, units=1)
    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)

    class Broken:
        def transfer(self, **_):
            raise RuntimeError("resposta do banco veio quebrada")

    monkeypatch.setattr(payouts, "get_provider", lambda: Broken())
    headers = {**auth(owner), "Idempotency-Key": "saque-2"}
    first = client.post("/me/withdrawals", json={"amount_cents": 1000}, headers=headers)
    again = client.post("/me/withdrawals", json={"amount_cents": 1000}, headers=headers)
    assert first.status_code == 500
    assert again.status_code == 500
    assert again.headers.get("Idempotent-Replayed") == "true"
    assert "Confira" in again.json()["detail"]
    assert _count(db_sessionmaker, Payout) == 1


def test_key_too_long_is_refused(client, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=3)
    r = _book(client, customer, eq["id"], key="x" * 81)
    assert r.status_code == 422


def test_pay_twice_with_same_key_charges_once(client, db_sessionmaker, owner, admin, customer):
    eq = approved_equipment(client, owner, admin, units=1)
    booking = _book(client, customer, eq["id"]).json()
    headers = {**auth(customer), "Idempotency-Key": "pagar-1"}
    first = client.post(f"/bookings/{booking['id']}/pay", json={"method": "PIX"}, headers=headers)
    again = client.post(f"/bookings/{booking['id']}/pay", json={"method": "PIX"}, headers=headers)
    assert first.status_code == again.status_code == 200
    assert again.headers.get("Idempotent-Replayed") == "true"
    with db_sessionmaker() as s:
        charges = s.query(LedgerEntry).filter_by(booking_id=booking["id"], kind="CHARGE").count()
    assert charges == 1


def test_withdrawal_twice_with_same_key_pays_out_once(client, db_sessionmaker, owner, admin, customer, clock):
    from .test_withdrawals import concluded, set_pix

    eq = approved_equipment(client, owner, admin, units=1)
    concluded(client, clock, owner, customer, eq["id"])
    set_pix(client, owner)
    headers = {**auth(owner), "Idempotency-Key": "saque-1"}
    first = client.post("/me/withdrawals", json={"amount_cents": 1000}, headers=headers)
    again = client.post("/me/withdrawals", json={"amount_cents": 1000}, headers=headers)
    assert first.status_code == 201, first.text
    assert again.status_code == 201
    assert again.json()["id"] == first.json()["id"]
    assert _count(db_sessionmaker, Payout) == 1


def test_tick_sweeps_expired_keys(client, db_sessionmaker, owner, admin, customer, clock, monkeypatch):
    from app.config import settings

    eq = approved_equipment(client, owner, admin, units=3)
    assert _book(client, customer, eq["id"], key="velha").status_code == 201
    clock.now = clock.now + timedelta(hours=25)
    monkeypatch.setattr(settings, "cron_secret", "s3")
    r = client.post("/tasks/tick", headers={"Authorization": "Bearer s3"})
    assert r.status_code == 200, r.text
    assert r.json()["swept_idempotency_keys"] == 1
    assert _count(db_sessionmaker, IdempotencyKey) == 0


def test_fingerprint_is_keyed_so_a_card_number_cannot_be_brute_forced(monkeypatch):
    """O corpo do pagamento pode ter número de cartão: sem segredo, um SHA-256 dele seria reversível."""
    import hashlib
    import json

    from app import idempotency
    from app.config import settings

    payload = {"method": "CARTAO", "card_number": "4111111111111111"}
    plain = hashlib.sha256(json.dumps(["POST /bookings/1/pay", payload], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setattr(settings, "secret_key", "a" * 40)
    one = idempotency.fingerprint("POST /bookings/1/pay", payload)
    monkeypatch.setattr(settings, "secret_key", "b" * 40)
    other = idempotency.fingerprint("POST /bookings/1/pay", payload)
    assert one != plain
    assert one != other
