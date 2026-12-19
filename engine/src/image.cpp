#include "ironrent/image.hpp"

#include <algorithm>
#include <array>
#include <stdexcept>
#include <vector>

namespace ironrent {
namespace {

constexpr std::int64_t kBps = 10000;
constexpr std::int64_t kPercentileBps = 50;
constexpr int kMaxLo = 24;      // ponto de preto nunca acima disto
constexpr int kMinSpan = 96;    // ganho de exposição máx. 255/96 ≈ 2,66
constexpr int kWbFloorPct = 85; // balanço de branco: no máx. 15% de correção por canal
constexpr int kAlphaSolid = 128;
constexpr int kAlphaFaint = 32;
constexpr int kAlphaSure = 224;

std::int64_t check(const std::string& buf, std::int64_t w, std::int64_t h, std::int64_t ch) {
    if (w < 1 || h < 1 || static_cast<std::int64_t>(buf.size()) != w * h * ch)
        throw std::invalid_argument("tamanho do buffer não confere com largura × altura");
    return w * h;
}

inline int px(const std::string& s, std::int64_t i) { return static_cast<unsigned char>(s[i]); }

std::pair<int, int> percentiles(const std::array<std::int64_t, 256>& hist, std::int64_t n) {
    const std::int64_t cut = n * kPercentileBps / kBps;
    int lo = 255, hi = 0;
    std::int64_t acc = 0;
    for (int v = 0; v < 256; ++v) {
        acc += hist[v];
        if (acc > cut) { lo = v; break; }
    }
    acc = 0;
    for (int v = 255; v >= 0; --v) {
        acc += hist[v];
        if (acc > cut) { hi = v; break; }
    }
    return {lo, hi};
}

}  // namespace

std::tuple<double, double> image_stats(const std::string& rgb, std::int64_t w, std::int64_t h) {
    const std::int64_t n = check(rgb, w, h, 3);
    std::vector<std::int64_t> y(static_cast<size_t>(n));
    std::int64_t sum = 0;
    for (std::int64_t i = 0; i < n; ++i) {
        y[i] = (77 * px(rgb, 3 * i) + 150 * px(rgb, 3 * i + 1) + 29 * px(rgb, 3 * i + 2)) >> 8;
        sum += y[i];
    }
    const double mean = static_cast<double>(sum) / static_cast<double>(n);
    if (w < 3 || h < 3) return {mean, 0.0};
    std::int64_t s = 0, ss = 0;
    for (std::int64_t r = 1; r < h - 1; ++r) {
        for (std::int64_t c = 1; c < w - 1; ++c) {
            const std::int64_t i = r * w + c;
            const std::int64_t lap = 4 * y[i] - y[i - w] - y[i + w] - y[i - 1] - y[i + 1];
            s += lap;
            ss += lap * lap;
        }
    }
    const double m = static_cast<double>((w - 2) * (h - 2));
    const double avg = static_cast<double>(s) / m;
    return {mean, static_cast<double>(ss) / m - avg * avg};
}

std::string honest_adjust(const std::string& rgb, std::int64_t w, std::int64_t h) {
    const std::int64_t n = check(rgb, w, h, 3);
    std::array<std::pair<int, int>, 3> lv{};
    int top = 0;
    for (int c = 0; c < 3; ++c) {
        std::array<std::int64_t, 256> hist{};
        for (std::int64_t i = 0; i < n; ++i) ++hist[px(rgb, 3 * i + c)];
        lv[c] = percentiles(hist, n);
        top = std::max(top, lv[c].second);
    }
    std::string out(rgb.size(), '\0');
    for (int c = 0; c < 3; ++c) {
        const int lo = std::min(lv[c].first, kMaxLo);
        const int hi = std::max({lv[c].second, top * kWbFloorPct / 100, lo + kMinSpan});
        const int span = hi - lo;
        std::array<unsigned char, 256> lut{};
        for (int v = 0; v < 256; ++v)
            lut[v] = static_cast<unsigned char>(
                v < lo ? 0 : std::min(255, ((v - lo) * 255 + span / 2) / span));
        for (std::int64_t i = 0; i < n; ++i)
            out[3 * i + c] = static_cast<char>(lut[px(rgb, 3 * i + c)]);
    }
    return out;
}

std::tuple<std::int64_t, std::int64_t, std::int64_t, std::int64_t, std::int64_t, std::int64_t>
mask_stats(const std::string& alpha, std::int64_t w, std::int64_t h) {
    const std::int64_t n = check(alpha, w, h, 1);
    std::int64_t solid = 0, visible = 0, uncertain = 0;
    std::int64_t x0 = w, y0 = h, x1 = -1, y1 = -1;
    for (std::int64_t r = 0; r < h; ++r) {
        for (std::int64_t c = 0; c < w; ++c) {
            const int a = px(alpha, r * w + c);
            if (a >= kAlphaFaint) {
                ++visible;
                if (a < kAlphaSure) ++uncertain;
            }
            if (a >= kAlphaSolid) {
                ++solid;
                x0 = std::min(x0, c); y0 = std::min(y0, r);
                x1 = std::max(x1, c); y1 = std::max(y1, r);
            }
        }
    }
    const std::int64_t coverage = solid * kBps / n;
    const std::int64_t unc = visible ? uncertain * kBps / visible : 0;
    if (solid == 0) return {coverage, unc, -1, -1, -1, -1};
    return {coverage, unc, x0, y0, x1, y1};
}

std::string composite_white(const std::string& rgb, const std::string& alpha, std::int64_t w,
                            std::int64_t h) {
    const std::int64_t n = check(rgb, w, h, 3);
    check(alpha, w, h, 1);
    std::string out(rgb.size(), '\0');
    for (std::int64_t i = 0; i < n; ++i) {
        const int a = px(alpha, i);
        for (int c = 0; c < 3; ++c)
            out[3 * i + c] =
                static_cast<char>((px(rgb, 3 * i + c) * a + 255 * (255 - a) + 127) / 255);
    }
    return out;
}

}  // namespace ironrent
