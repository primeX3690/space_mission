#pragma once
#include <vector>
namespace astro {
// Lumped network. Node i: C_i dT_i/dt = Q_i + sum_j G_ij (T_j - T_i) - eps_i sigma A_i (T_i^4 - T_sink^4)
struct ThermalNode {
    double capacity_j_per_k;
    double heat_w = 0.0;
    double rad_area_m2 = 0.0;      // radiator area to deep space
    double emissivity = 0.85;
    double temp_k = 293.15;
};
struct ThermalLink { int a, b; double g_w_per_k; };
struct ThermalNetwork {
    std::vector<ThermalNode> nodes;
    std::vector<ThermalLink> links;
    double sink_k = 3.0;
    void step(double dt_s, double max_internal_step = 1.0);     // RK4 with sub-stepping
};
double radiator_equilibrium_k(double q_w, double area_m2, double emissivity, double sink_k);
} // namespace astro
