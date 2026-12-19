"""Motor de cálculo em Python puro.

Mesma API do módulo C++ ``ironrent_engine``. É usado quando o módulo compilado não
está disponível e serve de referência nos testes de paridade.

Convenções: dinheiro em centavos (int), percentuais em basis points (10000 = 100%),
dias como ordinais inteiros (``date.toordinal()``), intervalos inclusivos.
"""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0088
BPS_DENOMINATOR = 10_000


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def nearest(
    lat: float, lon: float, lats: list[float], lons: list[float], max_km: float, k: int
) -> list[tuple[int, float]]:
    if len(lats) != len(lons):
        raise ValueError("lats e lons precisam ter o mesmo tamanho")
    found = []
    for i, (la, lo) in enumerate(zip(lats, lons)):
        d = haversine_km(lat, lon, la, lo)
        if d <= max_km:
            found.append((i, d))
    found.sort(key=lambda t: (t[1], t[0]))
    return found if k <= 0 else found[:k]


def size_class(declared_value_cents: int, small_max: int, medium_max: int) -> str:
    if declared_value_cents <= small_max:
        return "PEQUENO"
    if declared_value_cents <= medium_max:
        return "MEDIO"
    return "GRANDE"


def _apply_bps(amount: int, bps: int) -> int:
    return (amount * bps + BPS_DENOMINATOR // 2) // BPS_DENOMINATOR


def quote(daily_rate_cents: int, days: int, units: int, fee_bps: int) -> tuple[int, int, int]:
    if daily_rate_cents < 0 or days < 1 or units < 1 or not 0 <= fee_bps <= BPS_DENOMINATOR:
        raise ValueError("parâmetros de cotação inválidos")
    subtotal = daily_rate_cents * days * units
    fee = _apply_bps(subtotal, fee_bps)
    return subtotal, fee, subtotal - fee


def damage_amount(declared_value_cents: int, pcts_bps: list[int]) -> int:
    if declared_value_cents < 0:
        raise ValueError("valor declarado inválido")
    total = 0
    for pct in pcts_bps:
        if not 0 <= pct <= BPS_DENOMINATOR:
            raise ValueError("percentual de dano deve estar entre 0 e 10000 bps")
        total += _apply_bps(declared_value_cents, pct)
    return total


def free_units(
    total_units: int,
    windows: list[tuple[int, int]],
    bookings: list[tuple[int, int, int]],
    start: int,
    end: int,
) -> list[int]:
    if end < start:
        return []
    n = end - start + 1
    open_diff = [0] * (n + 1)
    for ws, we in windows:
        a, b = max(ws, start), min(we, end)
        if a <= b:
            open_diff[a - start] += 1
            open_diff[b - start + 1] -= 1
    used_diff = [0] * (n + 1)
    for bs, be, units in bookings:
        a, b = max(bs, start), min(be, end)
        if a <= b:
            used_diff[a - start] += units
            used_diff[b - start + 1] -= units
    result = []
    open_count = used = 0
    for i in range(n):
        open_count += open_diff[i]
        used += used_diff[i]
        result.append(max(0, total_units - used) if open_count > 0 else 0)
    return result


def fits(
    total_units: int,
    windows: list[tuple[int, int]],
    bookings: list[tuple[int, int, int]],
    start: int,
    end: int,
    units: int,
) -> bool:
    if end < start or units < 1:
        return False
    return min(free_units(total_units, windows, bookings, start, end)) >= units


# ---------- Imagem (fotos do anúncio) ----------
# Buffers: RGB intercalado (3·w·h bytes) ou alfa (w·h bytes). Tudo em inteiros
# para o resultado ser idêntico, bit a bit, ao do motor C++.

import numpy as _np  # noqa: E402

PERCENTILE_BPS = 50  # corte de 0,5% em cada ponta do histograma
MAX_LO = 24  # o ponto de preto nunca sobe acima disto
MIN_SPAN = 96  # branco a ≥ 96 níveis do preto: ganho de exposição máx. 255/96 ≈ 2,66
WB_FLOOR_PCT = 85  # balanço de branco: nenhum canal corrigido mais que 15% em relação ao mais alto
ALPHA_SOLID = 128
ALPHA_FAINT = 32
ALPHA_SURE = 224


def _check(buf: bytes, width: int, height: int, channels: int) -> int:
    if width < 1 or height < 1 or len(buf) != width * height * channels:
        raise ValueError("tamanho do buffer não confere com largura × altura")
    return width * height


def _luma(rgb: bytes, width: int, height: int) -> _np.ndarray:
    a = _np.frombuffer(rgb, dtype=_np.uint8).reshape(height, width, 3).astype(_np.int64)
    return (77 * a[..., 0] + 150 * a[..., 1] + 29 * a[..., 2]) >> 8


def image_stats(rgb: bytes, width: int, height: int) -> tuple[float, float]:
    n = _check(rgb, width, height, 3)
    y = _luma(rgb, width, height)
    mean = int(y.sum()) / n
    if width < 3 or height < 3:
        return mean, 0.0
    lap = 4 * y[1:-1, 1:-1] - y[:-2, 1:-1] - y[2:, 1:-1] - y[1:-1, :-2] - y[1:-1, 2:]
    m = lap.size
    s, ss = int(lap.sum()), int((lap * lap).sum())
    return mean, ss / m - (s / m) ** 2


def _percentiles(hist: list[int], n: int) -> tuple[int, int]:
    cut = n * PERCENTILE_BPS // BPS_DENOMINATOR
    lo, acc = 255, 0
    for v in range(256):
        acc += hist[v]
        if acc > cut:
            lo = v
            break
    hi, acc = 0, 0
    for v in range(255, -1, -1):
        acc += hist[v]
        if acc > cut:
            hi = v
            break
    return lo, hi


def _lut(lo: int, hi: int) -> list[int]:
    span = hi - lo
    return [0 if v < lo else min(255, ((v - lo) * 255 + span // 2) // span) for v in range(256)]


def honest_adjust(rgb: bytes, width: int, height: int) -> bytes:
    """Níveis globais: exposição (ganho ≤ 2,66) e balanço de branco limitado a 15% por canal.

    Corte de 0,5% em cada ponta do histograma. A mesma curva vale para a imagem inteira.
    """
    n = _check(rgb, width, height, 3)
    a = _np.frombuffer(rgb, dtype=_np.uint8).reshape(n, 3)
    levels = [_percentiles(_np.bincount(a[:, c], minlength=256).tolist(), n) for c in range(3)]
    top = max(hi for _, hi in levels)
    out = _np.empty_like(a)
    for c, (lo, hi) in enumerate(levels):
        lo = min(lo, MAX_LO)
        hi = max(hi, top * WB_FLOOR_PCT // 100, lo + MIN_SPAN)
        out[:, c] = _np.array(_lut(lo, hi), dtype=_np.uint8)[a[:, c]]
    return out.tobytes()


def mask_stats(alpha: bytes, width: int, height: int) -> tuple[int, int, int, int, int, int]:
    """(cobertura em bps, borda incerta em bps, x0, y0, x1, y1 da área sólida; −1 se vazia)."""
    n = _check(alpha, width, height, 1)
    a = _np.frombuffer(alpha, dtype=_np.uint8).reshape(height, width)
    solid = a >= ALPHA_SOLID
    visible = int((a >= ALPHA_FAINT).sum())
    uncertain = int(((a >= ALPHA_FAINT) & (a < ALPHA_SURE)).sum())
    count = int(solid.sum())
    coverage = count * BPS_DENOMINATOR // n
    unc = uncertain * BPS_DENOMINATOR // visible if visible else 0
    if count == 0:
        return coverage, unc, -1, -1, -1, -1
    ys, xs = _np.nonzero(solid)
    return coverage, unc, int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def composite_white(rgb: bytes, alpha: bytes, width: int, height: int) -> bytes:
    n = _check(rgb, width, height, 3)
    _check(alpha, width, height, 1)
    c = _np.frombuffer(rgb, dtype=_np.uint8).reshape(n, 3).astype(_np.int32)
    a = _np.frombuffer(alpha, dtype=_np.uint8).astype(_np.int32)[:, None]
    return ((c * a + 255 * (255 - a) + 127) // 255).astype(_np.uint8).tobytes()
