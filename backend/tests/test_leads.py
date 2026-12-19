import csv
import io

from sqlalchemy import func, select

from app import models
from app.config import settings

from .conftest import auth
from .helpers import CAMPINAS, CURITIBA, SP, approved_equipment, create_equipment, upload


def lead(**over) -> dict:
    data = {
        "kind": "LOCADOR", "name": "Terra Locações", "email": "contato@terra.com.br", "phone": "(11) 98765-4321",
        "city": "Campinas/SP", "machine": "2 retroescavadeiras", "message": "", "source": "anuncie", "consent": True,
    }
    data.update(over)
    return data


def test_owner_lead_is_saved_and_admin_is_notified(client, db, outbox, monkeypatch):
    monkeypatch.setattr(settings, "admin_email", "admin@ironrent.com.br")
    r = client.post("/leads", json=lead())
    assert r.status_code == 201, r.text
    row = db.scalar(select(models.Lead))
    assert row.kind == "LOCADOR" and row.status == "NOVO" and row.phone == "+5511987654321"
    assert row.consent_at is not None and row.source == "anuncie"
    assert [m.to for m in outbox] == ["admin@ironrent.com.br"]
    assert "Terra Locações" in outbox[0].text


def test_consent_is_required(client, db):
    r = client.post("/leads", json=lead(consent=False))
    assert r.status_code == 422
    assert "autorizar o contato" in r.text
    assert db.scalar(select(func.count()).select_from(models.Lead)) == 0


def test_honeypot_pretends_success_without_saving(client, db, outbox, monkeypatch):
    monkeypatch.setattr(settings, "admin_email", "admin@ironrent.com.br")
    r = client.post("/leads", json=lead(website="http://spam.example"))
    assert r.status_code == 201
    assert db.scalar(select(func.count()).select_from(models.Lead)) == 0
    assert outbox == []


def test_alert_needs_machine_and_place(client):
    assert client.post("/leads", json=lead(kind="ALERTA", machine="", lat=SP[0], lon=SP[1])).status_code == 422
    assert client.post("/leads", json=lead(kind="ALERTA", machine="rolo compactador")).status_code == 422
    assert client.post("/leads", json=lead(kind="ALERTA", machine="rolo", lat=SP[0])).status_code == 422
    ok = client.post("/leads", json=lead(kind="ALERTA", machine="rolo compactador", lat=SP[0], lon=SP[1]))
    assert ok.status_code == 201


def test_contact_needs_message_and_limits_size(client):
    assert client.post("/leads", json=lead(kind="CONTATO", message="")).status_code == 422
    assert client.post("/leads", json=lead(kind="CONTATO", message="x" * 2001)).status_code == 422
    assert client.post("/leads", json=lead(name="x" * 121)).status_code == 422
    assert client.post("/leads", json=lead(phone="123")).status_code == 422
    assert client.post("/leads", json=lead(kind="CONTATO", message="Quero saber do seguro.")).status_code == 201


def test_leads_are_rate_limited_per_ip(client):
    limit = settings.rate_limits["lead"][0]
    for _ in range(limit):
        assert client.post("/leads", json=lead()).status_code == 201
    assert client.post("/leads", json=lead()).status_code == 429


def test_admin_lists_filters_and_updates(client, admin, customer):
    client.post("/leads", json=lead())
    client.post("/leads", json=lead(kind="CONTATO", message="Oi", name="Fulano"))
    assert client.get("/admin/leads", headers=auth(customer)).status_code == 403
    all_ = client.get("/admin/leads", headers=auth(admin)).json()
    assert [x["kind"] for x in all_] == ["CONTATO", "LOCADOR"]  # mais novo primeiro
    only = client.get("/admin/leads?kind=LOCADOR", headers=auth(admin)).json()
    assert len(only) == 1
    lid = only[0]["id"]
    r = client.patch(f"/admin/leads/{lid}", headers=auth(admin), json={"status": "EM_CONTATO"})
    assert r.status_code == 200 and r.json()["status"] == "EM_CONTATO"
    assert len(client.get("/admin/leads?status=NOVO", headers=auth(admin)).json()) == 1
    assert client.patch(f"/admin/leads/{lid}", headers=auth(admin), json={"status": "QUALQUER"}).status_code == 422
    assert client.patch("/admin/leads/999", headers=auth(admin), json={"status": "NOVO"}).status_code == 404


def test_csv_export_escapes_formulas(client, admin, customer):
    client.post("/leads", json=lead(name="=HYPERLINK(\"http://x\")", machine="+cmd", message="@soma"))
    assert client.get("/admin/leads.csv", headers=auth(customer)).status_code == 403
    r = client.get("/admin/leads.csv", headers=auth(admin))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    header, row = rows[0], rows[1]
    assert header[:4] == ["Data", "Tipo", "Situação", "Nome"]
    values = dict(zip(header, row))
    assert values["Nome"] == "'=HYPERLINK(\"http://x\")"
    assert values["Máquina"] == "'+cmd"
    assert values["Telefone"] == "'+5511987654321"  # telefone também começa com +


def _alert(client, machine: str, where: tuple[float, float], email: str, outbox=None) -> None:
    r = client.post("/leads", json=lead(kind="ALERTA", machine=machine, lat=where[0], lon=where[1], email=email, source="busca"))
    assert r.status_code == 201, r.text
    if outbox is not None:  # confirma pelo link do e-mail
        token = _confirm_link_token(outbox, "/confirmar-alerta?token=")
        assert client.post("/leads/confirm", json={"token": token}).status_code == 204
        outbox.clear()


def test_approval_notifies_matching_alerts_once(client, owner, admin, outbox, db):
    _alert(client, "rolo compactador", CAMPINAS, "perto@teste.dev", outbox)  # ~85 km de SP
    _alert(client, "Rolo Compactador", CURITIBA, "longe@teste.dev", outbox)  # ~340 km
    _alert(client, "guindaste", SP, "outra@teste.dev", outbox)
    approved_equipment(client, owner, admin, name="Rolo compactador liso 11 t", category="Rolo", lat=SP[0], lon=SP[1])
    notified = sorted(m.to for m in outbox if "disponível" in m.subject)
    assert notified == ["perto@teste.dev"]
    assert "/equipment/" in next(m.text for m in outbox if m.to == "perto@teste.dev")

    # um segundo rolo aprovado não avisa de novo a mesma pessoa
    outbox.clear()
    approved_equipment(client, owner, admin, name="Rolo compactador pé de carneiro", category="Rolo", lat=SP[0], lon=SP[1])
    assert [m.to for m in outbox if "disponível" in m.subject] == []
    row = db.scalar(select(models.Lead).where(models.Lead.email == "perto@teste.dev"))
    assert row.notified_at is not None and row.notified_equipment_id is not None


def test_approval_accent_insensitive_match(client, owner, admin, outbox):
    _alert(client, "maquina de solda", SP, "solda@teste.dev", outbox)
    eq = create_equipment(client, owner, name="Máquina de solda 400 A", category="Solda")
    upload(client, owner, eq["id"])
    assert client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin)).status_code == 200
    assert [m.to for m in outbox if "disponível" in m.subject] == ["solda@teste.dev"]


def _confirm_link_token(outbox, path: str) -> str:
    msg = next(m for m in outbox if path in m.text)
    return msg.text.split(path, 1)[1].split()[0]


def test_alert_requires_email_confirmation_without_user_text(client, owner, admin, outbox):
    r = client.post("/leads", json=lead(kind="ALERTA", name="Visite http://golpe.example", machine="rolo GANHE DINHEIRO",
                                        city="http://golpe.example", lat=SP[0], lon=SP[1], email="vitima@teste.dev"))
    assert r.status_code == 201
    confirm = [m for m in outbox if m.to == "vitima@teste.dev"]
    assert len(confirm) == 1 and "Confirme" in confirm[0].subject
    # nada digitado no formulário vai para um e-mail ainda não confirmado
    for text in ("golpe", "GANHE", "rolo"):
        assert text not in confirm[0].text and text not in confirm[0].subject

    outbox.clear()
    approved_equipment(client, owner, admin, name="Rolo compactador", category="Rolo", lat=SP[0], lon=SP[1])
    assert [m.to for m in outbox if "disponível" in m.subject] == []  # sem confirmação, sem aviso


def test_confirmed_alert_is_notified_and_can_unsubscribe(client, owner, admin, outbox, db):
    client.post("/leads", json=lead(kind="ALERTA", machine="guindaste", lat=SP[0], lon=SP[1], email="g@teste.dev"))
    token = _confirm_link_token(outbox, "/confirmar-alerta?token=")
    assert client.post("/leads/confirm", json={"token": token}).status_code == 204
    assert client.post("/leads/confirm", json={"token": token + "x"}).status_code == 400
    outbox.clear()
    approved_equipment(client, owner, admin, name="Guindaste 30 t", category="Guindaste", lat=SP[0], lon=SP[1])
    notice = next(m for m in outbox if "disponível" in m.subject)
    assert "/cancelar-alerta?token=" in notice.text

    # cancelar: não avisa mais
    client.post("/leads", json=lead(kind="ALERTA", machine="betoneira", lat=SP[0], lon=SP[1], email="b@teste.dev"))
    btoken = _confirm_link_token(outbox, "/confirmar-alerta?token=")
    client.post("/leads/confirm", json={"token": btoken})
    assert client.post("/leads/unsubscribe", json={"token": btoken}).status_code == 204
    outbox.clear()
    approved_equipment(client, owner, admin, name="Betoneira 400 L", category="Betoneira", lat=SP[0], lon=SP[1])
    assert [m for m in outbox if "disponível" in m.subject] == []
    row = db.scalar(select(models.Lead).where(models.Lead.email == "b@teste.dev"))
    assert row.status == "DESCARTADO"


def test_confirm_tokens_are_not_interchangeable(client, outbox):
    client.post("/leads", json=lead(kind="ALERTA", machine="trator", lat=SP[0], lon=SP[1], email="t@teste.dev"))
    token = _confirm_link_token(outbox, "/confirmar-alerta?token=")
    lead_id, sig = token.split(".", 1)
    forged = f"{int(lead_id) + 1}.{sig}"
    assert client.post("/leads/confirm", json={"token": forged}).status_code == 400
    assert client.post("/leads/confirm", json={"token": "abc"}).status_code == 400
