#pragma once
#include "astro/orbital_mechanics.hpp"
namespace astro {
// Simplified ECI<->ECEF: rotation about z by GMST only (no precession, nutation or polar motion). Adequate for
// contact/eclipse planning, NOT for precise geodesy.
Vec3 eci_to_ecef(const Vec3& r, double gmst);
Vec3 ecef_to_eci(const Vec3& r, double gmst);
struct Geodetic { double lat, lon, alt; };       // rad, rad, m (WGS84)
Geodetic ecef_to_geodetic(const Vec3& r);
Vec3 geodetic_to_ecef(const Geodetic& g);
double elevation(const Vec3& site_ecef, const Vec3& target_ecef);   // rad
} // namespace astro
