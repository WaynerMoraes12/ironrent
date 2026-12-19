// Testes nativos do motor (sem Python). Rodam no CI via CTest.
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>

#include "ironrent/calendar.hpp"
#include "ironrent/geo.hpp"
#include "ironrent/image.hpp"
#include "ironrent/pricing.hpp"

static int failures = 0;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            std::fprintf(stderr, "FALHOU %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            ++failures;                                                 \
        }                                                               \
    } while (0)

int main() {
    using namespace ironrent;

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

    // ---------- imagem ----------
    {
        std::string flat(3 * 6 * 5, static_cast<char>(100));
        auto st = image_stats(flat, 6, 5);
        CHECK(std::get<0>(st) == 100.0 && std::get<1>(st) == 0.0);

        std::string board;
        for (int y = 0; y < 8; ++y)
            for (int x = 0; x < 8; ++x)
                board.append(3, static_cast<char>((x + y) % 2 ? 255 : 0));
        CHECK(std::get<1>(image_stats(board, 8, 8)) == 1020.0 * 1020.0);

        std::string dull;
        for (int v = 60; v <= 180; ++v) dull.append(3, static_cast<char>(v));
        auto adj = honest_adjust(dull, 121, 1);
        // lo=24, hi=180: v=60 → ((60-24)*255 + 78) / 156 = 59 ; v=180 → 255
        CHECK(static_cast<unsigned char>(adj[0]) == 59);
        CHECK(static_cast<unsigned char>(adj[3 * 120]) == 255);

        std::string yellow;
        for (int i = 0; i < 1000; ++i) yellow += std::string({static_cast<char>(230), static_cast<char>(190), 40});
        auto y = honest_adjust(yellow, 1000, 1);
        // balanço de branco limitado: B não sobe, a máquina amarela continua amarela
        CHECK(static_cast<unsigned char>(y[0]) == 255);
        CHECK(static_cast<unsigned char>(y[1]) == 248);
        CHECK(static_cast<unsigned char>(y[2]) == 24);

        std::string alpha(100, '\0');
        for (int y = 2; y < 6; ++y)
            for (int x = 3; x < 8; ++x) alpha[y * 10 + x] = static_cast<char>(255);
        alpha[0] = static_cast<char>(100);
        auto ms = mask_stats(alpha, 10, 10);
        CHECK(ms == std::make_tuple(2000LL, 476LL, 3LL, 2LL, 7LL, 5LL));
        CHECK(mask_stats(std::string(16, '\0'), 4, 4) ==
              std::make_tuple(0LL, 0LL, -1LL, -1LL, -1LL, -1LL));

        std::string px = {10, 20, 30, 10, 20, 30};
        std::string a2 = {static_cast<char>(255), 0};
        auto comp = composite_white(px, a2, 2, 1);
        CHECK(comp.substr(0, 3) == std::string({10, 20, 30}));
        CHECK(comp.substr(3) == std::string(3, static_cast<char>(255)));

        bool bad = false;
        try { honest_adjust(std::string(5, '\0'), 2, 1); } catch (const std::invalid_argument&) { bad = true; }
        CHECK(bad);
    }

    if (failures == 0) std::puts("ironrent_tests: todos os testes passaram");
    return failures == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
