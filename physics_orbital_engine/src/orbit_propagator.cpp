#include "astro/orbit_propagator.hpp"
#include "astro/numerical_integrator.hpp"
#include <cmath>

namespace astro {

static std::vector<double> rhs(const ForceModel& fm, const std::vector<double>& y) {
    Vec3 r(y[0], y[1], y[2]), v(y[3], y[4], y[5]);
    Vec3 a = accel_two_body(r);
    if (fm.j2) a = a + accel_j2(r);
    if (fm.drag) a = a + accel_drag(r, v, fm.cd_a_over_m);
    return {v.x, v.y, v.z, a.x, a.y, a.z};
}

static State to_state(const std::vector<double>& y) { return State{Vec3(y[0], y[1], y[2]), Vec3(y[3], y[4], y[5])}; }

State propagate_rk4(const State& s0, double dt, double max_step, const ForceModel& fm) {
    std::vector<double> y{s0.r.x, s0.r.y, s0.r.z, s0.v.x, s0.v.y, s0.v.z};
    int n = static_cast<int>(std::ceil(std::fabs(dt) / max_step));
    if (n < 1) n = 1;
    double h = dt / n, t = 0;
    Deriv f = [&fm](double, const std::vector<double>& yy) { return rhs(fm, yy); };
    for (int k = 0; k < n; ++k) { y = rk4_step(f, t, y, h); t += h; }
    return to_state(y);
}

State propagate_adaptive(const State& s0, double dt, const ForceModel& fm, double rtol, double atol) {
    std::vector<double> y{s0.r.x, s0.r.y, s0.r.z, s0.v.x, s0.v.y, s0.v.z};
    Deriv f = [&fm](double, const std::vector<double>& yy) { return rhs(fm, yy); };
    return to_state(dopri45(f, 0.0, dt, y, rtol, atol, 10.0));
}

} // namespace astro
