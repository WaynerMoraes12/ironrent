"""Limites de requisição: login/cadastro por IP, envios e reservas por usuário; banco ocupado vira 503."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.config import settings

from .conftest import auth
from .helpers import create_equipment


def test_login_attempts_are_limited_per_ip(client):
    limit = settings.rate_limits["login"][0]
    body = {"email": "ninguem@teste.dev", "password": "errada-123456"}
    codes = [client.post("/auth/login", json=body).status_code for _ in range(limit + 1)]
    assert codes[:limit] == [401] * limit
    assert codes[-1] == 429


def test_rate_limited_answer_says_when_to_retry(client):
    limit = settings.rate_limits["register"][0]
    for i in range(limit):
        client.post("/auth/register", json={"email": f"r{i}@teste.dev", "name": "R", "password": "senha-forte-123"})
    r = client.post("/auth/register", json={"email": "extra@teste.dev", "name": "R", "password": "senha-forte-123"})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert "tente de novo" in r.json()["detail"].lower()


def test_uploads_are_limited_per_user(client, owner, make_user, monkeypatch):
    monkeypatch.setitem(settings.rate_limits, "upload", (2, 60))
    eq = create_equipment(client, owner)

    def send(user):
        return client.post(
            f"/equipments/{eq['id']}/media", data={"kind": "DOCUMENTO"},
            files={"file": ("nf.pdf", b"%PDF-1.4 teste", "application/pdf")}, headers=auth(user),
        )

    assert [send(owner).status_code for _ in range(3)] == [201, 201, 429]
    other = make_user("Outro locador")
    assert send(other).status_code != 429  # o limite é de cada usuário


def test_busy_database_answers_503(client, customer, monkeypatch):
    from app.services import booking as svc

    def locked(*a, **k):
        raise OperationalError("INSERT ...", {}, Exception("database is locked"))

    monkeypatch.setattr(svc, "create", locked)
    r = client.post("/bookings", json={}, headers=auth(customer))
    assert r.status_code in (422, 503)  # corpo inválido pode parar antes; com corpo válido:
    from .booking_helpers import book

    r = book(client, customer, 1)
    assert r.status_code == 503
    assert "tente de novo" in r.json()["detail"].lower()


def test_hammering_one_email_does_not_lock_out_other_accounts(client, make_user):
    limit = settings.rate_limits["login"][0]
    for _ in range(limit + 1):
        client.post("/auth/login", json={"email": "alvo@teste.dev", "password": "errada-123456"})
    # mesmo IP (ex.: atrás de um proxy), outra conta: ainda pode tentar
    r = client.post("/auth/login", json={"email": "outra@teste.dev", "password": "errada-123456"})
    assert r.status_code == 401


T0 = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)


def test_limit_holds_across_instances(db_sessionmaker):
    """Duas instâncias da API (duas sessões no mesmo banco) somam as tentativas."""
    from app.ratelimit import hit

    with db_sessionmaker() as a, db_sessionmaker() as b:
        assert [hit(a, "login:x", 3, 60, T0), hit(b, "login:x", 3, 60, T0), hit(a, "login:x", 3, 60, T0)] == [0, 0, 0]
        assert hit(b, "login:x", 3, 60, T0 + timedelta(seconds=10)) == pytest.approx(50)
        assert hit(b, "login:y", 3, 60, T0) == 0  # outra chave, outra conta
        assert hit(a, "login:x", 3, 60, T0 + timedelta(seconds=61)) == 0  # a janela andou


def test_expired_attempts_are_swept(db_sessionmaker):
    from app.models import RateHit
    from app.ratelimit import hit, sweep

    with db_sessionmaker() as s:
        for i in range(50):
            hit(s, f"login:{i}", 5, 60, T0)
        hit(s, "lead:z", 5, 3600, T0)
        assert sweep(s, T0 + timedelta(seconds=61)) == 50
        assert s.scalar(select(func.count(RateHit.id))) == 1


def test_attempts_store_no_ip_or_email(client, db_sessionmaker):
    from app.models import RateHit

    client.post("/auth/login", json={"email": "segredo@teste.dev", "password": "errada-123456"})
    with db_sessionmaker() as s:
        keys = list(s.scalars(select(RateHit.key)))
    assert keys and all("segredo" not in k and "testclient" not in k and ":" not in k for k in keys)
