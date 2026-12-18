"""Motor de cálculo em Python puro.

Mesma API do módulo C++ ``argila_engine``. É usado quando o módulo compilado não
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
