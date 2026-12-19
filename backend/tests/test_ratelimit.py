"""Limites de requisição: login/cadastro por IP, envios e reservas por usuário; banco ocupado vira 503."""

from __future__ import annotations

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


def test_limiter_forgets_keys_whose_window_has_passed():
    from app.ratelimit import RateLimiter

    now = [0.0]
    lim = RateLimiter(clock=lambda: now[0], sweep_every=100)
    for i in range(1000):
        lim.hit(f"login:{i}", 5, 60)
    now[0] = 61.0
    for _ in range(100):
        lim.hit("login:novo", 500, 60)
    assert lim.size() <= 1


def test_login_key_does_not_store_the_typed_email(client):
    from app.ratelimit import limiter

    client.post("/auth/login", json={"email": "segredo@teste.dev", "password": "errada-123456"})
    assert all("segredo" not in k for k in limiter.keys())
