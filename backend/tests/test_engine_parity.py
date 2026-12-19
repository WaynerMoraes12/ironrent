"""Paridade: o motor C++ precisa dar exatamente os mesmos resultados do fallback Python."""

import random

import pytest

from app import engine_fallback as py

cpp = pytest.importorskip("ironrent_engine")

N = 500


@pytest.fixture
def rnd():
    return random.Random(2026)


def test_haversine_parity(rnd):
    for _ in range(N):
        args = (rnd.uniform(-34, 5), rnd.uniform(-74, -34), rnd.uniform(-34, 5), rnd.uniform(-74, -34))
        assert cpp.haversine_km(*args) == pytest.approx(py.haversine_km(*args), rel=1e-9, abs=1e-9)


def test_nearest_parity(rnd):
    for _ in range(50):
        n = rnd.randint(0, 40)
        lats = [rnd.uniform(-34, 5) for _ in range(n)]
        lons = [rnd.uniform(-74, -34) for _ in range(n)]
        args = (rnd.uniform(-34, 5), rnd.uniform(-74, -34), lats, lons, rnd.uniform(50, 3000), rnd.randint(0, 10))
        a, b = cpp.nearest(*args), py.nearest(*args)
        assert [i for i, _ in a] == [i for i, _ in b]
        assert [d for _, d in a] == pytest.approx([d for _, d in b], rel=1e-9)


def test_size_class_parity(rnd):
    for _ in range(N):
        v = rnd.randint(0, 200_000_000)
        assert cpp.size_class(v, 15_000_000, 60_000_000) == py.size_class(v, 15_000_000, 60_000_000)


def test_quote_parity(rnd):
    for _ in range(N):
        args = (rnd.randint(0, 10**8), rnd.randint(1, 365), rnd.randint(1, 20), rnd.choice([1600, 1850, 2100, 0, 10000]))
        assert tuple(cpp.quote(*args)) == py.quote(*args)


def test_quote_errors_parity():
    for args in [(-1, 1, 1, 1600), (100, 0, 1, 1600), (100, 1, 0, 1600), (100, 1, 1, 10001)]:
        with pytest.raises(ValueError):
            py.quote(*args)
        with pytest.raises(ValueError):
            cpp.quote(*args)


def test_damage_parity(rnd):
    for _ in range(N):
        v = rnd.randint(0, 10**9)
        pcts = [rnd.randint(0, 10000) for _ in range(rnd.randint(0, 5))]
        assert cpp.damage_amount(v, pcts) == py.damage_amount(v, pcts)
    with pytest.raises(ValueError):
        cpp.damage_amount(100, [10001])


def test_calendar_parity(rnd):
    for _ in range(N):
        total = rnd.randint(1, 5)
        windows = []
        for _ in range(rnd.randint(0, 3)):
            s = rnd.randint(0, 60)
            windows.append((s, s + rnd.randint(0, 30)))
        bookings = []
        for _ in range(rnd.randint(0, 6)):
            s = rnd.randint(0, 80)
            bookings.append((s, s + rnd.randint(0, 10), rnd.randint(1, 3)))
        start = rnd.randint(0, 80)
        end = start + rnd.randint(-2, 20)
        units = rnd.randint(0, 4)
        assert list(cpp.free_units(total, windows, bookings, start, end)) == py.free_units(total, windows, bookings, start, end)
        assert cpp.fits(total, windows, bookings, start, end, units) == py.fits(total, windows, bookings, start, end, units)


def _image(rnd, w, h, lo=0, hi=255):
    return bytes(rnd.randint(lo, hi) for _ in range(3 * w * h))


def test_image_ops_parity(rnd):
    for _ in range(40):
        w, h = rnd.randint(1, 40), rnd.randint(1, 30)
        lo = rnd.randint(0, 120)
        img = _image(rnd, w, h, lo, rnd.randint(lo, 255))
        alpha = bytes(rnd.choice((0, 0, 255, 255, rnd.randint(0, 255))) for _ in range(w * h))
        assert cpp.image_stats(img, w, h) == py.image_stats(img, w, h)
        assert cpp.honest_adjust(img, w, h) == py.honest_adjust(img, w, h)
        assert cpp.mask_stats(alpha, w, h) == py.mask_stats(alpha, w, h)
        assert cpp.composite_white(img, alpha, w, h) == py.composite_white(img, alpha, w, h)


def test_image_ops_return_bytes():
    out = cpp.honest_adjust(b"\x10\x20\x30", 1, 1)
    assert isinstance(out, bytes) and len(out) == 3
