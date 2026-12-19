#pragma once

#include <cstddef>
#include <utility>
#include <vector>

namespace ironrent {

constexpr double kEarthRadiusKm = 6371.0088;

// Distância de grande círculo (fórmula de haversine), em quilômetros.
double haversine_km(double lat1, double lon1, double lat2, double lon2);

// Índices dos pontos até max_km da origem, ordenados por distância
// (empate pelo índice). k <= 0 devolve todos.
std::vector<std::pair<std::size_t, double>> nearest(double lat, double lon,
                                                    const std::vector<double>& lats,
                                                    const std::vector<double>& lons,
                                                    double max_km, int k);

}  // namespace ironrent
