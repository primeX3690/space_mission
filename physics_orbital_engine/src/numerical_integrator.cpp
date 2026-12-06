#include "astro/numerical_integrator.hpp"
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace astro {

static std::vector<double> axpy(const std::vector<double>& y, double a, const std::vector<double>& k) {
    std::vector<double> r(y.size());
    for (size_t i = 0; i < y.size(); ++i) r[i] = y[i] + a * k[i];
    return r;
}

std::vector<double> rk4_step(const Deriv& f, double t, const std::vector<double>& y, double h) {
    auto k1 = f(t, y);
    auto k2 = f(t + h / 2, axpy(y, h / 2, k1));
    auto k3 = f(t + h / 2, axpy(y, h / 2, k2));
    auto k4 = f(t + h, axpy(y, h, k3));
    std::vector<double> r(y.size());
    for (size_t i = 0; i < y.size(); ++i) r[i] = y[i] + h / 6.0 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]);
    return r;
}

std::vector<double> dopri45(const Deriv& f, double t0, double t1, std::vector<double> y, double rtol, double atol,
                            double h, int* steps_taken) {
    static const double c2 = 1. / 5, c3 = 3. / 10, c4 = 4. / 5, c5 = 8. / 9;
    static const double a21 = 1. / 5;
    static const double a31 = 3. / 40, a32 = 9. / 40;
    static const double a41 = 44. / 45, a42 = -56. / 15, a43 = 32. / 9;
    static const double a51 = 19372. / 6561, a52 = -25360. / 2187, a53 = 64448. / 6561, a54 = -212. / 729;
    static const double a61 = 9017. / 3168, a62 = -355. / 33, a63 = 46732. / 5247, a64 = 49. / 176, a65 = -5103. / 18656;
    static const double b1 = 35. / 384, b3 = 500. / 1113, b4 = 125. / 192, b5 = -2187. / 6784, b6 = 11. / 84;
    static const double e1 = 71. / 57600, e3 = -71. / 16695, e4 = 71. / 1920, e5 = -17253. / 339200, e6 = 22. / 525, e7 = -1. / 40;
    double t = t0;
    int n = 0;
    const double dir = (t1 >= t0) ? 1.0 : -1.0;
    h = dir * std::fabs(h);
    while ((t1 - t) * dir > 1e-12) {
        if ((t + h - t1) * dir > 0) h = t1 - t;
        auto k1 = f(t, y);
        auto k2 = f(t + c2 * h, axpy(y, h * a21, k1));
        std::vector<double> yt(y.size());
        for (size_t i = 0; i < y.size(); ++i) yt[i] = y[i] + h * (a31 * k1[i] + a32 * k2[i]);
        auto k3 = f(t + c3 * h, yt);
        for (size_t i = 0; i < y.size(); ++i) yt[i] = y[i] + h * (a41 * k1[i] + a42 * k2[i] + a43 * k3[i]);
        auto k4 = f(t + c4 * h, yt);
        for (size_t i = 0; i < y.size(); ++i) yt[i] = y[i] + h * (a51 * k1[i] + a52 * k2[i] + a53 * k3[i] + a54 * k4[i]);
        auto k5 = f(t + c5 * h, yt);
        for (size_t i = 0; i < y.size(); ++i)
            yt[i] = y[i] + h * (a61 * k1[i] + a62 * k2[i] + a63 * k3[i] + a64 * k4[i] + a65 * k5[i]);
        auto k6 = f(t + h, yt);
        std::vector<double> y5(y.size());
        for (size_t i = 0; i < y.size(); ++i)
            y5[i] = y[i] + h * (b1 * k1[i] + b3 * k3[i] + b4 * k4[i] + b5 * k5[i] + b6 * k6[i]);
        auto k7 = f(t + h, y5);
        double err = 0.0;
        for (size_t i = 0; i < y.size(); ++i) {
            double ei = h * (e1 * k1[i] + e3 * k3[i] + e4 * k4[i] + e5 * k5[i] + e6 * k6[i] + e7 * k7[i]);
            double sc = atol + rtol * std::max(std::fabs(y[i]), std::fabs(y5[i]));
            err = std::max(err, std::fabs(ei) / sc);
        }
        if (err <= 1.0) { t += h; y = y5; ++n; }
        double fac = (err == 0.0) ? 5.0 : std::min(5.0, std::max(0.2, 0.9 * std::pow(err, -0.2)));
        h *= fac;
        if (n > 5000000) throw std::runtime_error("dopri45: too many steps");
    }
    if (steps_taken) *steps_taken = n;
    return y;
}

} // namespace astro
