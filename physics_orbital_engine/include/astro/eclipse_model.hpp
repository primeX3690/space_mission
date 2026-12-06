#pragma once
#include "astro/orbital_mechanics.hpp"
namespace astro {
// Low-precision analytic Sun position in ECI [m] (Meeus, ~0.01 deg). jd = Julian date (UT1~UTC).
Vec3 sun_position_eci(double jd);
// Fraction of the solar disc visible from r: 1 = full sun, 0 = umbra, (0,1) = penumbra (conical model).
double illumination_fraction(const Vec3& r_sat, const Vec3& r_sun);
bool in_cylindrical_shadow(const Vec3& r_sat, const Vec3& r_sun);
// Analytic eclipse fraction of a circular orbit at altitude h with solar beta angle beta (rad).
double analytic_eclipse_fraction(double altitude_m, double beta_rad);
} // namespace astro
