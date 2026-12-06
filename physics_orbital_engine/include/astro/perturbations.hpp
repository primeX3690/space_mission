#pragma once
#include "astro/orbital_mechanics.hpp"

namespace astro {
Vec3 accel_two_body(const Vec3& r, double mu = MU_EARTH);
Vec3 accel_j2(const Vec3& r, double mu = MU_EARTH, double j2 = J2_EARTH, double re = R_EARTH);
// Exponential-atmosphere drag (rho0 at h0 with scale height H). v_rel includes the co-rotating atmosphere.
Vec3 accel_drag(const Vec3& r, const Vec3& v, double cd_a_over_m, double rho0 = 3.614e-13, double h0 = 700e3,
                double scale_h = 88.667e3);
double nodal_regression_rate(double a, double e, double i);   // analytic dRAAN/dt from J2 [rad/s]
} // namespace astro
