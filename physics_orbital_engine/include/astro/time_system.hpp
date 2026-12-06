#pragma once
namespace astro {
// UTC-based simplifications: UT1-UTC and leap seconds are NOT modelled (error < 1 s ~ 0.004 deg of GMST).
double julian_date(int y, int mo, int d, int h, int mi, double s);
double gmst_rad(double jd_ut1);                 // IAU-1982 GMST
constexpr double JD_J2000 = 2451545.0;
} // namespace astro
