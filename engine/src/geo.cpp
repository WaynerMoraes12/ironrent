#include "ironrent/geo.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace ironrent {

namespace {
constexpr double kPi = 3.14159265358979323846;
double rad(double deg) { return deg * kPi / 180.0; }
}  // namespace

double haversine_km(double lat1, double lon1, double lat2, double lon2) {
    const double p1 = rad(lat1);
    const double p2 = rad(lat2);
    const double dp = p2 - p1;
    const double dl = rad(lon2 - lon1);
    const double s1 = std::sin(dp / 2);
    const double s2 = std::sin(dl / 2);
    const double a = s1 * s1 + std::cos(p1) * std::cos(p2) * s2 * s2;
    return 2 * kEarthRadiusKm * std::asin(std::min(1.0, std::sqrt(a)));
}

std::vector<std::pair<std::size_t, double>> nearest(double lat, double lon,
                                                    const std::vector<double>& lats,
                                                    const std::vector<double>& lons,
                                                    double max_km, int k) {
    if (lats.size() != lons.size()) {
        throw std::invalid_argument("lats e lons precisam ter o mesmo tamanho");
    }
    std::vector<std::pair<std::size_t, double>> found;
    found.reserve(lats.size());
    for (std::size_t i = 0; i < lats.size(); ++i) {
        const double d = haversine_km(lat, lon, lats[i], lons[i]);
        if (d <= max_km) found.emplace_back(i, d);
    }
    const auto by_distance = [](const auto& a, const auto& b) {
        return a.second != b.second ? a.second < b.second : a.first < b.first;
    };
    if (k > 0 && static_cast<std::size_t>(k) < found.size()) {
        std::partial_sort(found.begin(), found.begin() + k, found.end(), by_distance);
        found.resize(static_cast<std::size_t>(k));
    } else {
        std::sort(found.begin(), found.end(), by_distance);
    }
    return found;
}

}  // namespace ironrent
