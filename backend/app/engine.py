"""Fachada do motor de cálculo.

Usa o módulo C++ ``ironrent_engine`` quando ele está instalado; caso contrário,
o fallback em Python puro, com a mesma API. ``ENGINE_NAME`` diz qual está ativo.
"""

from __future__ import annotations

import os

try:
    if os.environ.get("IRONRENT_FORCE_PY_ENGINE") == "1":
        raise ImportError("fallback Python forçado por IRONRENT_FORCE_PY_ENGINE")
    import ironrent_engine as _impl

    ENGINE_NAME = "cpp"
except ImportError:  # pragma: no cover - depende do ambiente
    from . import engine_fallback as _impl

    ENGINE_NAME = "python"

haversine_km = _impl.haversine_km
nearest = _impl.nearest
size_class = _impl.size_class
quote = _impl.quote
damage_amount = _impl.damage_amount
free_units = _impl.free_units
fits = _impl.fits
image_stats = _impl.image_stats
honest_adjust = _impl.honest_adjust
mask_stats = _impl.mask_stats
composite_white = _impl.composite_white

__all__ = [
    "ENGINE_NAME",
    "haversine_km",
    "nearest",
    "size_class",
    "quote",
    "damage_amount",
    "free_units",
    "fits",
    "image_stats",
    "honest_adjust",
    "mask_stats",
    "composite_white",
]
