"""Achados da revisão final: documentos privados de verdade e fotos de dano sem metadados."""

from __future__ import annotations

import io
import time

from PIL import Image

from app import models
from app.config import settings
from app.services.media import private_media_url

from .conftest import auth
from .helpers import create_equipment, upload
from .test_lifecycle import eq, post, started  # noqa: F401 - fixture eq

PDF = b"%PDF-1.4 nota fiscal de teste"


def real_jpeg(gps: bool = False, size=(320, 240)) -> bytes:
    img = Image.new("RGB", size, (120, 90, 60))
    exif = Image.Exif()
    if gps:
        g = exif.get_ifd(0x8825)
        g[1], g[2], g[3], g[4] = "S", (23.0, 33.0, 2.0), "W", (46.0, 38.0, 0.0)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, exif=exif)
    return buf.getvalue()


def _doc(client, owner):
    eq_ = create_equipment(client, owner)
    assert upload(client, owner, eq_["id"], kind="DOCUMENTO", filename="nf.pdf", content=PDF).status_code == 201
    body = client.get(f"/equipments/{eq_['id']}", headers=auth(owner)).json()
    url = next(m["url"] for m in body["media"] if m["kind"] == "DOCUMENTO")
    return eq_, url, url.split("?")[0].rsplit("/", 1)[1]


def test_document_is_not_under_public_media(client, owner):
    _, url, name = _doc(client, owner)
    assert url.startswith("/media-private/")
    assert client.get(f"/media/{name}").status_code == 404
    assert not (settings.media_dir / name).exists()


def test_signed_document_link_works_for_owner_and_admin(client, owner, admin):
    eq_, url, _ = _doc(client, owner)
    assert client.get(url).content == PDF
    admin_url = next(
        m["url"] for m in client.get(f"/equipments/{eq_['id']}", headers=auth(admin)).json()["media"] if m["kind"] == "DOCUMENTO"
    )
    assert client.get(admin_url).content == PDF


def test_tampered_or_expired_document_link_is_refused(client, owner):
    _, url, name = _doc(client, owner)
    assert client.get(url[:-2] + ("00" if not url.endswith("00") else "11")).status_code == 403
    assert client.get(f"/media-private/{name}").status_code == 403
    assert client.get(private_media_url(name, now=time.time() - 7200)).status_code == 403


def test_legacy_public_documents_are_moved_to_private(db, tmp_path, monkeypatch):
    from app.services.media import move_legacy_documents

    monkeypatch.setattr(settings, "media_dir", tmp_path / "pub")
    monkeypatch.setattr(settings, "private_media_dir", tmp_path / "priv")
    settings.media_dir.mkdir()
    (settings.media_dir / "abc.pdf").write_bytes(PDF)
    owner = models.User(email="o@x.dev", name="O", password_hash="x")
    db.add(owner)
    db.flush()
    eq_ = models.Equipment(
        owner_id=owner.id, name="M", category="C", declared_value_cents=1, daily_rate_cents=1,
        lat=0, lon=0, city="X", verification_code="ABC123",
    )
    db.add(eq_)
    db.flush()
    db.add(models.EquipmentMedia(equipment_id=eq_.id, kind="DOCUMENTO", original_name="nf.pdf", path="abc.pdf"))
    db.commit()
    assert move_legacy_documents(db) == 1
    assert not (settings.media_dir / "abc.pdf").exists()
    assert (settings.private_media_dir / "abc.pdf").read_bytes() == PDF


def _returned(client, clock, owner, customer, eq_):
    b = started(client, clock, owner, customer, eq_)
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [{"unit_index": 0, "pct_bps": 500, "description": "Risco"}]})
    return b


def _damage_photo(client, owner, booking_id, content, name="risco.jpg"):
    return client.post(
        f"/bookings/{booking_id}/damage-photos", data={"unit_index": "0"},
        files={"file": (name, content, "image/jpeg")}, headers=auth(owner),
    )


def test_damage_photo_must_be_an_image(client, clock, owner, customer, eq):  # noqa: F811
    b = _returned(client, clock, owner, customer, eq)
    before = set(settings.media_dir.iterdir())  # já tem o vídeo de prova do anúncio
    r = _damage_photo(client, owner, b["id"], b"so texto, nao imagem" * 5, name="d.jpg")
    assert r.status_code == 422
    assert set(settings.media_dir.iterdir()) == before


def test_damage_photo_is_stored_without_gps(client, clock, owner, customer, eq):  # noqa: F811
    b = _returned(client, clock, owner, customer, eq)
    before = set(settings.media_dir.iterdir())
    r = _damage_photo(client, owner, b["id"], real_jpeg(gps=True))
    assert r.status_code == 201, r.text
    url = r.json()["damage_items"][0]["photo_url"]
    img = Image.open(io.BytesIO(client.get(url).content))
    assert not img.getexif() and not img.info.get("exif")
    assert len(set(settings.media_dir.iterdir()) - before) == 1  # o bruto enviado não fica


def test_damage_photo_waits_in_the_same_queue_as_listing_photos(client, clock, owner, customer, eq, monkeypatch):  # noqa: F811
    import threading

    from app.services import photos

    b = _returned(client, clock, owner, customer, eq)
    full = threading.BoundedSemaphore(1)
    full.acquire()
    monkeypatch.setattr(photos, "_slots", full)
    monkeypatch.setattr(photos, "QUEUE_WAIT_S", 0.05)
    before = set(settings.media_dir.iterdir())
    r = _damage_photo(client, owner, b["id"], real_jpeg())
    assert r.status_code == 503 and "tente de novo" in r.json()["detail"].lower()
    assert set(settings.media_dir.iterdir()) == before


def test_verification_video_is_published_without_location(client, owner):
    from .helpers import create_equipment, upload
    from .media_samples import tiny_video

    raw = tiny_video(with_gps=True)
    assert b"loci" in raw and b"meu celular" in raw  # o arquivo enviado tem localização (caixa 'loci') e comentário
    eq = create_equipment(client, owner)
    r = upload(client, owner, eq["id"], content=raw)
    assert r.status_code == 201, r.text
    stored = client.get(r.json()["url"]).content
    assert stored and b"loci" not in stored and b"meu celular" not in stored and b"mdat" in stored
    assert len(list(settings.media_dir.iterdir())) == 1  # o bruto enviado não fica


def test_file_that_is_not_a_video_is_refused(client, owner):
    from .helpers import create_equipment, upload

    eq = create_equipment(client, owner)
    r = upload(client, owner, eq["id"], content=b"\x00" * 64)
    assert r.status_code == 422
    assert "vídeo" in r.json()["detail"]
    assert not any(settings.media_dir.iterdir())


def test_iphone_heic_photo_is_accepted(client, owner, monkeypatch):
    import pillow_heif

    from app.services import segment
    from .helpers import create_equipment

    monkeypatch.setattr(segment, "_rembg_segmenter", lambda: None)
    eq = create_equipment(client, owner)
    rng = __import__("numpy").random.default_rng(1)
    img = Image.fromarray(rng.integers(40, 200, (600, 800, 3), dtype="uint8"))
    buf = io.BytesIO()
    pillow_heif.from_pillow(img).save(buf, quality=90)
    r = client.post(
        f"/equipments/{eq['id']}/photos", files={"file": ("IMG_0001.HEIC", buf.getvalue(), "image/heic")}, headers=auth(owner)
    )
    assert r.status_code == 201, r.text


def test_playlist_disguised_as_video_cannot_read_server_files(client, owner, tmp_path):
    from .helpers import create_equipment, upload

    secret = tmp_path / "segredo.ts"
    secret.write_bytes(b"SEGREDO-DO-SERVIDOR" * 100)
    playlist = f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:{secret.as_posix()}\n#EXT-X-ENDLIST\n".encode()
    eq = create_equipment(client, owner)
    r = upload(client, owner, eq["id"], content=playlist)
    assert r.status_code == 422
    assert not any(settings.media_dir.iterdir())


def test_webm_video_is_accepted(client, owner):
    import subprocess

    import imageio_ffmpeg

    from .helpers import create_equipment, upload

    out = settings.media_dir.parent / "v.webm"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=64x48:rate=5",
                    "-t", "1", "-c:v", "libvpx", str(out)], check=True, capture_output=True)
    eq = create_equipment(client, owner)
    r = upload(client, owner, eq["id"], filename="prova.webm", content=out.read_bytes())
    assert r.status_code == 201, r.text
