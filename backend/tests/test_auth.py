def test_register_returns_token_and_user(client):
    r = client.post("/auth/register", json={"email": "ana@obra.dev", "name": "Ana", "password": "12345678"})
    assert r.status_code == 201
    body = r.json()
    assert body["token"]
    assert body["user"]["email"] == "ana@obra.dev"
    assert body["user"]["is_admin"] is False
    assert "password_hash" not in body["user"]


def test_register_duplicate_email_conflict(client):
    payload = {"email": "ana@obra.dev", "name": "Ana", "password": "12345678"}
    assert client.post("/auth/register", json=payload).status_code == 201
    payload["email"] = "ANA@obra.dev"
    assert client.post("/auth/register", json=payload).status_code == 409


def test_register_short_password_rejected(client):
    r = client.post("/auth/register", json={"email": "a@b.dev", "name": "A", "password": "1234567"})
    assert r.status_code == 422


def test_login_wrong_password_unauthorized(client):
    client.post("/auth/register", json={"email": "ana@obra.dev", "name": "Ana", "password": "12345678"})
    r = client.post("/auth/login", json={"email": "ana@obra.dev", "password": "errada123"})
    assert r.status_code == 401


def test_me_requires_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer lixo"}).status_code == 401


def test_me_returns_current_user(client, customer):
    r = client.get("/auth/me", headers={"Authorization": customer["Authorization"]})
    assert r.status_code == 200
    assert r.json()["email"] == customer["_email"]
