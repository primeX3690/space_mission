#include "astro/thermal_network.hpp"
#include "astro/orbital_mechanics.hpp"
#include <cmath>
namespace astro {

static std::vector<double> deriv(const ThermalNetwork& n, const std::vector<double>& T) {
    size_t N = n.nodes.size();
    std::vector<double> d(N, 0.0);
    for (size_t i = 0; i < N; ++i) {
        const auto& nd = n.nodes[i];
        double q = nd.heat_w;
        if (nd.rad_area_m2 > 0) q -= nd.emissivity * SIGMA_SB * nd.rad_area_m2 * (std::pow(T[i], 4) - std::pow(n.sink_k, 4));
        d[i] = q;
    }
    for (const auto& l : n.links) {
        double f = l.g_w_per_k * (T[l.b] - T[l.a]);
        d[l.a] += f;
        d[l.b] -= f;
    }
    for (size_t i = 0; i < N; ++i) d[i] /= n.nodes[i].capacity_j_per_k;
    return d;
}

void ThermalNetwork::step(double dt, double maxh) {
    int sub = static_cast<int>(std::ceil(dt / maxh));
    if (sub < 1) sub = 1;
    double h = dt / sub;
    size_t N = nodes.size();
    std::vector<double> T(N);
    for (size_t i = 0; i < N; ++i) T[i] = nodes[i].temp_k;
    for (int s = 0; s < sub; ++s) {
        auto k1 = deriv(*this, T);
        std::vector<double> t2(N), t3(N), t4(N);
        for (size_t i = 0; i < N; ++i) t2[i] = T[i] + 0.5 * h * k1[i];
        auto k2 = deriv(*this, t2);
        for (size_t i = 0; i < N; ++i) t3[i] = T[i] + 0.5 * h * k2[i];
        auto k3 = deriv(*this, t3);
        for (size_t i = 0; i < N; ++i) t4[i] = T[i] + h * k3[i];
        auto k4 = deriv(*this, t4);
        for (size_t i = 0; i < N; ++i) T[i] += h / 6.0 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]);
    }
    for (size_t i = 0; i < N; ++i) nodes[i].temp_k = T[i];
}

double radiator_equilibrium_k(double q, double A, double eps, double sink) {
    return std::pow(q / (eps * SIGMA_SB * A) + std::pow(sink, 4), 0.25);
}
} // namespace astro
