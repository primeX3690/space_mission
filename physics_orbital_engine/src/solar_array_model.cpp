#include "astro/solar_array_model.hpp"
#include <algorithm>
#include <cmath>
namespace astro {
double solar_power(const SolarArray& a, double f, double cosi, double temp_c, double age, double flux) {
    if (cosi <= 0 || f <= 0) return 0.0;
    double eff = a.efficiency * (1.0 + a.temp_coeff_per_k * (temp_c - 28.0)) * std::pow(1.0 - a.degradation_per_year, age);
    return std::max(0.0, flux * a.area_m2 * a.packing * eff * cosi * f);
}
} // namespace astro
