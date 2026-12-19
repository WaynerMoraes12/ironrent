#pragma once

#include <cstdint>
#include <string>
#include <tuple>

namespace ironrent {

// Operações de imagem para as fotos do anúncio. Só ajustes globais e
// composição sobre branco: nada é retocado localmente na máquina.
// Buffers: RGB intercalado (3·w·h bytes) ou alfa (w·h bytes), em std::string.
// Tamanho que não confere lança std::invalid_argument.

// (luma média, nitidez = variância do Laplaciano 4-vizinhos no interior).
// Luma = (77R + 150G + 29B) >> 8.
std::tuple<double, double> image_stats(const std::string& rgb, std::int64_t width,
                                       std::int64_t height);

// Níveis globais (a mesma curva para a imagem inteira), com corte de 0,5% em
// cada ponta do histograma: preto ≤ 24; exposição com ganho ≤ 255/96 ≈ 2,66;
// balanço de branco limitado (branco de cada canal ≥ 85% do canal mais alto).
std::string honest_adjust(const std::string& rgb, std::int64_t width, std::int64_t height);

// (cobertura de alfa ≥ 128 em bps, borda incerta 32 ≤ alfa < 224 sobre alfa ≥ 32
// em bps, x0, y0, x1, y1 da área sólida; −1 se vazia).
std::tuple<std::int64_t, std::int64_t, std::int64_t, std::int64_t, std::int64_t, std::int64_t>
mask_stats(const std::string& alpha, std::int64_t width, std::int64_t height);

// Compõe sobre branco: (c·a + 255·(255 − a) + 127) / 255.
std::string composite_white(const std::string& rgb, const std::string& alpha,
                            std::int64_t width, std::int64_t height);

}  // namespace ironrent
