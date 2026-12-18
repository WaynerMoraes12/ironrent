import pytest

from .conftest import auth
from .helpers import create_equipment, equipment_payload, upload


@pytest.mark.parametrize(
    "value, size, bps",
    [(15_000_000, "PEQUENO", 1600), (15_000_001, "MEDIO", 1850), (60_000_000, "MEDIO", 1850), (90_000_000, "GRANDE", 2100)],
)
def test_create_classifies_size_and_fee(client, owner, value, size, bps):
    eq = create_equipment(client, owner, declared_value_cents=value)
    assert eq["status"] == "EM_ANALISE"
    assert eq["size_class"] == size
    assert eq["fee_bps"] == bps
    assert len(eq["verification_code"]) == 6


def test_create_requires_login(client):
    assert client.post("/equipments", json=equipment_payload()).status_code == 401


@pytest.mark.parametrize("field, value", [("declared_value_cents", 0), ("daily_rate_cents", -5), ("units", 0), ("lat", 91)])
def test_create_validates(client, owner, field, value):
    r = client.post("/equipments", json=equipment_payload(**{field: value}), headers=auth(owner))
    assert r.status_code == 422


def test_approve_without_video_rejected(client, owner, admin):
    eq = create_equipment(client, owner)
    r = client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin))
    assert r.status_code == 422


def test_approve_with_video(client, owner, admin):
    eq = create_equipment(client, owner)
    r = upload(client, owner, eq["id"])
    assert r.status_code == 201
    assert r.json()["url"].startswith("/media/")
    r = client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin))
    assert r.status_code == 200
    assert r.json()["status"] == "APROVADO"


def test_upload_invalid_extension(client, owner):
    eq = create_equipment(client, owner)
    assert upload(client, owner, eq["id"], kind="VIDEO", filename="virus.exe").status_code == 422
    assert upload(client, owner, eq["id"], kind="OUTRO", filename="a.mp4").status_code == 422


def test_upload_by_non_owner_forbidden(client, owner, customer):
    eq = create_equipment(client, owner)
    assert upload(client, customer, eq["id"]).status_code == 403


def _approve(client, owner, admin):
    eq = create_equipment(client, owner)
    upload(client, owner, eq["id"])
    return client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin)).json()


def test_editing_declared_value_sends_back_to_review(client, owner, admin):
    eq = _approve(client, owner, admin)
    r = client.patch(f"/equipments/{eq['id']}", json={"declared_value_cents": 80_000_000}, headers=auth(owner))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "EM_ANALISE"
    assert body["verification_code"] != eq["verification_code"]
    assert body["size_class"] == "GRANDE"


def test_editing_rate_keeps_approval(client, owner, admin):
    eq = _approve(client, owner, admin)
    r = client.patch(f"/equipments/{eq['id']}", json={"daily_rate_cents": 99_000, "units": 3}, headers=auth(owner))
    assert r.status_code == 200
    assert r.json()["status"] == "APROVADO"
    assert r.json()["daily_rate_cents"] == 99_000


def test_new_document_on_approved_goes_to_review_keeping_code(client, owner, admin):
    eq = _approve(client, owner, admin)
    assert upload(client, owner, eq["id"], kind="DOCUMENTO", filename="nf.pdf").status_code == 201
    body = client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()
    assert body["status"] == "EM_ANALISE"
    assert body["verification_code"] == eq["verification_code"]


def test_patch_by_non_owner_forbidden(client, owner, customer):
    eq = create_equipment(client, owner)
    r = client.patch(f"/equipments/{eq['id']}", json={"daily_rate_cents": 1}, headers=auth(customer))
    assert r.status_code == 403


def test_public_get_only_when_approved(client, owner, admin, customer):
    eq = create_equipment(client, owner)
    assert client.get(f"/equipments/{eq['id']}").status_code == 404
    assert client.get(f"/equipments/{eq['id']}", headers=auth(customer)).status_code == 404
    assert client.get(f"/equipments/{eq['id']}", headers=auth(owner)).status_code == 200
    assert client.get(f"/equipments/{eq['id']}", headers=auth(admin)).status_code == 200
    upload(client, owner, eq["id"])
    client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin))
    public = client.get(f"/equipments/{eq['id']}").json()
    assert public["verification_code"] is None


def test_admin_routes_forbidden_for_users(client, owner, customer):
    eq = create_equipment(client, owner)
    assert client.get("/admin/equipments", headers=auth(customer)).status_code == 403
    assert client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(owner)).status_code == 403


def test_admin_queue_and_reject(client, owner, admin):
    eq = create_equipment(client, owner)
    queue = client.get("/admin/equipments?status=EM_ANALISE", headers=auth(admin)).json()
    assert [e["id"] for e in queue] == [eq["id"]]
    r = client.post(f"/admin/equipments/{eq['id']}/reject", json={"reason": "Vídeo sem o código"}, headers=auth(admin))
    assert r.json()["status"] == "REPROVADO"
    assert r.json()["rejection_reason"] == "Vídeo sem o código"
    # reenviar vídeo volta para análise
    upload(client, owner, eq["id"])
    assert client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()["status"] == "EM_ANALISE"


def test_mine_lists_only_own(client, owner, make_user):
    other = make_user("Outro")
    create_equipment(client, owner)
    create_equipment(client, other)
    mine = client.get("/equipments/mine", headers=auth(owner)).json()
    assert len(mine) == 1


def test_cities(client):
    cities = client.get("/cities").json()
    assert len(cities) >= 20
    sp = next(c for c in cities if c["name"] == "São Paulo")
    assert sp["uf"] == "SP" and sp["lat"] == pytest.approx(-23.55, abs=0.1)


def test_admin_filter_by_status(client, owner, admin):
    eq = create_equipment(client, owner)
    upload(client, owner, eq["id"])
    client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin))
    approved = client.get("/admin/equipments?status=APROVADO", headers=auth(admin)).json()
    assert [e["id"] for e in approved] == [eq["id"]]


def test_video_and_document_uploads_are_capped(client, owner, monkeypatch):
    """Achado da revisão final: sem limite, uma conta enchia o disco com vídeos de 200 MB."""
    from app.config import settings

    monkeypatch.setattr(settings, "max_videos", 2)
    monkeypatch.setattr(settings, "max_documents", 1)
    eq = create_equipment(client, owner)
    assert upload(client, owner, eq["id"]).status_code == 201
    assert upload(client, owner, eq["id"]).status_code == 201
    r = upload(client, owner, eq["id"])
    assert r.status_code == 409 and "2 vídeos" in r.json()["detail"]
    assert upload(client, owner, eq["id"], kind="DOCUMENTO", filename="nf.pdf").status_code == 201
    r = upload(client, owner, eq["id"], kind="DOCUMENTO", filename="nf2.pdf")
    assert r.status_code == 409 and "1 documento" in r.json()["detail"]
    # os recusados não ficam no disco (documentos vão para o diretório privado)
    assert len(list(settings.media_dir.iterdir())) == 2
    assert len(list(settings.private_media_dir.iterdir())) == 1
