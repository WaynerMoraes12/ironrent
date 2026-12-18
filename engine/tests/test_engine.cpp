// Testes nativos do motor (sem Python). Rodam no CI via CTest.
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>

#include "argila/calendar.hpp"
#include "argila/geo.hpp"
#include "argila/pricing.hpp"

static int failures = 0;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            std::fprintf(stderr, "FALHOU %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            ++failures;                                                 \
        }                                                               \
    } while (0)

int main() {
    using namespace argila;

    CHECK(std::fabs(haversine_km(-23.5505, -46.6333, -22.9068, -43.1729) - 360.7) < 1.0);

    auto near = nearest(-23.1857, -46.8978, {-23.5505, -25.4284, -22.9056},
                        {-46.6333, -49.2733, -47.0608}, 300.0, 0);
    CHECK(near.size() == 2 && near[0].first == 2 && near[1].first == 0);

    CHECK(size_class(15000000, 15000000, 60000000) == "PEQUENO");
    CHECK(size_class(15000001, 15000000, 60000000) == "MEDIO");
    CHECK(size_class(60000001, 15000000, 60000000) == "GRANDE");

    CHECK(quote(150000, 3, 2, 1850) == std::make_tuple(900000LL, 166500LL, 733500LL));
    CHECK(quote(333, 1, 1, 1850) == std::make_tuple(333LL, 62LL, 271LL));

    bool threw = false;
    try { quote(100, 0, 1, 1600); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw);

    CHECK(damage_amount(20000000, {2500, 1000}) == 7000000);

    auto free = free_units(2, {{10, 20}}, {{12, 14, 1}, {13, 13, 1}}, 9, 15);
    CHECK((free == std::vector<std::int64_t>{0, 2, 2, 1, 0, 1, 2}));
    CHECK(fits(2, {{10, 20}}, {{12, 14, 1}}, 12, 14, 1));
    CHECK(!fits(2, {{10, 20}}, {{12, 14, 1}}, 18, 22, 1));

    if (failures == 0) std::puts("argila_tests: todos os testes passaram");
    return failures == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
