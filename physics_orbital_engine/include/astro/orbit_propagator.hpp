#pragma once
#include "astro/orbital_mechanics.hpp"
#include "astro/perturbations.hpp"

namespace astro {
struct ForceModel {
    bool j2 = true;
    bool drag = false;
    double cd_a_over_m = 0.0;     // Cd*A/m [m^2/kg]
};
State propagate_rk4(const State& s0, double dt, double max_step, const ForceModel& fm);
State propagate_adaptive(const State& s0, double dt, const ForceModel& fm, double rtol = 1e-11, double atol = 1e-6);
} // namespace astro
