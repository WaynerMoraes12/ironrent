"""Tratamento honesto das fotos do anúncio.

Pode: trocar o fundo por branco, ajustes globais limitados (níveis/balanço de
branco do motor), recorte e redimensionamento. Não pode: retocar partes da
máquina, gerar conteúdo ou mudar a cor dela além do ajuste global. A original
é sempre guardada; foto ruim demais é recusada com o motivo.
"""

from __future__ import annotations

import io
import logging
import threading
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
import pillow_heif
from PIL import Image, ImageOps

from .. import engine
from ..config import settings
from .segment import Segmenter

log = logging.getLogger(__name__)

WORK_MAX_SIDE = 1600  # lado maior da foto tratada
STATS_MAX_SIDE = 800  # escala fixa para medir nitidez de forma comparável
ORIGINAL_MAX_SIDE = 4000  # lado maior da original guardada (JPEG já decodifica reduzido)
MAX_PIXELS = 50_000_000  # pelo cabeçalho, antes de decodificar (PNG/WEBP: metade)
FORMATS = ["JPEG", "PNG", "WEBP", "HEIF"]  # HEIF/HEIC: padrão das fotos do iPhone

pillow_heif.register_heif_opener()
_slots = threading.BoundedSemaphore(2)  # no máximo 2 fotos sendo tratadas ao mesmo tempo
QUEUE_WAIT_S = 20.0  # espera máxima por uma vaga; depois disso, "tente de novo"


class PhotoRejected(Exception):
    """Foto que não dá para tratar sem enganar: o locador precisa refazer."""


class PhotoQueueBusy(Exception):
    """Muitas fotos sendo tratadas agora."""


@dataclass(frozen=True)
class TreatedPhoto:
    original_jpeg: bytes  # os pixels enviados, sem metadados (a original é pública)
    jpeg: bytes  # a versão tratada
    treatment: str  # FUNDO_BRANCO | AJUSTADA


def _open(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data), formats=FORMATS)
        w, h = img.size
        limit = MAX_PIXELS if img.format == "JPEG" else MAX_PIXELS // 2
        if w * h > limit:
            raise PhotoRejected("Foto grande demais em pixels. Envie a foto da câmera sem montagem.")
        if img.format == "JPEG" and max(w, h) > ORIGINAL_MAX_SIDE:
            k = ORIGINAL_MAX_SIDE / max(w, h)
            img.draft("RGB", (max(1, int(w * k)), max(1, int(h * k))))  # decodifica já reduzido
        img = ImageOps.exif_transpose(img)
        if img.mode in ("I", "I;16", "I;16B", "I;16L", "I;16N"):  # cinza 16 bits: reduz para 8 sem estourar
            img = Image.fromarray((np.asarray(img, dtype=np.uint32) >> 8).clip(0, 255).astype(np.uint8), "L")
        img = img.convert("RGB")
        img.info = {}  # nada de EXIF/GPS/XMP daqui em diante
        return _fit(img, ORIGINAL_MAX_SIDE)
    except PhotoRejected:
        raise
    except Exception as exc:  # arquivo malformado pode estourar ValueError, struct.error etc. no decodificador
        raise PhotoRejected("Não foi possível abrir a imagem. Envie uma foto JPG, PNG, WEBP ou HEIC.") from exc


def _jpeg(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    # 4:4:4: sem subamostragem de cor, a borda da máquina não "vaza" no branco
    # sem optimize=True: com ele o Pillow estoura o buffer em fotos muito granuladas
    img.save(buf, "JPEG", quality=quality, subsampling=0)
    return buf.getvalue()


def _fit(img: Image.Image, max_side: int) -> Image.Image:
    if max(img.size) <= max_side:
        return img
    out = img.copy()
    out.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return out


def _check_quality(img: Image.Image) -> None:
    if min(img.size) < settings.photo_min_side:
        raise PhotoRejected(
            f"Foto pequena demais: o lado menor precisa de pelo menos {settings.photo_min_side} px. "
            "Envie a foto original da câmera."
        )
    probe = _fit(img, STATS_MAX_SIDE)
    mean, sharpness = engine.image_stats(probe.tobytes(), probe.width, probe.height)
    if mean < settings.photo_min_luma:
        raise PhotoRejected("Foto escura demais para mostrar a máquina. Fotografe de dia ou com mais luz.")
    if mean > settings.photo_max_luma:
        raise PhotoRejected("Foto clara demais (estourada). Evite sol direto na lente e fotografe de novo.")
    if sharpness < settings.photo_min_sharpness:
        raise PhotoRejected("Foto borrada. Apoie o celular, espere o foco e fotografe de novo.")


def _mask(segmenter: Segmenter | None, img: Image.Image) -> Image.Image | None:
    if segmenter is None:
        return None
    try:
        mask = segmenter(img)
    except Exception:  # noqa: BLE001 - recorte é melhoria; sem ele a foto ainda sai ajustada
        log.exception("falha no recorte; foto segue só com ajustes")
        return None
    mask = mask.convert("L")
    return mask if mask.size == img.size else mask.resize(img.size, Image.Resampling.BILINEAR)


# Alfa < 64 vira fundo; ≥ 192 vira máquina; entre os dois, transição suave.
# Tira a "névoa" de restos do fundo sem mexer nos pixels da máquina.
_HARDEN = [0 if a < 64 else 255 if a >= 192 else (a - 64) * 255 // 128 for a in range(256)]


def _on_white(adjusted: Image.Image, mask: Image.Image) -> Image.Image | None:
    w, h = adjusted.size
    cov, unc, x0, y0, x1, y1 = engine.mask_stats(mask.tobytes(), w, h)
    if x0 < 0 or not (settings.photo_min_coverage_bps <= cov <= settings.photo_max_coverage_bps):
        return None
    if unc > settings.photo_max_uncertain_bps:
        return None
    flat = engine.composite_white(adjusted.tobytes(), mask.point(_HARDEN).tobytes(), w, h)
    composed = Image.frombytes("RGB", (w, h), flat).crop((x0, y0, x1 + 1, y1 + 1))
    # Máquina inteira, sem redimensionar, centralizada numa tela branca 4:3 com margem.
    bw, bh = composed.size
    margin = max(bw, bh) * 8 // 100
    cw = max(bw + 2 * margin, (bh + 2 * margin) * 4 // 3)
    cw += (4 - cw % 4) % 4
    ch = cw * 3 // 4
    canvas = Image.new("RGB", (cw, ch), (255, 255, 255))
    canvas.paste(composed, ((cw - bw) // 2, (ch - bh) // 2))
    return canvas


def clean_photo(data: bytes) -> bytes:
    """Foto de evidência (laudo de dano): confere que é imagem e regrava sem metadados, sem tratar."""
    with _queue_slot():
        return _jpeg(_open(data), 92)


def treat_photo(data: bytes, segmenter: Segmenter | None) -> TreatedPhoto:
    """Valida e trata a foto. Lança ``PhotoRejected`` com o motivo para o locador."""
    with _queue_slot():
        return _treat(data, segmenter)


@contextmanager
def _queue_slot():
    """Decodificar imagem grande pesa: toda foto passa pela mesma fila de 2 vagas."""
    slots = _slots
    if not slots.acquire(timeout=QUEUE_WAIT_S):
        raise PhotoQueueBusy("Muitas fotos sendo tratadas agora. Tente de novo em alguns segundos.")
    try:
        yield
    finally:
        slots.release()


def _treat(data: bytes, segmenter: Segmenter | None) -> TreatedPhoto:
    img = _open(data)
    _check_quality(img)
    work = _fit(img, WORK_MAX_SIDE)
    adjusted = Image.frombytes(
        "RGB", work.size, engine.honest_adjust(work.tobytes(), work.width, work.height)
    )
    mask = _mask(segmenter, work)
    result = _on_white(adjusted, mask) if mask is not None else None
    treatment = "FUNDO_BRANCO" if result is not None else "AJUSTADA"
    return TreatedPhoto(original_jpeg=_jpeg(img, 95), jpeg=_jpeg(result or adjusted, 88), treatment=treatment)
