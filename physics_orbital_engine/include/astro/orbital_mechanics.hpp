// Orbital mechanics primitives. Units: SI (m, s, rad, kg). Frame: ECI (J2000-like, true-of-date not modelled).
#pragma once
#include <cmath>
#include <array>

namespace astro {

constexpr double MU_EARTH = 3.986004418e14;      // m^3/s^2
constexpr double R_EARTH = 6378137.0;            // m (WGS84 equatorial)
constexpr double J2_EARTH = 1.08262668e-3;
constexpr double OMEGA_EARTH = 7.2921150e-5;     // rad/s
constexpr double PI = 3.14159265358979323846;
constexpr double TWO_PI = 2.0 * PI;
constexpr double AU_M = 1.495978707e11;
constexpr double SOLAR_CONST = 1361.0;           // W/m^2
constexpr double R_SUN = 6.957e8;
constexpr double SIGMA_SB = 5.670374419e-8;

struct Vec3 {
    double x{0}, y{0}, z{0};
    Vec3() = default;
    Vec3(double a, double b, double c) : x(a), y(b), z(c) {}
    Vec3 operator+(const Vec3& o) const { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3& o) const { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator*(double s) const { return {x * s, y * s, z * s}; }
    Vec3 operator/(double s) const { return {x / s, y / s, z / s}; }
    double dot(const Vec3& o) const { return x * o.x + y * o.y + z * o.z; }
    Vec3 cross(const Vec3& o) const { return {y * o.z - z * o.y, z * o.x - x * o.z, x * o.y - y * o.x}; }
    double norm() const { return std::sqrt(dot(*this)); }
    Vec3 unit() const { double n = norm(); return n > 0 ? (*this) / n : Vec3(); }
};

struct State { Vec3 r; Vec3 v; };               // position [m], velocity [m/s]
struct Elements { double a, e, i, raan, argp, nu; };   // classical elements, angles in rad

double mean_motion(double a);
double period(double a);
double solve_kepler(double M, double e);          // eccentric anomaly E (elliptic), Newton
double true_from_ecc(double E, double e);
double ecc_from_true(double nu, double e);
State elements_to_state(const Elements& el, double mu = MU_EARTH);
Elements state_to_elements(const State& s, double mu = MU_EARTH);
double specific_energy(const State& s, double mu = MU_EARTH);
Vec3 angular_momentum(const State& s);

} // namespace astro
