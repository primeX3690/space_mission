#include "astro/perturbations.hpp"

namespace astro {

Vec3 accel_two_body(const Vec3& r, double mu) {
    double rn = r.norm();
    return r * (-mu / (rn * rn * rn));
}

Vec3 accel_j2(const Vec3& r, double mu, double j2, double re) {
    double rn = r.norm();
    double r2 = rn * rn;
    double k = -1.5 * j2 * mu * re * re / (r2 * r2 * rn);
    double z2r2 = 5.0 * r.z * r.z / r2;
    return Vec3(k * r.x * (1 - z2r2), k * r.y * (1 - z2r2), k * r.z * (3 - z2r2));
}

Vec3 accel_drag(const Vec3& r, const Vec3& v, double cd_a_over_m, double rho0, double h0, double scale_h) {
    double h = r.norm() - R_EARTH;
    double rho = rho0 * std::exp(-(h - h0) / scale_h);
    Vec3 w(0, 0, OMEGA_EARTH);
    Vec3 vrel = v - w.cross(r);
    return vrel * (-0.5 * rho * cd_a_over_m * vrel.norm());
}

double nodal_regression_rate(double a, double e, double i) {
    double p = a * (1 - e * e);
    double q = R_EARTH / p;
    return -1.5 * J2_EARTH * mean_motion(a) * q * q * std::cos(i);
}

} // namespace astro
