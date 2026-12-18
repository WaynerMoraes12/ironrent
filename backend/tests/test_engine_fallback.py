import random

import pytest

from app import engine_fallback as eng


def test_haversine_sp_rj():
    d = eng.haversine_km(-23.5505, -46.6333, -22.9068, -43.1729)
    assert d == pytest.approx(360.7, abs=1.0)


def test_haversine_same_point_is_zero():
    assert eng.haversine_km(-10.0, -50.0, -10.0, -50.0) == 0.0


def test_nearest_orders_and_filters():
    # origem: Jundiaí. Candidatos: São Paulo, Curitiba, Campinas
    lats = [-23.5505, -25.4284, -22.9056]
    lons = [-46.6333, -49.2733, -47.0608]
    res = eng.nearest(-23.1857, -46.8978, lats, lons, 300.0, 0)
    assert [i for i, _ in res] == [2, 0]  # Curitiba (> 300 km) fica de fora
    assert res[0][1] < res[1][1]


def test_nearest_k_limits_and_ties_by_index():
    res = eng.nearest(0.0, 0.0, [1.0, 1.0, 2.0], [0.0, 0.0, 0.0], 10_000.0, 2)
    assert [i for i, _ in res] == [0, 1]


def test_size_class_boundaries():
    s, m = 15_000_000, 60_000_000
    assert eng.size_class(15_000_000, s, m) == "PEQUENO"
    assert eng.size_class(15_000_001, s, m) == "MEDIO"
    assert eng.size_class(60_000_000, s, m) == "MEDIO"
    assert eng.size_class(60_000_001, s, m) == "GRANDE"


def test_quote_values():
    assert eng.quote(150_000, 3, 2, 1850) == (900_000, 166_500, 733_500)


def test_quote_rounding_invariant():
    assert eng.quote(333, 1, 1, 1850) == (333, 62, 271)
    rnd = random.Random(42)
    for _ in range(1000):
        sub, fee, pay = eng.quote(rnd.randint(1, 10**7), rnd.randint(1, 60), rnd.randint(1, 5), rnd.choice([1600, 1850, 2100]))
        assert fee + pay == sub
        assert fee >= 0 and pay >= 0


def test_quote_rejects_invalid():
    with pytest.raises(ValueError):
        eng.quote(-1, 1, 1, 1600)
    with pytest.raises(ValueError):
        eng.quote(100, 0, 1, 1600)


def test_damage_amount():
    assert eng.damage_amount(20_000_000, [2500, 1000]) == 7_000_000
    assert eng.damage_amount(20_000_000, []) == 0
    with pytest.raises(ValueError):
        eng.damage_amount(20_000_000, [10001])
    with pytest.raises(ValueError):
        eng.damage_amount(20_000_000, [-1])


def test_free_units_windows_and_bookings():
    free = eng.free_units(2, [(10, 20)], [(12, 14, 1), (13, 13, 1)], 9, 15)
    assert free == [0, 2, 2, 1, 0, 1, 2]


def test_free_units_never_negative():
    assert eng.free_units(1, [(1, 5)], [(1, 5, 1), (2, 2, 1)], 1, 3) == [0, 0, 0]


def test_fits():
    windows = [(10, 20)]
    bookings = [(12, 14, 1)]
    assert eng.fits(2, windows, bookings, 12, 14, 1) is True
    assert eng.fits(2, windows, bookings, 12, 14, 2) is False
    assert eng.fits(2, windows, bookings, 18, 22, 1) is False  # sai da janela
    assert eng.fits(2, windows, bookings, 15, 14, 1) is False  # fim < início
    assert eng.fits(2, windows, bookings, 15, 16, 0) is False
