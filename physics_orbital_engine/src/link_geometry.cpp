#include "astro/link_geometry.hpp"
#include <algorithm>
#include <cmath>
namespace astro {
double segment_min_radius(const Vec3& a, const Vec3& b) {
    Vec3 d = b - a;
    double dd = d.dot(d);
    if (dd == 0) return a.norm();
    double t = std::max(0.0, std::min(1.0, -a.dot(d) / dd));
    return (a + d * t).norm();
}
bool line_of_sight(const Vec3& a, const Vec3& b, double g) { return segment_min_radius(a, b) > R_EARTH + g; }
double range(const Vec3& a, const Vec3& b) { return (a - b).norm(); }
double fspl_db(double d, double f) { return 20 * std::log10(4 * PI * d * f / 299792458.0); }
bool link_usable(const Vec3& a, const Vec3& b, double m, double g) { return range(a, b) <= m && line_of_sight(a, b, g); }
} // namespace astro
