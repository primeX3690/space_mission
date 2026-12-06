#include "astro/coordinate_frames.hpp"
namespace astro {
static const double F_WGS = 1.0 / 298.257223563;
static const double E2 = F_WGS * (2 - F_WGS);

Vec3 eci_to_ecef(const Vec3& r, double g) {
    double c = std::cos(g), s = std::sin(g);
    return Vec3(c * r.x + s * r.y, -s * r.x + c * r.y, r.z);
}
Vec3 ecef_to_eci(const Vec3& r, double g) {
    double c = std::cos(g), s = std::sin(g);
    return Vec3(c * r.x - s * r.y, s * r.x + c * r.y, r.z);
}
Geodetic ecef_to_geodetic(const Vec3& r) {
    double p = std::sqrt(r.x * r.x + r.y * r.y);
    double lon = std::atan2(r.y, r.x);
    if (p < 1e-6) {                                   // on the polar axis: the iteration below is singular
        double b = R_EARTH * (1 - F_WGS);
        return Geodetic{r.z >= 0 ? PI / 2 : -PI / 2, 0.0, std::fabs(r.z) - b};
    }
    double lat = std::atan2(r.z, p * (1 - E2));
    double h = 0;
    for (int i = 0; i < 20; ++i) {
        double s = std::sin(lat);
        double N = R_EARTH / std::sqrt(1 - E2 * s * s);
        h = p / std::cos(lat) - N;
        double nl = std::atan2(r.z, p * (1 - E2 * N / (N + h)));
        if (std::fabs(nl - lat) < 1e-14) { lat = nl; break; }
        lat = nl;
    }
    double s = std::sin(lat);
    double N = R_EARTH / std::sqrt(1 - E2 * s * s);
    h = (std::fabs(std::cos(lat)) > 1e-9) ? p / std::cos(lat) - N : std::fabs(r.z) / std::fabs(s) - N * (1 - E2);
    return Geodetic{lat, lon, h};
}
Vec3 geodetic_to_ecef(const Geodetic& g) {
    double s = std::sin(g.lat), c = std::cos(g.lat);
    double N = R_EARTH / std::sqrt(1 - E2 * s * s);
    return Vec3((N + g.alt) * c * std::cos(g.lon), (N + g.alt) * c * std::sin(g.lon), (N * (1 - E2) + g.alt) * s);
}
double elevation(const Vec3& site, const Vec3& tgt) {
    Geodetic g = ecef_to_geodetic(site);
    Vec3 up(std::cos(g.lat) * std::cos(g.lon), std::cos(g.lat) * std::sin(g.lon), std::sin(g.lat));
    Vec3 d = (tgt - site).unit();
    return std::asin(std::fmax(-1.0, std::fmin(1.0, d.dot(up))));
}
} // namespace astro
