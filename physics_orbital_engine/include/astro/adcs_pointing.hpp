#pragma once
#include "astro/attitude_dynamics.hpp"
namespace astro {
Vec3 pd_control_torque(const AttState& s, const Quat& q_target, double kp, double kd, double max_torque);
Quat nadir_target(const State& orbit);                                  // body +z -> nadir, +x ~ velocity
double nadir_pointing_error(const Quat& q_body_to_inertial, const Vec3& r_sat);
} // namespace astro
