# Benchmark do motor: C++ contra Python

O backend usa o motor C++ (`ironrent_engine`, pybind11) quando ele está instalado e cai para a versão em Python com a mesma API quando não está. As imagens, no Python, já usam numpy: a comparação é contra Python bem escrito, não contra laço puro.

| Cenário | Tamanho | Python | C++ | C++ mais rápido |
|---|---|---:|---:|---:|
| Busca por proximidade | 50 mil máquinas, raio 300 km, 50 mais próximas | 94,6 ms | 4,8 ms | 19,7× |
| Calendário de unidades livres | 90 dias, 400 reservas, repetido 200 vezes | 26,8 ms | 12,9 ms | 2,1× |
| Cotação (taxa e repasse) | 100 mil cotações | 103,3 ms | 95,4 ms | 1,1× |
| Foto: ajuste de luz e cor | foto de 12 MP (4000x3000) | 480,0 ms | 144,5 ms | 3,3× |
| Foto: fundo branco | foto de 12 MP com máscara | 830,5 ms | 133,9 ms | 6,2× |

Medido em Windows 11, AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, Python 3.13.15. Mediana de várias rodadas depois de um aquecimento. Os dois motores devolvem o mesmo resultado em todos os cenários (bit a bit nas fotos; distâncias com diferença relativa abaixo de 1e-9). O script confere antes de medir.

## O que os números dizem

- **O C++ ganha onde há muito dado por chamada.** A busca percorre 50 mil coordenadas numa chamada só, e as fotos têm 36 milhões de bytes. É ali que o laço nativo, sem objetos Python, faz diferença.
- **Na cotação, empata.** Cada cotação é uma conta pequena; o custo de atravessar a fronteira Python → C++ (converter argumentos, criar a tupla de volta) é do tamanho da própria conta. Ela fica no motor pela regra de arredondamento única, testada nos dois lados, não pela velocidade.
- **numpy já é rápido, e o C++ ainda ganha** nas fotos porque faz o ajuste em uma passada, sem os arrays intermediários que o numpy cria a cada operação.
- **Sem o motor compilado, nada quebra.** O fallback em Python tem a mesma API e o mesmo resultado; o CI roda a suíte inteira com cada um dos dois.

Para repetir: `cd backend && python ../engine/bench/bench.py --write`
