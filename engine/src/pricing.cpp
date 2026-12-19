#include "ironrent/pricing.hpp"

#include <stdexcept>

namespace ironrent {

namespace {
std::int64_t apply_bps(std::int64_t amount, std::int64_t bps) {
    return (amount * bps + kBpsDenominator / 2) / kBpsDenominator;
}
}  // namespace

std::string size_class(std::int64_t declared_value_cents, std::int64_t small_max,
                       std::int64_t medium_max) {
    if (declared_value_cents <= small_max) return "PEQUENO";
    if (declared_value_cents <= medium_max) return "MEDIO";
    return "GRANDE";
}

std::tuple<std::int64_t, std::int64_t, std::int64_t> quote(std::int64_t daily_rate_cents,
                                                           std::int64_t days,
                                                           std::int64_t units,
                                                           std::int64_t fee_bps) {
    if (daily_rate_cents < 0 || days < 1 || units < 1 || fee_bps < 0 ||
        fee_bps > kBpsDenominator) {
        throw std::invalid_argument("parâmetros de cotação inválidos");
    }
    const std::int64_t subtotal = daily_rate_cents * days * units;
    const std::int64_t fee = apply_bps(subtotal, fee_bps);
    return {subtotal, fee, subtotal - fee};
}

std::int64_t damage_amount(std::int64_t declared_value_cents,
                           const std::vector<std::int64_t>& pcts_bps) {
    if (declared_value_cents < 0) throw std::invalid_argument("valor declarado inválido");
    std::int64_t total = 0;
    for (const auto pct : pcts_bps) {
        if (pct < 0 || pct > kBpsDenominator) {
            throw std::invalid_argument("percentual de dano deve estar entre 0 e 10000 bps");
        }
        total += apply_bps(declared_value_cents, pct);
    }
    return total;
}

}  // namespace ironrent
