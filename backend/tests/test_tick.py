"""Tarefa periódica (agendamento da Vercel a cada 15 min) e a API montada sob /api."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app import models
from app.config import settings

from .conftest import auth
from .test_async_payments import FakeGateway, eq, gateway, pending_booking  # noqa: F401  (fixtures)

SECRET = "c" * 32


@pytest.fixture
def cron(monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", SECRET)
    return {"Authorization": f"Bearer {SECRET}"}


def test_tick_needs_the_secret(client, cron, monkeypatch):
    assert client.post("/tasks/tick").status_code == 401
    assert client.post("/tasks/tick", headers={"Authorization": "Bearer errado"}).status_code == 401
    assert client.get("/tasks/tick", headers=cron).status_code == 200  # o agendamento da Vercel chama com GET
    monkeypatch.setattr(settings, "cron_secret", "")
    assert client.post("/tasks/tick", headers={"Authorization": "Bearer "}).status_code == 401  # sem segredo, nunca abre


def test_tick_expires_holds_and_cancels_their_charges(client, cron, clock, gateway: FakeGateway, customer, eq):  # noqa: F811
    b = pending_booking(client, customer, eq["id"])
    clock.now = clock.now + timedelta(hours=2)
    r = client.post("/tasks/tick", headers=cron)
    assert r.status_code == 200 and r.json()["expired_holds"] == 1
    assert gateway.cancelled == [gateway.charge_for(f"booking:{b['id']}")]
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "EXPIRADA"


def test_tick_survives_a_gateway_that_fails_to_cancel(client, cron, clock, gateway: FakeGateway, customer, eq, monkeypatch):  # noqa: F811
    b = pending_booking(client, customer, eq["id"])

    def down(_id):
        raise RuntimeError("Asaas fora do ar")

    monkeypatch.setattr(gateway, "cancel_charge", down)
    clock.now = clock.now + timedelta(hours=2)
    assert client.post("/tasks/tick", headers=cron).json()["expired_holds"] == 1  # vence mesmo assim
    assert client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["status"] == "EXPIRADA"


def test_tick_sweeps_old_attempts(client, cron, db_sessionmaker, clock):
    from app.ratelimit import hit

    with db_sessionmaker() as s:
        hit(s, "login:velho", 5, 60, clock.now - timedelta(hours=1))
    assert client.post("/tasks/tick", headers=cron).json()["swept_attempts"] == 1
    with db_sessionmaker() as s:
        assert s.query(models.RateHit).count() == 0


def test_api_can_live_under_a_prefix(db_sessionmaker, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from app import deps
    from app.main import create_app

    monkeypatch.setattr(settings, "api_prefix", "/api")
    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    app = create_app(create_tables=False, warm_up_models=False)

    def _get_db():
        with db_sessionmaker() as s:
            yield s

    app.dependency_overrides[deps.get_db] = _get_db
    with TestClient(app) as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/health").status_code == 404
        (tmp_path / "media").mkdir(exist_ok=True)
        (tmp_path / "media" / "a.jpg").write_bytes(b"x")
        assert c.get("/api/media/a.jpg").status_code == 200


def test_tick_removes_direct_uploads_nobody_claimed(client, cron, clock):
    """Envio direto ao Blob que não virou anexo (aba fechada, abuso) não fica guardado para sempre."""
    import os

    from app.storage import get_storage

    storage = get_storage()
    storage.put("incoming/7/velho.mp4", b"x", private=True, content_type="video/mp4")
    storage.put("incoming/7/novo.mp4", b"x", private=True, content_type="video/mp4")
    root = settings.private_media_dir
    for name, age in (("velho.mp4", timedelta(hours=2)), ("novo.mp4", timedelta(minutes=10))):
        t = (clock.now - age).timestamp()
        os.utime(root / "incoming" / "7" / name, (t, t))
    r = client.post("/tasks/tick", headers=cron)
    assert r.status_code == 200 and r.json()["swept_uploads"] == 1
    assert storage.get("incoming/7/velho.mp4", private=True) is None
    assert storage.get("incoming/7/novo.mp4", private=True) == b"x"
