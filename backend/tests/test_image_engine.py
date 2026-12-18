"""Operações de imagem do motor (fundo branco honesto). Rodam contra o motor ativo."""

import pytest

from app import engine


def rgb(pixels: list[tuple[int, int, int]]) -> bytes:
    return bytes(c for p in pixels for c in p)


def test_image_stats_flat_image_has_zero_sharpness():
    w, h = 6, 5
    mean, sharp = engine.image_stats(rgb([(100, 100, 100)] * (w * h)), w, h)
    assert mean == pytest.approx(100.0)  # (77+150+29)*100 >> 8
    assert sharp == 0.0


def test_image_stats_luma_uses_integer_weights():
    mean, _ = engine.image_stats(rgb([(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)]), 2, 2)
    # (77*255)>>8=76, (150*255)>>8=149, (29*255)>>8=28, (256*255)>>8=255
    assert mean == pytest.approx((76 + 149 + 28 + 255) / 4)


def test_image_stats_checkerboard_is_sharp():
    w, h = 8, 8
    px = [(255, 255, 255) if (x + y) % 2 else (0, 0, 0) for y in range(h) for x in range(w)]
    _, sharp = engine.image_stats(rgb(px), w, h)
    # Laplaciano no interior alterna ±4*255 → variância (1020)^2
    assert sharp == pytest.approx(1020.0**2)


def lut(v: int, lo: int, hi: int) -> int:
    """Fórmula do plano (Task 14)."""
    return 0 if v < lo else min(255, ((v - lo) * 255 + (hi - lo) // 2) // (hi - lo))


def test_honest_adjust_stretches_dull_gray_image_and_keeps_it_gray():
    # 60..180: preto vai até no máx. 24 (lo=24); branco do canal mais alto (180) vira 255
    px = [(v, v, v) for v in range(60, 181)]
    out = engine.honest_adjust(rgb(px), len(px), 1)
    assert list(out[0::3]) == [lut(v, 24, 180) for v in range(60, 181)]
    assert out[0::3] == out[1::3] == out[2::3]  # cinza continua cinza


def test_honest_adjust_exposure_gain_is_limited():
    # tudo em 10..60: o branco fica a pelo menos 96 níveis do preto → ganho máx. 255/96 ≈ 2,66
    px = [(v, v, v) for v in range(10, 61)]
    out = engine.honest_adjust(rgb(px), len(px), 1)
    assert list(out[0::3]) == [lut(v, 10, 106) for v in range(10, 61)]
    assert max(out) < 255


def test_honest_adjust_keeps_full_range_image_unchanged():
    px = [(0, 0, 0)] * 100 + [(255, 255, 255)] * 100 + [(v, v, v) for v in range(256)]
    out = engine.honest_adjust(rgb(px), len(px), 1)
    assert out == rgb(px)


def test_honest_adjust_white_balance_is_per_channel_but_limited():
    # R e G ocupam 100..150, B ocupa 0..255: topo comum = 254 (B);
    # R/G não podem ficar abaixo de 85% do topo → hi = 215 (correção de cor limitada)
    px = [(100 + i % 51, 100 + i % 51, i) for i in range(256)]
    out = engine.honest_adjust(rgb(px), 256, 1)
    assert list(out[0::3]) == [lut(100 + i % 51, 24, 215) for i in range(256)]
    # B: n=256, corte=1 → lo=1, hi=254
    assert list(out[2::3]) == [lut(i, 1, 254) for i in range(256)]


def test_honest_adjust_does_not_change_machine_color():
    # foto toda amarela: o balanço de branco limitado não "neutraliza" o amarelo
    out = engine.honest_adjust(rgb([(230, 190, 40)] * 1000), 1000, 1)
    r, g, b = out[0], out[1], out[2]
    assert (r, g, b) == (255, lut(190, 24, 195), lut(40, 24, 195))
    assert r > g > 200 > 60 > b  # continua amarelo


def test_honest_adjust_ignores_isolated_outliers():
    # 1000 pixels em 80..120 e 2 pixels extremos: os extremos ficam fora do percentil
    px = [(80 + i % 41,) * 3 for i in range(1000)] + [(0, 0, 0), (255, 255, 255)]
    out = engine.honest_adjust(rgb(px), len(px), 1)
    assert out[0] == lut(80, 24, 120)


def test_mask_stats_coverage_uncertainty_and_bbox():
    w, h = 10, 10
    alpha = bytearray(w * h)
    for y in range(2, 6):
        for x in range(3, 8):
            alpha[y * w + x] = 255
    alpha[0] = 100  # incerto
    cov, unc, x0, y0, x1, y1 = engine.mask_stats(bytes(alpha), w, h)
    assert cov == 20 * 10000 // 100
    assert unc == 1 * 10000 // 21
    assert (x0, y0, x1, y1) == (3, 2, 7, 5)


def test_mask_stats_empty_mask():
    assert engine.mask_stats(bytes(16), 4, 4) == (0, 0, -1, -1, -1, -1)


def test_composite_white_blends_by_alpha():
    out = engine.composite_white(rgb([(10, 20, 30), (10, 20, 30), (200, 0, 0)]), bytes([255, 0, 128]), 3, 1)
    assert out[:3] == bytes([10, 20, 30])
    assert out[3:6] == bytes([255, 255, 255])
    assert out[6:] == bytes([(200 * 128 + 255 * 127 + 127) // 255, (255 * 127 + 127) // 255, (255 * 127 + 127) // 255])


@pytest.mark.parametrize(
    "call",
    [
        lambda: engine.image_stats(b"\x00" * 5, 2, 1),
        lambda: engine.honest_adjust(b"\x00" * 5, 2, 1),
        lambda: engine.mask_stats(b"\x00" * 3, 2, 1),
        lambda: engine.composite_white(b"\x00" * 6, b"\x00", 2, 1),
        lambda: engine.image_stats(b"", 0, 0),
    ],
)
def test_wrong_buffer_size_raises_value_error(call):
    with pytest.raises(ValueError):
        call()
