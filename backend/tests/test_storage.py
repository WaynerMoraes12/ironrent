"""Armazenamento de arquivos: disco (desenvolvimento) e Vercel Blob (produção), e envio direto ao Blob."""

from __future__ import annotations

import json
import uuid

import httpx
import pytest

from app.config import settings
from app.storage import BlobStorage, DiskStorage, UnsafeName, get_storage

from .conftest import auth
from .helpers import create_equipment
from .media_samples import tiny_video
from .test_photos import machine_photo

PUB = "vercel_blob_rw_PubStore123_segredo1"
PRIV = "vercel_blob_rw_PrivStore456_segredo2"


@pytest.fixture
def disk(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", tmp_path / "pub")
    monkeypatch.setattr(settings, "private_media_dir", tmp_path / "priv")
    return DiskStorage()


def test_disk_keeps_public_and_private_apart(disk, tmp_path):
    disk.put("a.jpg", b"publica", private=False, content_type="image/jpeg")
    disk.put("incoming/7/b.pdf", b"privada", private=True, content_type="application/pdf")
    assert (tmp_path / "pub" / "a.jpg").read_bytes() == b"publica"
    assert disk.get("incoming/7/b.pdf", private=True) == b"privada"
    assert disk.get("incoming/7/b.pdf", private=False) is None
    assert b"".join(disk.stream("a.jpg", private=False)) == b"publica"
    assert disk.url("a.jpg") == "/media/a.jpg"
    disk.delete("a.jpg", private=False)
    disk.delete("nao-existe.jpg", private=False)  # apagar o que não existe não é erro
    assert disk.get("a.jpg", private=False) is None and disk.stream("a.jpg", private=False) is None


@pytest.mark.parametrize("name", ["../x.pdf", "/etc/passwd", "a/../../b.pdf", "a\\b.pdf", "", "a//b.pdf", "x.pdf\x00"])
def test_unsafe_names_are_refused(disk, name):
    with pytest.raises(UnsafeName):
        disk.put(name, b"x", private=True, content_type="application/pdf")
    with pytest.raises(UnsafeName):
        disk.get(name, private=True)


class FakeBlob:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.calls: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        url = str(request.url)
        if request.method == "PUT" and url.startswith("https://vercel.com/api/blob?"):
            path = request.url.params["pathname"]
            store = "pubstore123" if request.headers["authorization"] == f"Bearer {PUB}" else "privstore456"
            access = request.headers["x-vercel-blob-access"]
            full = f"https://{store}.{access}.blob.vercel-storage.com/{path}"
            self.objects[full] = request.content
            return httpx.Response(200, json={"url": full, "downloadUrl": full, "pathname": path,
                                             "contentType": "x", "contentDisposition": "inline", "etag": "1"})
        if request.method == "GET":
            if url in self.objects:
                return httpx.Response(200, content=self.objects[url])
            return httpx.Response(404)
        if request.method == "POST" and url == "https://vercel.com/api/blob/delete":
            for u in json.loads(request.content)["urls"]:
                self.objects.pop(u, None)
            return httpx.Response(200, json={})
        return httpx.Response(400)


def test_blob_uses_one_store_for_each_access():
    fake = FakeBlob()
    blob = BlobStorage(PUB, PRIV, client=httpx.Client(transport=httpx.MockTransport(fake)))
    blob.put("f.jpg", b"foto", private=False, content_type="image/jpeg")
    put = fake.calls[0]
    assert put.headers["authorization"] == f"Bearer {PUB}"
    assert put.headers["x-api-version"] == "12" and put.headers["x-vercel-blob-access"] == "public"
    assert put.headers["x-content-type"] == "image/jpeg" and put.headers["x-add-random-suffix"] == "0"
    assert blob.url("f.jpg") == "https://pubstore123.public.blob.vercel-storage.com/f.jpg"

    blob.put("doc.pdf", b"nota fiscal", private=True, content_type="application/pdf")
    assert fake.calls[-1].headers["authorization"] == f"Bearer {PRIV}"
    assert blob.get("doc.pdf", private=True) == b"nota fiscal"
    get = fake.calls[-1]
    assert str(get.url) == "https://privstore456.private.blob.vercel-storage.com/doc.pdf"
    assert get.headers["authorization"] == f"Bearer {PRIV}"  # privado só com o token

    assert blob.get("sumiu.pdf", private=True) is None
    blob.delete("doc.pdf", private=True)
    assert blob.get("doc.pdf", private=True) is None


def test_blob_settings_need_both_tokens():
    from app.config import Settings, validate_settings

    base = dict(env="production", secret_key="x" * 48, cors_origins=["https://ironrent.com.br"], cron_secret="k" * 32)
    with pytest.raises(RuntimeError, match="BLOB"):
        validate_settings(Settings(**base, storage="blob", blob_public_token=PUB, blob_private_token=""))
    with pytest.raises(RuntimeError, match="IRONRENT_STORAGE"):
        validate_settings(Settings(**base, storage="s3"))
    validate_settings(Settings(**base, storage="blob", blob_public_token=PUB, blob_private_token=PRIV))


# ---------- envio direto ao Blob: a API recebe o caminho em incoming/{usuário}/ ----------


def _incoming(user, ext: str, data: bytes) -> str:
    path = f"incoming/{user['_id']}/{uuid.uuid4().hex}{ext}"
    get_storage().put(path, data, private=True, content_type="application/octet-stream")
    return path


def test_document_sent_to_blob_is_claimed_and_incoming_removed(client, owner):
    eq = create_equipment(client, owner)
    path = _incoming(owner, ".pdf", b"%PDF-1.4 nota")
    r = client.post(f"/equipments/{eq['id']}/media", data={"kind": "DOCUMENTO", "blob_path": path}, headers=auth(owner))
    assert r.status_code == 201, r.text
    assert get_storage().get(path, private=True) is None  # o recebido não fica
    doc = client.get(r.json()["url"])
    assert doc.status_code == 200 and doc.content == b"%PDF-1.4 nota"


def test_video_and_photo_sent_to_blob_follow_the_usual_treatment(client, owner):
    eq = create_equipment(client, owner)
    v = client.post(f"/equipments/{eq['id']}/media", headers=auth(owner),
                    data={"kind": "VIDEO", "blob_path": _incoming(owner, ".mp4", tiny_video(with_gps=True))})
    assert v.status_code == 201, v.text
    p = client.post(f"/equipments/{eq['id']}/photos", headers=auth(owner),
                    data={"blob_path": _incoming(owner, ".png", machine_photo())})
    assert p.status_code == 201, p.text


def test_claiming_another_users_upload_is_forbidden(client, owner, make_user):
    eq = create_equipment(client, owner)
    intruder = make_user("Intruso")
    victims = _incoming(intruder, ".pdf", b"%PDF-1.4 alheio")
    for path in (victims, f"incoming/{owner['_id']}/../{intruder['_id']}/x.pdf", "media/a.pdf", f"incoming/{owner['_id']}"):
        r = client.post(f"/equipments/{eq['id']}/media", data={"kind": "DOCUMENTO", "blob_path": path}, headers=auth(owner))
        assert r.status_code == 403, (path, r.text)
    assert get_storage().get(victims, private=True) == b"%PDF-1.4 alheio"  # nada foi tocado


def test_claim_checks_kind_size_and_existence(client, owner, monkeypatch):
    eq = create_equipment(client, owner)
    send = lambda data: client.post(f"/equipments/{eq['id']}/media", data=data, headers=auth(owner))  # noqa: E731
    exe = _incoming(owner, ".exe", b"MZ")
    assert send({"kind": "DOCUMENTO", "blob_path": exe}).status_code == 422
    assert send({"kind": "DOCUMENTO", "blob_path": f"incoming/{owner['_id']}/{uuid.uuid4().hex}.pdf"}).status_code == 404
    monkeypatch.setitem(settings.upload_rules, "DOCUMENTO", (10, {".pdf"}))
    big = _incoming(owner, ".pdf", b"%PDF-1.4 grande demais")
    assert send({"kind": "DOCUMENTO", "blob_path": big}).status_code == 413
    assert get_storage().get(big, private=True) is None  # recusado também é apagado
    assert send({"kind": "DOCUMENTO"}).status_code == 422  # nem arquivo nem caminho


def test_blob_lists_a_prefix_page_by_page():
    pages = {
        None: {"blobs": [{"pathname": "incoming/1/a.mp4", "uploadedAt": "2027-03-10T10:00:00.000Z", "url": "u1"}],
               "cursor": "c2", "hasMore": True},
        "c2": {"blobs": [{"pathname": "incoming/2/b.pdf", "uploadedAt": "2027-03-10T12:30:00.000Z", "url": "u2"}],
               "hasMore": False},
    }
    seen = []

    def fake(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=pages[request.url.params.get("cursor")])

    blob = BlobStorage(PUB, PRIV, client=httpx.Client(transport=httpx.MockTransport(fake)))
    found = blob.list_private("incoming/")
    assert [(n, at.isoformat()) for n, at in found] == [
        ("incoming/1/a.mp4", "2027-03-10T10:00:00+00:00"), ("incoming/2/b.pdf", "2027-03-10T12:30:00+00:00")]
    assert all(r.url.params["prefix"] == "incoming/" and r.headers["authorization"] == f"Bearer {PRIV}" for r in seen)


def test_disk_lists_private_files_under_a_prefix(disk):
    disk.put("incoming/1/a.pdf", b"x", private=True, content_type="application/pdf")
    disk.put("docs/b.pdf", b"x", private=True, content_type="application/pdf")
    disk.put("incoming/1/pub.jpg", b"x", private=False, content_type="image/jpeg")
    assert [n for n, _ in disk.list_private("incoming/")] == ["incoming/1/a.pdf"]


def test_upload_authorization_is_rate_limited_per_user(client, owner, customer):
    """O serviço de envio direto pede autorização aqui antes de cada token: sem isso, um login enche o Blob."""
    limit = settings.rate_limits["upload"][0]
    for _ in range(limit):
        r = client.post("/uploads/authorize", headers=auth(owner))
        assert r.status_code == 200 and r.json() == {"id": owner["_id"]}
    assert client.post("/uploads/authorize", headers=auth(owner)).status_code == 429
    assert client.post("/uploads/authorize", headers=auth(customer)).status_code == 200  # cada um com o seu limite
    assert client.post("/uploads/authorize").status_code == 401
