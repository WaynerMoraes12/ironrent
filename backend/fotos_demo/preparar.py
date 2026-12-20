"""Prepara as fotos das máquinas de demonstração (rodar uma vez, com o rembg instalado).

Para cada item de ``fontes.json``: busca no Wikimedia Commons a miniatura de 1280 px, o autor
e a licença; passa a foto pelo mesmo tratamento do site (``treat_photo``: fundo branco ou só
ajustes) e grava ``<slug>-original.jpg`` e ``<slug>-tratada.jpg`` aqui. Só fotos de domínio
público, CC0, CC BY ou CC BY-SA. A carga de demonstração (``seed.py``) usa os arquivos gerados,
sem rede e sem rembg.

Campos opcionais de cada item: ``autor_fixo`` substitui o autor quando o Commons o traz bagunçado; ``recorte`` ([x0, y0, x1, y1], frações da foto) corta a borda antes
do tratamento, para tirar pedaço de outra máquina; ``usar_tratada: false`` mostra a original no
anúncio quando o recorte do fundo não ficou bom (o locador também pode escolher isso).

Uso: ``python fotos_demo/preparar.py`` a partir de ``backend/``.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

UA = "IronRentDemoPhotos/1.0 (dados de demonstração)"
LICENSES = re.compile(r"^(public domain|cc0|cc by(-sa)? [0-9.]+( [a-z]{2})?)$", re.I)


def _get(url: str) -> bytes:
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                raise
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"o Commons recusou por excesso de pedidos: {url}")


def _info(title: str) -> dict:
    params = {
        "action": "query", "titles": title, "prop": "imageinfo", "iiprop": "url|extmetadata",
        "iiurlwidth": 1280, "format": "json", "formatversion": "2",
    }
    page = json.loads(_get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)))["query"]["pages"][0]
    ii = page["imageinfo"][0]
    md = ii["extmetadata"]
    author = re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", "")).strip()
    author = re.sub(r"\s+", " ", re.sub(r"^User:", "", author))[:120] or "autor desconhecido"
    license_ = md.get("LicenseShortName", {}).get("value", "").strip()
    if not LICENSES.match(license_):
        raise SystemExit(f"{title}: licença {license_!r} não serve para a demonstração")
    return {"thumb": ii["thumburl"], "pagina": ii["descriptionurl"], "autor": author, "licenca": license_}


def _prepare_input(data: bytes, crop: list[float] | None) -> bytes:
    if not crop:
        return data
    import io

    from PIL import Image

    img = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = img.size
    box = (round(crop[0] * w), round(crop[1] * h), round(crop[2] * w), round(crop[3] * h))
    buf = io.BytesIO()
    img.crop(box).save(buf, "JPEG", quality=95, subsampling=0)
    return buf.getvalue()


def _smaller(jpeg: bytes) -> bytes:
    """A original vai para o repositório: regrava em qualidade 85 (mesmos pixels, arquivo menor)."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.open(io.BytesIO(jpeg)).save(buf, "JPEG", quality=85)
    return buf.getvalue()


def main() -> None:
    from app.services.photos import treat_photo
    from app.services.segment import get_segmenter

    segmenter = get_segmenter()
    if segmenter is None:
        raise SystemExit("rembg não está disponível: sem ele as fotos não ganham fundo branco")
    path = HERE / "fontes.json"
    fontes = json.loads(path.read_text(encoding="utf-8"))
    for item in fontes:
        slug = item["slug"]
        if (HERE / f"{slug}-tratada.jpg").exists() and item.get("tratamento"):
            continue
        info = _info(item["arquivo"])
        treated = treat_photo(_prepare_input(_get(info["thumb"]), item.get("recorte")), segmenter)
        (HERE / f"{slug}-original.jpg").write_bytes(_smaller(treated.original_jpeg))
        (HERE / f"{slug}-tratada.jpg").write_bytes(treated.jpeg)
        item.update(pagina=info["pagina"], autor=item.get("autor_fixo") or info["autor"], licenca=info["licenca"], tratamento=treated.treatment)
        path.write_text(json.dumps(fontes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"{slug}: {treated.treatment} ({info['licenca']}, {info['autor']})")
        time.sleep(1)


if __name__ == "__main__":
    main()
