#include "astro/eclipse_model.hpp"
#include "astro/time_system.hpp"
#include <cmath>

namespace astro {

Vec3 sun_position_eci(double jd) {
    double T = (jd - JD_J2000) / 36525.0;
    double L0 = std::fmod(280.46646 + 36000.76983 * T, 360.0);
    double M = std::fmod(357.52911 + 35999.05029 * T, 360.0) * PI / 180.0;
    double C = (1.914602 - 0.004817 * T) * std::sin(M) + 0.019993 * std::sin(2 * M) + 0.000289 * std::sin(3 * M);
    double lam = (L0 + C) * PI / 180.0;
    double e = 0.016708634 - 0.000042037 * T;
    double nu = M + C * PI / 180.0;
    double R = 1.000001018 * (1 - e * e) / (1 + e * std::cos(nu)) * AU_M;
    double eps = (23.439291 - 0.0130042 * T) * PI / 180.0;
    return Vec3(R * std::cos(lam), R * std::cos(eps) * std::sin(lam), R * std::sin(eps) * std::sin(lam));
}

bool in_cylindrical_shadow(const Vec3& r, const Vec3& rs) {
    Vec3 u = rs.unit();
    double along = r.dot(u);
    if (along > 0) return false;
    return (r - u * along).norm() < R_EARTH;
}

double illumination_fraction(const Vec3& r, const Vec3& rs) {
    // Montenbruck & Gill conical shadow: apparent radii of Sun and Earth and their separation.
    Vec3 to_sun = rs - r;
    double ds = to_sun.norm(), de = r.norm();
    double a = std::asin(std::fmin(1.0, R_SUN / ds));
    double b = std::asin(std::fmin(1.0, R_EARTH / de));
    double c = std::acos(std::fmax(-1.0, std::fmin(1.0, (to_sun.dot(r * -1.0)) / (ds * de))));
    if (c >= a + b) return 1.0;
    if (c <= b - a) return 0.0;
    if (c <= a - b) return 1.0 - (b * b) / (a * a);
    double x = (c * c + a * a - b * b) / (2 * c);
    double y = std::sqrt(std::fmax(0.0, a * a - x * x));
    double area = a * a * std::acos(std::fmax(-1.0, std::fmin(1.0, x / a))) +
                  b * b * std::acos(std::fmax(-1.0, std::fmin(1.0, (c - x) / b))) - c * y;
    return 1.0 - area / (PI * a * a);
}

double analytic_eclipse_fraction(double h, double beta) {
    double a = R_EARTH + h;
    double arg = std::sqrt(h * h + 2 * R_EARTH * h) / (a * std::cos(beta));
    if (arg >= 1.0) return 0.0;
    return std::acos(arg) / PI;
}

} // namespace astro
