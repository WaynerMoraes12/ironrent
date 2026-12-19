#pragma once

#include <cstdint>
#include <tuple>
#include <utility>
#include <vector>

namespace ironrent {

// Dias são ordinais inteiros; todos os intervalos são inclusivos.
using Window = std::pair<std::int64_t, std::int64_t>;
using Booking = std::tuple<std::int64_t, std::int64_t, std::int64_t>;  // início, fim, unidades

// Unidades livres em cada dia de [start, end]. Dia fora de toda janela = 0.
std::vector<std::int64_t> free_units(std::int64_t total_units, const std::vector<Window>& windows,
                                     const std::vector<Booking>& bookings, std::int64_t start,
                                     std::int64_t end);

// true se o intervalo é válido e há `units` livres em todos os dias.
bool fits(std::int64_t total_units, const std::vector<Window>& windows,
          const std::vector<Booking>& bookings, std::int64_t start, std::int64_t end,
          std::int64_t units);

}  // namespace ironrent
