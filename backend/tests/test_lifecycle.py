import pytest
from sqlalchemy import func, select

from app import models

from .booking_helpers import balance, book, paid_booking
from .conftest import auth
from .helpers import approved_equipment


@pytest.fixture
def eq(client, owner, admin):
    # R$ 200 mil → MEDIO 18,5%; diária R$ 1.000; 2 unidades
    return approved_equipment(client, owner, admin, units=2, declared_value_cents=20_000_000, daily_rate_cents=100_000)


def _small_jpeg() -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (120, 90, 60)).save(buf, "JPEG")
    return buf.getvalue()


_JPEG = _small_jpeg()


def post(client, user, url, **kw):
    return client.post(url, headers=auth(user), **kw)


def started(client, clock, owner, customer, eq, units=1):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12", units=units)
    clock.set("2027-03-10T12:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/start")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "EM_ANDAMENTO"
    return r.json()


def ledger_sum(db, booking_id):
    return db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(models.LedgerEntry.booking_id == booking_id))


def test_start_before_start_date_conflict(client, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    assert post(client, owner, f"/bookings/{b['id']}/start").status_code == 409


def test_start_only_by_owner(client, clock, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    assert post(client, customer, f"/bookings/{b['id']}/start").status_code == 403


def test_start_requires_payment(client, clock, owner, customer, eq):
    b = book(client, customer, eq["id"]).json()
    assert post(client, owner, f"/bookings/{b['id']}/start").status_code == 409


def test_happy_path_concludes_and_releases_payout(client, db, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T20:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-12"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "CONCLUIDA"
    assert body["extra_days"] == 0
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": b["payout_cents"]}
    assert ledger_sum(db, b["id"]) == 0


def test_damage_validation(client, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq, units=1)
    url = f"/bookings/{b['id']}/return"
    assert post(client, owner, url, json={"items": [{"unit_index": 0, "pct_bps": 10001, "description": "x"}]}).status_code == 422
    assert post(client, owner, url, json={"items": [{"unit_index": 0, "pct_bps": -1, "description": "x"}]}).status_code == 422
    assert post(client, owner, url, json={"items": [{"unit_index": 1, "pct_bps": 100, "description": "x"}]}).status_code == 422
    dup = [{"unit_index": 0, "pct_bps": 100, "description": "a"}, {"unit_index": 0, "pct_bps": 200, "description": "b"}]
    assert post(client, owner, url, json={"items": dup}).status_code == 422
    assert post(client, customer, url, json={"items": []}).status_code == 403
    assert post(client, owner, url, json={"items": [], "returned_date": "2027-03-20"}).status_code == 422  # futuro


def test_damage_two_units_amount(client, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq, units=2)
    clock.set("2027-03-12T18:00:00")  # devolve no último dia (sem reembolso de dias não usados)
    items = [
        {"unit_index": 0, "pct_bps": 2500, "description": "Braço amassado"},
        {"unit_index": 1, "pct_bps": 1000, "description": "Vidro trincado"},
    ]
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": items, "returned_date": "2027-03-12"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "DEVOLVIDA"
    assert body["damage_status"] == "PENDENTE"
    assert body["damage_amount_cents"] == 7_000_000  # 25% + 10% de R$ 200 mil
    assert [d["pct_bps"] for d in body["damage_items"]] == [2500, 1000]
    assert balance(client, owner)["pending_cents"] == b["payout_cents"]  # repasse segue retido


def test_accept_damage_ledger(client, db, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T18:00:00")  # devolve no último dia (sem reembolso de dias não usados)
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    assert post(client, owner, f"/bookings/{b['id']}/damage/accept").status_code == 403
    r = post(client, customer, f"/bookings/{b['id']}/damage/accept")
    assert r.status_code == 200
    assert r.json()["status"] == "CONCLUIDA"
    assert r.json()["damage_status"] == "ACEITO"
    # dano (5% de R$ 200 mil = R$ 10 mil) vai inteiro ao locador, sem taxa
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": b["payout_cents"] + 1_000_000}
    assert ledger_sum(db, b["id"]) == 0
    platform = db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(
        models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.user_id.is_(None)))
    assert platform == b["fee_cents"]


def test_contest_and_admin_resolves(client, clock, owner, customer, admin, eq):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T18:00:00")  # devolve no último dia (sem reembolso de dias não usados)
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 4000, "description": "Motor"}]})
    r = post(client, customer, f"/bookings/{b['id']}/damage/contest", json={"reason": "O motor já tinha esse problema"})
    assert r.json()["status"] == "EM_DISPUTA"
    disputes = client.get("/admin/disputes", headers=auth(admin)).json()
    assert [d["id"] for d in disputes] == [b["id"]]
    assert client.get("/admin/disputes", headers=auth(customer)).status_code == 403
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve", json={"items": [{"unit_index": 0, "pct_bps": 1000}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "CONCLUIDA"
    assert body["damage_status"] == "DECIDIDO"
    assert body["damage_amount_cents"] == 2_000_000
    assert balance(client, owner)["available_cents"] == b["payout_cents"] + 2_000_000


def test_late_return_charges_extra_days(client, db, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-14T15:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-14"})
    body = r.json()
    assert body["extra_days"] == 2
    assert body["extra_subtotal_cents"] == 200_000
    extra_fee = (200_000 * 1850 + 5000) // 10000
    # o cliente tem 72 h para contestar as diárias extras; até lá o repasse fica retido
    assert balance(client, owner) == {"pending_cents": b["payout_cents"] + 200_000 - extra_fee, "available_cents": 0}
    clock.set("2027-03-17T16:00:00")
    assert balance(client, owner)["available_cents"] == b["payout_cents"] + 200_000 - extra_fee
    assert ledger_sum(db, b["id"]) == 0


def test_running_late_blocks_new_booking(client, clock, owner, customer, make_user, admin):
    one = approved_equipment(client, owner, admin, units=1)
    b = paid_booking(client, customer, one["id"], start="2027-03-10", end="2027-03-12")
    clock.set("2027-03-10T12:00:00")
    post(client, owner, f"/bookings/{b['id']}/start")
    clock.set("2027-03-13T12:00:00")  # devolução não registrada
    other = make_user("Próximo cliente")
    assert book(client, other, one["id"], start="2027-03-13", end="2027-03-14").status_code == 409


def test_no_show(client, db, clock, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"], start="2027-03-10", end="2027-03-12", units=2)
    clock.set("2027-03-10T20:00:00")
    assert post(client, owner, f"/bookings/{b['id']}/no-show").status_code == 409  # antes de 24 h
    clock.set("2027-03-11T04:00:00")  # 01:00 BRT do dia 11 = 25 h após o início do dia 10
    r = post(client, owner, f"/bookings/{b['id']}/no-show")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CANCELADA"
    assert r.json()["cancelled_by"] == "NO_SHOW"
    first_day = 100_000 * 2
    first_fee = (first_day * 1850 + 5000) // 10000
    refund = db.scalar(select(func.sum(models.LedgerEntry.amount_cents)).where(
        models.LedgerEntry.booking_id == b["id"], models.LedgerEntry.kind == "REFUND"))
    assert refund == b["subtotal_cents"] - first_day
    assert balance(client, owner) == {"pending_cents": first_day - first_fee, "available_cents": 0}  # prazo de contestação
    clock.set("2027-03-14T05:00:00")
    assert balance(client, owner) == {"pending_cents": 0, "available_cents": first_day - first_fee}
    assert ledger_sum(db, b["id"]) == 0


def test_customer_reports_return_opens_dispute(client, clock, owner, customer, admin, eq):
    b = started(client, clock, owner, customer, eq)
    assert post(client, customer, f"/bookings/{b['id']}/report-return", json={"reason": "Devolvi dia 12"}).status_code == 409
    clock.set("2027-03-13T12:00:00")
    r = post(client, customer, f"/bookings/{b['id']}/report-return", json={"reason": "Devolvi dia 12"})
    assert r.json()["status"] == "EM_DISPUTA"
    r = post(client, admin, f"/admin/bookings/{b['id']}/resolve", json={"items": [], "returned_date": "2027-03-12"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CONCLUIDA"
    assert r.json()["extra_days"] == 0


def test_damage_photo_upload(client, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    r = client.post(
        f"/bookings/{b['id']}/damage-photos", data={"unit_index": "0"},
        files={"file": ("risco.jpg", _JPEG, "image/jpeg")}, headers=auth(owner),
    )
    assert r.status_code == 201, r.text
    detail = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert detail["damage_items"][0]["photo_url"].startswith("/media/")


class _DecliningProvider:
    from app.payments.provider import Charge as _C
    from app.payments.provider import PaymentResult as _R
    from app.payments.provider import Transfer as _T

    is_async = False

    def create_charge(self, **kw):
        return self._C("", "RECUSADA", message="Cobrança recusada (simulação).")

    def cancel_charge(self, charge_id):
        return None

    def refund(self, payment_id, amount_cents):
        return self._R(True, "r", "ok")

    def transfer(self, **kw):
        return self._T("t", "CONCLUIDO")


def test_declined_damage_charge_keeps_state(client, db, clock, owner, customer, eq, monkeypatch):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T18:00:00")  # devolve no último dia (sem reembolso de dias não usados)
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    import app.services.booking as svc

    monkeypatch.setattr(svc, "get_provider", lambda: _DecliningProvider())
    r = post(client, customer, f"/bookings/{b['id']}/damage/accept")
    assert r.status_code == 402
    detail = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert detail["status"] == "DEVOLVIDA" and detail["damage_status"] == "PENDENTE"
    assert balance(client, owner) == {"pending_cents": b["payout_cents"], "available_cents": 0}


def test_declined_extra_days_charge_keeps_state(client, clock, owner, customer, eq, monkeypatch):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-14T15:00:00")
    import app.services.booking as svc

    monkeypatch.setattr(svc, "get_provider", lambda: _DecliningProvider())
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-14"})
    assert r.status_code == 402
    assert client.get(f"/bookings/{b['id']}", headers=auth(owner)).json()["status"] == "EM_ANDAMENTO"


def _photo(client, owner, booking_id, unit="0"):
    return client.post(
        f"/bookings/{booking_id}/damage-photos", data={"unit_index": unit},
        files={"file": ("risco.jpg", _JPEG, "image/jpeg")}, headers=auth(owner),
    )


def test_damage_photo_frozen_after_contest_and_not_overwritten(client, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    assert _photo(client, owner, b["id"]).status_code == 201
    assert _photo(client, owner, b["id"]).status_code == 409  # não sobrescreve evidência
    post(client, customer, f"/bookings/{b['id']}/damage/contest", json={"reason": "Discordo"})
    assert _photo(client, owner, b["id"]).status_code == 409  # congelado na disputa
