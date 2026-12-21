"""Fotos do anúncio: tratamento honesto (fundo branco + ajustes globais), original guardada."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from app import engine
from app.config import settings
from app.services import segment

from .conftest import auth
from .helpers import approved_equipment, create_equipment, upload

W, H = 800, 600
# Máquina: retângulo amarelo com faixas escuras (textura), no centro-esquerda.
BOX = (200, 150, 520, 430)  # x0, y0, x1, y1 (exclusivo)


def machine_photo(seed: int = 1, dark: bool = False, bright: bool = False, blur: bool = False, size=(W, H)) -> bytes:
    rnd = np.random.default_rng(seed)
    w, h = size
    if blur:
        # gradiente suave: sem bordas → nitidez quase zero
        x = np.linspace(60, 190, w, dtype=np.float64)
        img = np.repeat(np.repeat(x[None, :, None], h, axis=0), 3, axis=2).astype(np.uint8)
    else:
        img = rnd.integers(70, 150, size=(h, w, 3), dtype=np.uint8)  # canteiro: terra com ruído
        img[..., 2] //= 2
        x0, y0, x1, y1 = BOX
        img[y0:y1, x0:x1] = (215, 175, 40)
        img[y0:y1:20, x0:x1] = (40, 35, 30)  # faixas escuras na máquina
    if dark:
        img = (img // 12).astype(np.uint8)
    if bright:
        img = (255 - (255 - img) // 14).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(img, "RGB").save(buf, "PNG")
    return buf.getvalue()


def box_segmenter(img: Image.Image) -> Image.Image:
    """Segmentador falso: sabe onde está a máquina na foto de teste (escala relativa)."""
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    x0, y0, x1, y1 = BOX
    mask.paste(255, (x0 * w // W, y0 * h // H, x1 * w // W, y1 * h // H))
    return mask


@pytest.fixture
def use_segmenter(client):
    def _use(fn):
        client.app.dependency_overrides[segment.get_segmenter] = lambda: fn

    _use(box_segmenter)
    return _use


def send(client, owner, eq_id, content: bytes | None = None, filename="frente.png"):
    return client.post(
        f"/equipments/{eq_id}/photos",
        files={"file": (filename, content if content is not None else machine_photo(), "image/png")},
        headers=auth(owner),
    )


def fetch(client, url: str) -> Image.Image:
    r = client.get(url)
    assert r.status_code == 200, url
    return Image.open(io.BytesIO(r.content)).convert("RGB")


def test_good_photo_gets_white_background_and_keeps_machine(client, owner, use_segmenter):
    eq = create_equipment(client, owner)
    r = send(client, owner, eq["id"])
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["treatment"] == "FUNDO_BRANCO"
    assert p["use_treated"] is True and p["url"] == p["treated_url"]

    out = np.asarray(fetch(client, p["treated_url"]), dtype=np.int16)
    h, w, _ = out.shape
    assert w * 3 == h * 4  # tela 4:3
    for y, x in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        assert out[y, x].min() >= 250  # fundo branco

    # Honestidade: a máquina na tratada é a mesma da original, só com o ajuste global.
    orig = np.asarray(Image.open(io.BytesIO(machine_photo())).convert("RGB"))
    adjusted = np.frombuffer(engine.honest_adjust(orig.tobytes(), W, H), np.uint8).reshape(H, W, 3)
    x0, y0, x1, y1 = BOX
    machine = adjusted[y0:y1, x0:x1].astype(np.int16)
    ys, xs = np.nonzero(out.min(axis=2) < 200)
    found = out[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    assert found.shape == machine.shape  # sem redimensionar a máquina
    assert np.abs(found - machine).mean() < 4  # só a perda do JPEG


def test_original_keeps_pixels(client, owner, use_segmenter):
    eq = create_equipment(client, owner)
    content = machine_photo(seed=7)
    p = send(client, owner, eq["id"], content).json()
    original = np.asarray(fetch(client, p["original_url"]), dtype=np.int16)
    sent = np.asarray(Image.open(io.BytesIO(content)).convert("RGB"), dtype=np.int16)
    assert original.shape == sent.shape
    # mesma foto; só a perda de um JPEG q95 (o fundo de teste é ruído puro, o pior caso)
    assert np.abs(original - sent).mean() < 4
    x0, y0, x1, y1 = BOX
    assert np.abs(original[y0:y1, x0:x1] - sent[y0:y1, x0:x1]).mean() < 1


def _jpeg_with_gps() -> bytes:
    img = Image.open(io.BytesIO(machine_photo(seed=3)))
    exif = Image.Exif()
    exif[0x010F] = "Celular do locador"  # Make
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "S", (23.0, 33.0, 2.0), "W", (46.0, 38.0, 0.0)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92, exif=exif)
    assert Image.open(io.BytesIO(buf.getvalue())).getexif().get_ifd(0x8825)  # o envio tem GPS
    return buf.getvalue()


def test_public_files_carry_no_metadata(client, owner, use_segmenter):
    """A original é pública: não pode levar GPS (endereço do locador) nem outros metadados."""
    eq = create_equipment(client, owner)
    p = send(client, owner, eq["id"], _jpeg_with_gps(), filename="frente.jpg").json()
    for url in (p["original_url"], p["treated_url"]):
        img = Image.open(io.BytesIO(client.get(url).content))
        assert not img.getexif()
        assert not img.info.get("exif") and not img.info.get("xmp")
    # o arquivo bruto enviado não fica guardado: só a original limpa e a tratada
    assert len(list(settings.media_dir.iterdir())) == 2


def test_other_image_formats_are_refused(client, owner, use_segmenter):
    eq = create_equipment(client, owner)
    buf = io.BytesIO()
    Image.open(io.BytesIO(machine_photo())).save(buf, "GIF")
    r = send(client, owner, eq["id"], buf.getvalue(), filename="frente.png")  # GIF disfarçado
    assert r.status_code == 422 and "abrir" in r.json()["detail"].lower()


def test_huge_photo_is_refused_before_decoding(client, owner, use_segmenter, monkeypatch):
    from app.services import photos

    monkeypatch.setattr(photos, "MAX_PIXELS", W * H - 1)
    eq = create_equipment(client, owner)
    r = send(client, owner, eq["id"])
    assert r.status_code == 422 and "grande" in r.json()["detail"].lower()


def test_big_jpeg_is_decoded_reduced(client, owner, use_segmenter, monkeypatch):
    from app.services import photos

    monkeypatch.setattr(photos, "ORIGINAL_MAX_SIDE", 400)
    eq = create_equipment(client, owner)
    buf = io.BytesIO()
    Image.open(io.BytesIO(machine_photo())).save(buf, "JPEG", quality=95)
    p = send(client, owner, eq["id"], buf.getvalue(), filename="frente.jpg")
    assert p.status_code == 422 and "pequena" in p.json()["detail"].lower()  # 800x600 → 400x300


def test_without_segmenter_photo_is_only_adjusted(client, owner, use_segmenter):
    use_segmenter(None)
    eq = create_equipment(client, owner)
    p = send(client, owner, eq["id"]).json()
    assert p["treatment"] == "AJUSTADA"
    assert fetch(client, p["treated_url"]).size == (W, H)  # sem recorte, sem fundo trocado


@pytest.mark.parametrize(
    "mask_fn",
    [
        lambda img: Image.new("L", img.size, 255),  # "máquina" = foto inteira
        lambda img: Image.new("L", img.size, 0),  # nada encontrado
        lambda img: Image.new("L", img.size, 150),  # tudo incerto
    ],
    ids=["tudo", "nada", "incerto"],
)
def test_doubtful_cutout_falls_back_to_adjusted(client, owner, use_segmenter, mask_fn):
    use_segmenter(mask_fn)
    eq = create_equipment(client, owner)
    p = send(client, owner, eq["id"]).json()
    assert p["treatment"] == "AJUSTADA"


def test_segmenter_crash_falls_back_to_adjusted(client, owner, use_segmenter):
    def boom(img):
        raise RuntimeError("modelo indisponível")

    use_segmenter(boom)
    eq = create_equipment(client, owner)
    r = send(client, owner, eq["id"])
    assert r.status_code == 201 and r.json()["treatment"] == "AJUSTADA"


@pytest.mark.parametrize(
    ("content", "word"),
    [
        (machine_photo(dark=True), "escura"),
        (machine_photo(bright=True), "clara"),
        (machine_photo(blur=True), "borrada"),
        (machine_photo(size=(400, 300)), "pequena"),
        (b"isto nao e uma imagem" * 10, "abrir"),
    ],
    ids=["escura", "estourada", "borrada", "pequena", "invalida"],
)
def test_bad_photo_is_refused_with_reason(client, owner, use_segmenter, content, word):
    eq = create_equipment(client, owner)
    r = send(client, owner, eq["id"], content)
    assert r.status_code == 422
    assert word in r.json()["detail"].lower()
    assert not any(settings.media_dir.iterdir())  # nada fica gravado


def test_wrong_extension_refused(client, owner, use_segmenter):
    eq = create_equipment(client, owner)
    assert send(client, owner, eq["id"], filename="foto.gif").status_code == 422


def test_photo_limit(client, owner, use_segmenter, monkeypatch):
    monkeypatch.setattr(settings, "max_photos", 2)
    eq = create_equipment(client, owner)
    assert send(client, owner, eq["id"]).status_code == 201
    assert send(client, owner, eq["id"]).status_code == 201
    r = send(client, owner, eq["id"])
    assert r.status_code == 409 and "2 fotos" in r.json()["detail"]


def test_only_owner_can_send_change_or_delete(client, owner, customer, use_segmenter):
    eq = create_equipment(client, owner)
    assert send(client, customer, eq["id"]).status_code == 403
    p = send(client, owner, eq["id"]).json()
    base = f"/equipments/{eq['id']}/photos/{p['id']}"
    assert client.patch(base, json={"use_treated": False}, headers=auth(customer)).status_code == 403
    assert client.delete(base, headers=auth(customer)).status_code == 403


def test_owner_can_choose_original(client, owner, use_segmenter):
    eq = create_equipment(client, owner)
    p = send(client, owner, eq["id"]).json()
    r = client.patch(f"/equipments/{eq['id']}/photos/{p['id']}", json={"use_treated": False}, headers=auth(owner))
    assert r.status_code == 200
    assert r.json()["use_treated"] is False and r.json()["url"] == p["original_url"]
    body = client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()
    assert body["photos"][0]["url"] == p["original_url"]


def test_delete_removes_files(client, owner, use_segmenter):
    eq = create_equipment(client, owner)
    p = send(client, owner, eq["id"]).json()
    r = client.delete(f"/equipments/{eq['id']}/photos/{p['id']}", headers=auth(owner))
    assert r.status_code == 204
    assert client.get(p["original_url"]).status_code == 404
    assert client.get(p["treated_url"]).status_code == 404
    assert client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()["photos"] == []


def test_photo_of_other_equipment_is_not_found(client, owner, use_segmenter):
    a = create_equipment(client, owner)
    b = create_equipment(client, owner)
    p = send(client, owner, a["id"]).json()
    assert client.delete(f"/equipments/{b['id']}/photos/{p['id']}", headers=auth(owner)).status_code == 404


def test_photos_are_public_keep_approval_and_show_in_search(client, owner, admin, use_segmenter):
    eq = approved_equipment(client, owner, admin)
    p = send(client, owner, eq["id"]).json()
    client.post(f"/admin/photos/{p['id']}/approve", headers=auth(admin))  # só a foto passa pela moderação
    body = client.get(f"/equipments/{eq['id']}").json()
    assert body["status"] == "APROVADO"  # o anúncio não volta para análise
    assert [x["id"] for x in body["photos"]] == [p["id"]]
    found = client.get("/search", params={"q": "retro"}).json()
    assert found[0]["photos"][0]["url"] == p["treated_url"]


def test_listing_photo_cannot_go_through_generic_media(client, owner):
    eq = create_equipment(client, owner)
    r = upload(client, owner, eq["id"], kind="FOTO", filename="frente.jpg")
    assert r.status_code == 422


def test_faint_mask_ghosts_become_pure_white(client, owner, use_segmenter):
    """Restos semitransparentes do recorte (alfa baixo) não viram "névoa" sobre o branco."""
    hole = (220, 170, 260, 210)  # dentro da caixa da máquina

    def ghosty(img):
        mask = box_segmenter(img)
        mask.paste(50, hole)
        return mask

    use_segmenter(ghosty)
    eq = create_equipment(client, owner)
    p = send(client, owner, eq["id"]).json()
    assert p["treatment"] == "FUNDO_BRANCO"
    out = np.asarray(fetch(client, p["treated_url"]), dtype=np.int16)
    ys, xs = np.nonzero(out.min(axis=2) < 200)
    oy, ox = ys.min(), xs.min()
    x0, y0, _, _ = BOX
    inner = out[oy + hole[1] - y0 + 3 : oy + hole[3] - y0 - 3, ox + hole[0] - x0 + 3 : ox + hole[2] - x0 - 3]
    assert inner.min() >= 245  # sem o endurecimento da máscara ficaria em ~213


def test_very_grainy_photo_is_treated_not_500(client, owner, use_segmenter):
    """Achado da revisão final: JPEG com optimize=True estourava o buffer do Pillow em foto granulada."""
    rnd = np.random.default_rng(5)
    img = rnd.integers(0, 256, size=(H, W, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(img, "RGB").save(buf, "PNG")
    eq = create_equipment(client, owner)
    r = send(client, owner, eq["id"], buf.getvalue())
    assert r.status_code == 201, r.text


def test_photo_limit_holds_under_concurrent_uploads(client, make_user, use_segmenter, monkeypatch, tmp_path):
    """Achado da revisão final: o limite era conferido antes de segundos de processamento."""
    import threading
    import time

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app import deps, models
    from app.api import equipments as api_eq

    # Banco em arquivo (como em produção): o SQLite em memória dos testes usa uma conexão
    # única, que não aguenta sessões simultâneas em threads diferentes.
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(engine)
    sm = sessionmaker(bind=engine, expire_on_commit=False)

    def _get_db():
        with sm() as s:
            yield s

    client.app.dependency_overrides[deps.get_db] = _get_db
    owner = make_user("Locadora Corrida")

    real = api_eq.treat_photo

    def slow(data, seg):
        time.sleep(0.3)
        return real(data, seg)

    monkeypatch.setattr(api_eq, "treat_photo", slow)
    monkeypatch.setattr(settings, "max_photos", 1)
    eq = create_equipment(client, owner)
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(send(client, owner, eq["id"]).status_code)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201, 409, 409, 409]
    assert len(client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()["photos"]) == 1
    assert len(list(settings.media_dir.iterdir())) == 2  # só original + tratada da que entrou
    engine.dispose()


def test_busy_photo_queue_answers_503_instead_of_hanging(client, owner, use_segmenter, monkeypatch):
    import threading

    from app.services import photos

    full = threading.BoundedSemaphore(1)
    full.acquire()
    monkeypatch.setattr(photos, "_slots", full)
    monkeypatch.setattr(photos, "QUEUE_WAIT_S", 0.05)
    eq = create_equipment(client, owner)
    r = send(client, owner, eq["id"])
    assert r.status_code == 503 and "tente de novo" in r.json()["detail"].lower()
    assert not any(settings.media_dir.iterdir())


def test_failed_photo_save_leaves_no_orphan_files(client, owner, use_segmenter, monkeypatch):
    from app.api import equipments
    eq = create_equipment(client, owner)
    real_write = equipments.write_media
    calls = []

    def failing_second(data, ext):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disco cheio")
        return real_write(data, ext)

    monkeypatch.setattr(equipments, "write_media", failing_second)
    r = send(client, owner, eq["id"])
    assert r.status_code == 500 and r.json()["request_id"] == r.headers["X-Request-ID"]
    assert not any(settings.media_dir.iterdir())


# ---------- Moderação de fotos novas ----------


def _public_photos(client, eq_id):
    return client.get(f"/equipments/{eq_id}").json()["photos"]


def test_new_photo_on_approved_listing_waits_for_moderation(client, owner, admin, use_segmenter):
    eq = approved_equipment(client, owner, admin)
    r = send(client, owner, eq["id"])
    assert r.status_code == 201, r.text
    photo = r.json()
    assert photo["review_status"] == "PENDENTE"
    assert _public_photos(client, eq["id"]) == []
    assert client.get("/search").json()[0]["photos"] == []
    mine = client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()["photos"]
    assert [p["review_status"] for p in mine] == ["PENDENTE"]

    queue = client.get("/admin/photos", headers=auth(admin)).json()
    assert [(q["equipment_id"], q["photo"]["id"]) for q in queue] == [(eq["id"], photo["id"])]
    r = client.post(f"/admin/photos/{photo['id']}/approve", headers=auth(admin))
    assert r.status_code == 200 and r.json()["review_status"] == "APROVADA"
    assert [p["id"] for p in _public_photos(client, eq["id"])] == [photo["id"]]
    assert client.get("/admin/photos", headers=auth(admin)).json() == []


def test_rejected_photo_stays_hidden_and_owner_sees_why(client, owner, admin, use_segmenter):
    eq = approved_equipment(client, owner, admin)
    photo = send(client, owner, eq["id"]).json()
    r = client.post(f"/admin/photos/{photo['id']}/reject", json={"reason": "Não é a mesma máquina do vídeo."}, headers=auth(admin))
    assert r.status_code == 200, r.text
    assert _public_photos(client, eq["id"]) == []
    mine = client.get(f"/equipments/{eq['id']}", headers=auth(owner)).json()["photos"]
    assert mine[0]["review_status"] == "RECUSADA"
    assert mine[0]["review_reason"] == "Não é a mesma máquina do vídeo."
    assert client.get("/admin/photos", headers=auth(admin)).json() == []


def test_photos_sent_before_approval_are_approved_with_the_listing(client, owner, admin, use_segmenter):
    eq = create_equipment(client, owner)
    upload(client, owner, eq["id"])
    seen = send(client, owner, eq["id"]).json()
    r = client.post(f"/admin/equipments/{eq['id']}/approve", json={"photo_ids": [seen["id"]]}, headers=auth(admin))
    assert r.status_code == 200
    assert [p["review_status"] for p in _public_photos(client, eq["id"])] == ["APROVADA"]


def test_photo_sent_while_admin_reviews_is_not_approved_blindly(client, owner, admin, use_segmenter):
    eq = create_equipment(client, owner)
    upload(client, owner, eq["id"])
    seen = send(client, owner, eq["id"]).json()  # o admin abriu a tela com esta foto
    late = send(client, owner, eq["id"]).json()  # chegou enquanto o admin decidia
    r = client.post(f"/admin/equipments/{eq['id']}/approve", json={"photo_ids": [seen["id"]]}, headers=auth(admin))
    assert r.status_code == 200
    assert [p["id"] for p in _public_photos(client, eq["id"])] == [seen["id"]]
    assert [q["photo"]["id"] for q in client.get("/admin/photos", headers=auth(admin)).json()] == [late["id"]]


def test_approving_without_listing_photos_leaves_them_for_moderation(client, owner, admin, use_segmenter):
    eq = create_equipment(client, owner)
    upload(client, owner, eq["id"])
    p = send(client, owner, eq["id"]).json()
    assert client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin)).status_code == 200
    assert _public_photos(client, eq["id"]) == []
    assert [q["photo"]["id"] for q in client.get("/admin/photos", headers=auth(admin)).json()] == [p["id"]]


def test_photo_moderation_is_admin_only(client, owner, customer, admin, use_segmenter):
    eq = approved_equipment(client, owner, admin)
    photo = send(client, owner, eq["id"]).json()
    assert client.get("/admin/photos", headers=auth(customer)).status_code == 403
    assert client.post(f"/admin/photos/{photo['id']}/approve", headers=auth(owner)).status_code == 403
