#include "ironrent/calendar.hpp"

#include <algorithm>

namespace ironrent {

// Arrays de diferença: O(janelas + reservas + dias).
std::vector<std::int64_t> free_units(std::int64_t total_units, const std::vector<Window>& windows,
                                     const std::vector<Booking>& bookings, std::int64_t start,
                                     std::int64_t end) {
    if (end < start) return {};
    const auto n = static_cast<std::size_t>(end - start + 1);
    std::vector<std::int64_t> open_diff(n + 1, 0);
    std::vector<std::int64_t> used_diff(n + 1, 0);

    for (const auto& [ws, we] : windows) {
        const auto a = std::max(ws, start);
        const auto b = std::min(we, end);
        if (a <= b) {
            open_diff[static_cast<std::size_t>(a - start)] += 1;
            open_diff[static_cast<std::size_t>(b - start + 1)] -= 1;
        }
    }
    for (const auto& [bs, be, units] : bookings) {
        const auto a = std::max(bs, start);
        const auto b = std::min(be, end);
        if (a <= b) {
            used_diff[static_cast<std::size_t>(a - start)] += units;
            used_diff[static_cast<std::size_t>(b - start + 1)] -= units;
        }
    }

    std::vector<std::int64_t> result;
    result.reserve(n);
    std::int64_t open = 0;
    std::int64_t used = 0;
    for (std::size_t i = 0; i < n; ++i) {
        open += open_diff[i];
        used += used_diff[i];
        result.push_back(open > 0 ? std::max<std::int64_t>(0, total_units - used) : 0);
    }
    return result;
}

bool fits(std::int64_t total_units, const std::vector<Window>& windows,
          const std::vector<Booking>& bookings, std::int64_t start, std::int64_t end,
          std::int64_t units) {
    if (end < start || units < 1) return false;
    const auto free = free_units(total_units, windows, bookings, start, end);
    return *std::min_element(free.begin(), free.end()) >= units;
}

}  // namespace ironrent
