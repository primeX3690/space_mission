#include "astro/orbital_mechanics.hpp"
#include <stdexcept>

namespace astro {

double mean_motion(double a) { return std::sqrt(MU_EARTH / (a * a * a)); }
double period(double a) { return TWO_PI / mean_motion(a); }

double solve_kepler(double M, double e) {
    if (e < 0.0 || e >= 1.0) throw std::invalid_argument("solve_kepler: elliptic only (0<=e<1)");
    M = std::fmod(M, TWO_PI);
    if (M < 0) M += TWO_PI;
    double E = (e < 0.8) ? M : PI;
    for (int k = 0; k < 50; ++k) {
        double f = E - e * std::sin(E) - M;
        double dE = -f / (1.0 - e * std::cos(E));
        E += dE;
        if (std::fabs(dE) < 1e-14) break;
    }
    return E;
}

double true_from_ecc(double E, double e) {
    return 2.0 * std::atan2(std::sqrt(1 + e) * std::sin(E / 2), std::sqrt(1 - e) * std::cos(E / 2));
}
double ecc_from_true(double nu, double e) {
    return 2.0 * std::atan2(std::sqrt(1 - e) * std::sin(nu / 2), std::sqrt(1 + e) * std::cos(nu / 2));
}

State elements_to_state(const Elements& el, double mu) {
    double p = el.a * (1 - el.e * el.e);
    double r = p / (1 + el.e * std::cos(el.nu));
    Vec3 rp(r * std::cos(el.nu), r * std::sin(el.nu), 0);
    double k = std::sqrt(mu / p);
    Vec3 vp(-k * std::sin(el.nu), k * (el.e + std::cos(el.nu)), 0);
    double cO = std::cos(el.raan), sO = std::sin(el.raan);
    double ci = std::cos(el.i), si = std::sin(el.i);
    double cw = std::cos(el.argp), sw = std::sin(el.argp);
    double r11 = cO * cw - sO * sw * ci, r12 = -cO * sw - sO * cw * ci;
    double r21 = sO * cw + cO * sw * ci, r22 = -sO * sw + cO * cw * ci;
    double r31 = sw * si, r32 = cw * si;
    State s;
    s.r = Vec3(r11 * rp.x + r12 * rp.y, r21 * rp.x + r22 * rp.y, r31 * rp.x + r32 * rp.y);
    s.v = Vec3(r11 * vp.x + r12 * vp.y, r21 * vp.x + r22 * vp.y, r31 * vp.x + r32 * vp.y);
    return s;
}

Elements state_to_elements(const State& s, double mu) {
    Vec3 h = s.r.cross(s.v);
    double r = s.r.norm(), v2 = s.v.dot(s.v);
    Vec3 nvec = Vec3(0, 0, 1).cross(h);
    Vec3 evec = (s.r * (v2 - mu / r) - s.v * s.r.dot(s.v)) / mu;
    double e = evec.norm();
    double energy = v2 / 2 - mu / r;
    Elements el{};
    el.a = -mu / (2 * energy);
    el.e = e;
    el.i = std::acos(h.z / h.norm());
    double n = nvec.norm();
    if (n > 1e-12) {
        el.raan = std::atan2(nvec.y, nvec.x);
        if (el.raan < 0) el.raan += TWO_PI;
    } else el.raan = 0;
    if (e > 1e-11 && n > 1e-12) {
        double c = nvec.dot(evec) / (n * e);
        el.argp = std::acos(std::fmax(-1.0, std::fmin(1.0, c)));
        if (evec.z < 0) el.argp = TWO_PI - el.argp;
    } else el.argp = 0;
    if (e > 1e-11) {
        double c = evec.dot(s.r) / (e * r);
        el.nu = std::acos(std::fmax(-1.0, std::fmin(1.0, c)));
        if (s.r.dot(s.v) < 0) el.nu = TWO_PI - el.nu;
    } else if (n > 1e-12) {                          // circular inclined: argument of latitude
        double c = nvec.dot(s.r) / (n * r);
        el.nu = std::acos(std::fmax(-1.0, std::fmin(1.0, c)));
        if (s.r.z < 0) el.nu = TWO_PI - el.nu;
    } else el.nu = std::atan2(s.r.y, s.r.x);
    return el;
}

double specific_energy(const State& s, double mu) { return s.v.dot(s.v) / 2 - mu / s.r.norm(); }
Vec3 angular_momentum(const State& s) { return s.r.cross(s.v); }

} // namespace astro
