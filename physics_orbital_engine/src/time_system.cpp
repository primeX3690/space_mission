#include "astro/time_system.hpp"
#include "astro/orbital_mechanics.hpp"
#include <cmath>

namespace astro {

double julian_date(int y, int mo, int d, int h, int mi, double s) {
    if (mo <= 2) { y -= 1; mo += 12; }
    int A = y / 100;
    int B = 2 - A + A / 4;
    double jd = std::floor(365.25 * (y + 4716)) + std::floor(30.6001 * (mo + 1)) + d + B - 1524.5;
    return jd + (h + (mi + s / 60.0) / 60.0) / 24.0;
}

double gmst_rad(double jd) {
    double T = (jd - JD_J2000) / 36525.0;
    double deg = 280.46061837 + 360.98564736629 * (jd - JD_J2000) + 0.000387933 * T * T - T * T * T / 38710000.0;
    deg = std::fmod(deg, 360.0);
    if (deg < 0) deg += 360.0;
    return deg * PI / 180.0;
}

} // namespace astro
