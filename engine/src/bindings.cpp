#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "argila/calendar.hpp"
#include "argila/geo.hpp"
#include "argila/image.hpp"
#include "argila/pricing.hpp"

namespace py = pybind11;

PYBIND11_MODULE(argila_engine, m) {
    m.doc() = "Motor de cálculo do Argila: geo, preço/margem/dano, calendário e imagem (C++17).";

    m.def("haversine_km", &argila::haversine_km, py::arg("lat1"), py::arg("lon1"),
          py::arg("lat2"), py::arg("lon2"));
    m.def("nearest", &argila::nearest, py::arg("lat"), py::arg("lon"), py::arg("lats"),
          py::arg("lons"), py::arg("max_km"), py::arg("k"));
    m.def("size_class", &argila::size_class, py::arg("declared_value_cents"),
          py::arg("small_max"), py::arg("medium_max"));
    m.def("quote", &argila::quote, py::arg("daily_rate_cents"), py::arg("days"),
          py::arg("units"), py::arg("fee_bps"));
    m.def("damage_amount", &argila::damage_amount, py::arg("declared_value_cents"),
          py::arg("pcts_bps"));
    m.def("free_units", &argila::free_units, py::arg("total_units"), py::arg("windows"),
          py::arg("bookings"), py::arg("start"), py::arg("end"));
    m.def("fits", &argila::fits, py::arg("total_units"), py::arg("windows"),
          py::arg("bookings"), py::arg("start"), py::arg("end"), py::arg("units"));

    // Imagem: entra e sai como bytes (std::string -> py::bytes, sem decodificar UTF-8).
    // Libera o GIL: o trabalho é só em buffers C++.
    m.def("image_stats", &argila::image_stats, py::arg("rgb"), py::arg("width"),
          py::arg("height"), py::call_guard<py::gil_scoped_release>());
    m.def(
        "honest_adjust",
        [](const std::string& rgb, std::int64_t w, std::int64_t h) {
            std::string out;
            {
                py::gil_scoped_release release;
                out = argila::honest_adjust(rgb, w, h);
            }
            return py::bytes(out);
        },
        py::arg("rgb"), py::arg("width"), py::arg("height"));
    m.def("mask_stats", &argila::mask_stats, py::arg("alpha"), py::arg("width"),
          py::arg("height"), py::call_guard<py::gil_scoped_release>());
    m.def(
        "composite_white",
        [](const std::string& rgb, const std::string& alpha, std::int64_t w, std::int64_t h) {
            std::string out;
            {
                py::gil_scoped_release release;
                out = argila::composite_white(rgb, alpha, w, h);
            }
            return py::bytes(out);
        },
        py::arg("rgb"), py::arg("alpha"), py::arg("width"), py::arg("height"));
}
