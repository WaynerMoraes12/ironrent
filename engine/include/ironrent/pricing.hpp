#pragma once

#include <cstdint>
#include <string>
#include <tuple>
#include <vector>

namespace ironrent {

// Dinheiro em centavos; percentuais em basis points (10000 = 100%).
constexpr std::int64_t kBpsDenominator = 10000;

// "PEQUENO", "MEDIO" ou "GRANDE" conforme o valor declarado do equipamento.
std::string size_class(std::int64_t declared_value_cents, std::int64_t small_max,
                       std::int64_t medium_max);

// (subtotal, taxa da plataforma, repasse ao locador). Arredonda a taxa meio
// para cima e garante taxa + repasse == subtotal. Lança std::invalid_argument.
std::tuple<std::int64_t, std::int64_t, std::int64_t> quote(std::int64_t daily_rate_cents,
                                                           std::int64_t days,
                                                           std::int64_t units,
                                                           std::int64_t fee_bps);

// Soma, por unidade danificada, de pct × valor declarado.
std::int64_t damage_amount(std::int64_t declared_value_cents,
                           const std::vector<std::int64_t>& pcts_bps);

}  // namespace ironrent
