#pragma once
namespace astro {
struct SolarArray {
    double area_m2 = 0.5;
    double efficiency = 0.28;          // beginning-of-life cell efficiency at 28 C
    double packing = 0.85;
    double degradation_per_year = 0.025;
    double temp_coeff_per_k = -0.0035; // relative efficiency change per kelvin above 28 C
};
double solar_power(const SolarArray& a, double illum_fraction, double cos_incidence, double temp_c, double age_years,
                   double solar_flux_w_m2 = 1361.0);
} // namespace astro
