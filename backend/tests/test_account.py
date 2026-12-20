from datetime import timedelta

from sqlalchemy import select

from app import models

from .conftest import auth


def test_profile_starts_empty_and_updates(client, customer):
    me = client.get("/me", headers=auth(customer)).json()
    assert me["phone"] is None and me["cpf_cnpj"] is None and me["pix_key"] is None
    r = client.patch(
        "/me",
        headers=auth(customer),
        json={"name": "Construtora Alicerce", "phone": "(11) 98765-4321", "cpf_cnpj": "11.222.333/0001-81",
              "pix_key": "11.222.333/0001-81", "pix_key_type": "CNPJ", "current_password": "senha-forte"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "Construtora Alicerce"
    assert body["phone"] == "+5511987654321"
    assert body["cpf_cnpj"] == "11222333000181"
    assert body["pix_key"] == "11222333000181" and body["pix_key_type"] == "CNPJ"
    assert client.get("/auth/me", headers=auth(customer)).json()["cpf_cnpj"] == "11222333000181"


def test_profile_rejects_invalid_documents(client, customer):
    r = client.patch("/me", headers=auth(customer), json={"cpf_cnpj": "529.982.247-24"})
    assert r.status_code == 422
    assert "CPF ou CNPJ" in r.text
    r = client.patch("/me", headers=auth(customer), json={"pix_key": "nao-e-email", "pix_key_type": "EMAIL"})
    assert r.status_code == 422
    r = client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725"})
    assert r.status_code == 422  # chave sem tipo


def test_profile_can_clear_pix(client, customer):
    client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725", "pix_key_type": "CPF", "current_password": "senha-forte"})
    r = client.patch("/me", headers=auth(customer), json={"pix_key": None, "pix_key_type": None, "current_password": "senha-forte"})
    assert r.status_code == 200 and r.json()["pix_key"] is None


def test_forgot_unknown_email_sends_nothing(client, outbox):
    r = client.post("/auth/forgot", json={"email": "ninguem@teste.dev"})
    assert r.status_code == 204
    assert outbox == []


def _reset_link_token(outbox) -> str:
    assert len(outbox) == 1
    text = outbox[0].text
    marker = "/redefinir-senha?token="
    assert marker in text
    return text.split(marker, 1)[1].split()[0]


def test_reset_password_flow(client, customer, outbox, db):
    assert client.post("/auth/forgot", json={"email": customer["_email"].upper()}).status_code == 204
    token = _reset_link_token(outbox)
    assert outbox[0].to == customer["_email"]

    # guardado só como hash
    row = db.scalar(select(models.PasswordReset))
    assert row is not None and token not in row.token_hash

    r = client.post("/auth/reset", json={"token": token, "password": "nova-senha-123"})
    assert r.status_code == 204, r.text
    assert client.post("/auth/login", json={"email": customer["_email"], "password": "senha-forte"}).status_code == 401
    assert client.post("/auth/login", json={"email": customer["_email"], "password": "nova-senha-123"}).status_code == 200

    # uso único
    again = client.post("/auth/reset", json={"token": token, "password": "outra-senha-123"})
    assert again.status_code == 400
    assert "Peça um novo" in again.json()["detail"]


def test_reset_logs_out_old_sessions(client, customer, outbox, clock):
    client.post("/auth/forgot", json={"email": customer["_email"]})
    token = _reset_link_token(outbox)
    clock.now += timedelta(seconds=5)
    assert client.post("/auth/reset", json={"token": token, "password": "nova-senha-123"}).status_code == 204
    assert client.get("/auth/me", headers=auth(customer)).status_code == 401


def test_reset_token_expires_in_one_hour(client, customer, outbox, clock):
    client.post("/auth/forgot", json={"email": customer["_email"]})
    token = _reset_link_token(outbox)
    clock.now += timedelta(hours=1, seconds=1)
    assert client.post("/auth/reset", json={"token": token, "password": "nova-senha-123"}).status_code == 400


def test_reset_rejects_garbage_and_short_password(client):
    assert client.post("/auth/reset", json={"token": "x" * 43, "password": "nova-senha-123"}).status_code == 400
    assert client.post("/auth/reset", json={"token": "x" * 43, "password": "curta"}).status_code == 422


def test_new_forgot_invalidates_previous_link(client, customer, outbox):
    client.post("/auth/forgot", json={"email": customer["_email"]})
    first = _reset_link_token(outbox)
    outbox.clear()
    client.post("/auth/forgot", json={"email": customer["_email"]})
    second = _reset_link_token(outbox)
    assert client.post("/auth/reset", json={"token": first, "password": "nova-senha-123"}).status_code == 400
    assert client.post("/auth/reset", json={"token": second, "password": "nova-senha-123"}).status_code == 204


def test_mail_failure_does_not_break_forgot(client, customer, monkeypatch):
    from app import mail

    class Broken:
        def send(self, message):
            raise RuntimeError("provedor fora do ar")

    monkeypatch.setattr(mail, "get_mailer", lambda: Broken())
    assert client.post("/auth/forgot", json={"email": customer["_email"]}).status_code == 204


def test_pix_key_change_needs_the_current_password(client, customer):
    """Quem pegou só o token (sessão aberta, aparelho perdido) não desvia os saques para outra chave."""
    r = client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725", "pix_key_type": "CPF"})
    assert r.status_code == 403
    r = client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725", "pix_key_type": "CPF", "current_password": "errada"})
    assert r.status_code == 403
    assert client.get("/me", headers=auth(customer)).json()["pix_key"] is None
    r = client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725", "pix_key_type": "CPF", "current_password": "senha-forte"})
    assert r.status_code == 200 and r.json()["pix_key"] == "52998224725"


def test_pix_key_change_is_told_by_email(client, customer, outbox):
    client.patch("/me", headers=auth(customer), json={"pix_key": "52998224725", "pix_key_type": "CPF", "current_password": "senha-forte"})
    sent = [m for m in outbox if m.to == customer["_email"]]
    assert sent and "PIX" in sent[-1].subject
    assert "******8224725" not in sent[-1].text and "4725" in sent[-1].text  # mostra só o final da chave
    client.patch("/me", headers=auth(customer), json={"phone": "(11) 98765-4321"})
    assert len([m for m in outbox if m.to == customer["_email"]]) == len(sent)  # outros campos não avisam
