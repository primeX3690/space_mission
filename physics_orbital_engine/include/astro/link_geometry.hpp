#pragma once
#include "astro/orbital_mechanics.hpp"
namespace astro {
bool line_of_sight(const Vec3& a, const Vec3& b, double grazing_alt_m = 100e3);
double segment_min_radius(const Vec3& a, const Vec3& b);
double range(const Vec3& a, const Vec3& b);
double fspl_db(double d, double f);
bool link_usable(const Vec3& a, const Vec3& b, double max_range_m, double grazing_alt_m = 100e3);
} // namespace astro
