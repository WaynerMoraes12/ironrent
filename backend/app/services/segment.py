"""Recorte da máquina (máscara de primeiro plano) com rembg, se instalado.

rembg é opcional (``pip install ./backend[recorte]``). Sem ele, ou com
``IRONRENT_RECORTE=0``, ``get_segmenter`` devolve ``None`` e as fotos saem só
com os ajustes globais, sem trocar o fundo.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from functools import lru_cache

from PIL import Image

log = logging.getLogger(__name__)

# Recebe a foto RGB e devolve a máscara "L" do mesmo tamanho (255 = máquina).
Segmenter = Callable[[Image.Image], Image.Image]

MODEL = os.environ.get("IRONRENT_RECORTE_MODELO", "isnet-general-use")
_loading = threading.Lock()  # carregar o modelo uma vez só, mesmo com pedidos simultâneos


@lru_cache(maxsize=1)
def _rembg_segmenter() -> Segmenter | None:
    if os.environ.get("IRONRENT_RECORTE", "1") == "0":
        return None
    try:
        from rembg import new_session, remove
    except ImportError:
        log.info("rembg não instalado: fotos sem troca de fundo")
        return None
    try:
        session = new_session(MODEL)
    except Exception:  # noqa: BLE001 - sem modelo, as fotos ainda saem ajustadas
        log.exception("modelo de recorte %s não carregou: fotos sem troca de fundo", MODEL)
        return None
    lock = threading.Lock()  # a sessão ONNX é compartilhada; uma foto por vez

    def segment(img: Image.Image) -> Image.Image:
        with lock:
            return remove(img, session=session, only_mask=True).convert("L")

    return segment


def get_segmenter() -> Segmenter | None:
    """Dependência FastAPI (substituída nos testes por um segmentador falso)."""
    with _loading:
        return _rembg_segmenter()


def warm_up() -> None:
    """Carrega o modelo em segundo plano ao subir a API (pode levar um minuto)."""
    threading.Thread(target=get_segmenter, name="recorte-warm-up", daemon=True).start()
