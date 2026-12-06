#pragma once
#include "astro/orbital_mechanics.hpp"
namespace astro {
struct Quat { double w{1}, x{0}, y{0}, z{0}; };      // scalar-first, body-to-inertial
Quat qmul(const Quat& a, const Quat& b);
Quat qnormalize(const Quat& q);
Quat qconj(const Quat& q);
Vec3 qrotate(const Quat& q, const Vec3& v);          // rotate v from body to inertial
struct Inertia { double Ixx, Iyy, Izz; };             // principal axes
struct AttState { Quat q; Vec3 w; };                  // w = body rates [rad/s]
AttState attitude_step(const AttState& s, const Inertia& I, const Vec3& torque, double dt);   // Euler eqs + quaternion kinematics, RK4
double rotational_energy(const AttState& s, const Inertia& I);
Vec3 angular_momentum_inertial(const AttState& s, const Inertia& I);
} // namespace astro
