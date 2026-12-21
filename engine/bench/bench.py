"""Benchmark: motor C++ (ironrent_engine) contra o fallback em Python (numpy nas imagens).

Mede cenários do produto com tamanhos reais, confere que os dois dão o MESMO resultado e escreve
uma tabela em Markdown. Rode da pasta backend, com o motor compilado instalado:

    python ../engine/bench/bench.py            # imprime a tabela
    python ../engine/bench/bench.py --write    # também grava docs/benchmark.md
"""

from __future__ import annotations

import platform
import random
import statistics
import sys
import time
from pathlib import Path

import ironrent_engine as cpp

from app import engine_fallback as py

ROOT = Path(__file__).resolve().parents[2]
rng = random.Random(42)


def timeit(fn, repeat: int) -> float:
    """Mediana em milissegundos (depois de uma rodada de aquecimento)."""
    fn()
    runs = []
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        runs.append((time.perf_counter() - t) * 1000)
    return statistics.median(runs)


def scenarios():
    # 1) Busca: 50 mil máquinas espalhadas pelo Brasil, obra em Jundiaí, raio de 300 km, 50 mais próximas.
    n = 50_000
    lats = [rng.uniform(-33.7, 5.2) for _ in range(n)]
    lons = [rng.uniform(-73.9, -34.8) for _ in range(n)]
    yield ("Busca por proximidade", "50 mil máquinas, raio 300 km, 50 mais próximas",
           lambda m: m.nearest(-23.186, -46.884, lats, lons, 300.0, 50), 15)

    # 2) Calendário: régua de 90 dias de uma máquina com 8 unidades, 400 reservas e 6 janelas.
    windows = [(738000 + i * 60, 738000 + i * 60 + 45) for i in range(6)]
    bookings = [(s, s + rng.randint(0, 20), rng.randint(1, 3)) for s in (rng.randint(738000, 738360) for _ in range(400))]
    yield ("Calendário de unidades livres", "90 dias, 400 reservas, repetido 200 vezes",
           lambda m: [m.free_units(8, windows, bookings, 738100, 738189) for _ in range(200)], 15)

    # 3) Orçamento: 100 mil cotações (taxa por porte, arredondamento meio para cima).
    quotes = [(rng.randint(20_000, 900_000), rng.randint(1, 60), rng.randint(1, 4), rng.choice((2100, 1850, 1600)))
              for _ in range(100_000)]
    yield ("Cotação (taxa e repasse)", "100 mil cotações",
           lambda m: [m.quote(*q) for q in quotes], 7)

    # 4) Fotos: ajuste honesto de luz/cor e montagem sobre fundo branco numa foto de 12 MP do celular.
    w, h = 4000, 3000
    rgb = bytes(rng.getrandbits(8) for _ in range(256)) * (w * h * 3 // 256)
    alpha = bytes((x * 7) % 256 for x in range(256)) * (w * h // 256)
    yield ("Foto: ajuste de luz e cor", "foto de 12 MP (4000x3000)",
           lambda m: m.honest_adjust(rgb, w, h), 7)
    yield ("Foto: fundo branco", "foto de 12 MP com máscara",
           lambda m: m.composite_white(rgb, alpha, w, h), 7)


def br(x: float) -> str:
    """1234.5 -> "1.234,5" """
    return f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def same(a, b) -> bool:
    """Igual, exceto distâncias em ponto flutuante: mesma ordem e diferença relativa < 1e-9 (como nos testes de paridade)."""
    if isinstance(a, list) and a and isinstance(a[0], tuple) and isinstance(a[0][1], float):
        return [i for i, _ in a] == [i for i, _ in b] and all(abs(x - y) <= 1e-9 * max(abs(x), 1) for (_, x), (_, y) in zip(a, b))
    return a == b


def main() -> None:
    rows = []
    for name, size, fn, repeat in scenarios():
        if not same(fn(cpp), fn(py)):
            sys.exit(f"RESULTADOS DIFERENTES em {name}: o benchmark não vale nada assim")
        t_cpp, t_py = timeit(lambda: fn(cpp), repeat), timeit(lambda: fn(py), repeat)
        rows.append((name, size, t_py, t_cpp, t_py / t_cpp))
        print(f"{name:32} python {t_py:9.2f} ms   c++ {t_cpp:9.2f} ms   {t_py / t_cpp:6.1f}x", flush=True)

    cpu = platform.processor() or platform.machine()
    table = [
        "| Cenário | Tamanho | Python | C++ | C++ mais rápido |",
        "|---|---|---:|---:|---:|",
        *(f"| {n} | {s} | {br(p)} ms | {br(c)} ms | {br(x)}× |" for n, s, p, c, x in rows),
    ]
    note = (f"Medido em {platform.system()} {platform.release()}, {cpu}, Python {platform.python_version()}. "
            "Mediana de várias rodadas depois de um aquecimento. Os dois motores devolvem o mesmo resultado em todos os "
            "cenários (bit a bit nas fotos; distâncias com diferença relativa abaixo de 1e-9). O script confere antes de medir.")
    print("\n" + "\n".join(table) + "\n\n" + note)
    if "--write" in sys.argv:
        out = ROOT / "docs" / "benchmark.md"
        out.write_text(
            "# Benchmark do motor: C++ contra Python\n\n"
            "O backend usa o motor C++ (`ironrent_engine`, pybind11) quando ele está instalado e cai para a "
            "versão em Python com a mesma API quando não está. As imagens, no Python, já usam numpy: a "
            "comparação é contra Python bem escrito, não contra laço puro.\n\n"
            + "\n".join(table) + "\n\n" + note + "\n\n"
            "## O que os números dizem\n\n"
            "- **O C++ ganha onde há muito dado por chamada.** A busca percorre 50 mil coordenadas numa chamada só, e "
            "as fotos têm 36 milhões de bytes. É ali que o laço nativo, sem objetos Python, faz diferença.\n"
            "- **Na cotação, empata.** Cada cotação é uma conta pequena; o custo de atravessar a fronteira "
            "Python → C++ (converter argumentos, criar a tupla de volta) é do tamanho da própria conta. "
            "Ela fica no motor pela regra de arredondamento única, testada nos dois lados, não pela velocidade.\n"
            "- **numpy já é rápido, e o C++ ainda ganha** nas fotos porque faz o ajuste em uma passada, sem os "
            "arrays intermediários que o numpy cria a cada operação.\n"
            "- **Sem o motor compilado, nada quebra.** O fallback em Python tem a mesma API e o mesmo resultado; "
            "o CI roda a suíte inteira com cada um dos dois.\n\n"
            "Para repetir: `cd backend && python ../engine/bench/bench.py --write`\n",
            encoding="utf-8", newline="\n",
        )
        print(f"\ngravado em {out}")


if __name__ == "__main__":
    main()
