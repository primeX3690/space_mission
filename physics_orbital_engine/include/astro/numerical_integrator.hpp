#pragma once
#include <functional>
#include <vector>

namespace astro {
using Deriv = std::function<std::vector<double>(double, const std::vector<double>&)>;
std::vector<double> rk4_step(const Deriv& f, double t, const std::vector<double>& y, double h);
// Dormand-Prince 5(4) adaptive integrator from t0 to t1. Returns y(t1); steps_taken optional.
std::vector<double> dopri45(const Deriv& f, double t0, double t1, std::vector<double> y, double rtol, double atol,
                            double h0 = 10.0, int* steps_taken = nullptr);
} // namespace astro
