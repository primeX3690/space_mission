#include "astro/attitude_dynamics.hpp"
#include <cmath>
namespace astro {
Quat qmul(const Quat& a, const Quat& b) {
    return {a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z, a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
            a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x, a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w};
}
Quat qconj(const Quat& q) { return {q.w, -q.x, -q.y, -q.z}; }
Quat qnormalize(const Quat& q) {
    double n = std::sqrt(q.w * q.w + q.x * q.x + q.y * q.y + q.z * q.z);
    return {q.w / n, q.x / n, q.y / n, q.z / n};
}
Vec3 qrotate(const Quat& q, const Vec3& v) {
    Quat p{0, v.x, v.y, v.z};
    Quat r = qmul(qmul(q, p), qconj(q));
    return {r.x, r.y, r.z};
}
namespace {
struct Y { Quat q; Vec3 w; };
Y deriv(const Y& y, const Inertia& I, const Vec3& T) {
    Quat wq{0, y.w.x, y.w.y, y.w.z};
    Quat qd = qmul(y.q, wq);
    qd = {0.5 * qd.w, 0.5 * qd.x, 0.5 * qd.y, 0.5 * qd.z};
    Vec3 wd((T.x + (I.Iyy - I.Izz) * y.w.y * y.w.z) / I.Ixx, (T.y + (I.Izz - I.Ixx) * y.w.z * y.w.x) / I.Iyy,
            (T.z + (I.Ixx - I.Iyy) * y.w.x * y.w.y) / I.Izz);
    return {qd, wd};
}
Y add(const Y& a, const Y& d, double h) {
    return {{a.q.w + h * d.q.w, a.q.x + h * d.q.x, a.q.y + h * d.q.y, a.q.z + h * d.q.z}, a.w + d.w * h};
}
} // namespace
AttState attitude_step(const AttState& s, const Inertia& I, const Vec3& T, double dt) {
    Y y0{s.q, s.w};
    Y k1 = deriv(y0, I, T), k2 = deriv(add(y0, k1, dt / 2), I, T), k3 = deriv(add(y0, k2, dt / 2), I, T),
      k4 = deriv(add(y0, k3, dt), I, T);
    Y y = y0;
    y.q = {y0.q.w + dt / 6 * (k1.q.w + 2 * k2.q.w + 2 * k3.q.w + k4.q.w), y0.q.x + dt / 6 * (k1.q.x + 2 * k2.q.x + 2 * k3.q.x + k4.q.x),
           y0.q.y + dt / 6 * (k1.q.y + 2 * k2.q.y + 2 * k3.q.y + k4.q.y), y0.q.z + dt / 6 * (k1.q.z + 2 * k2.q.z + 2 * k3.q.z + k4.q.z)};
    y.w = y0.w + (k1.w + k2.w * 2 + k3.w * 2 + k4.w) * (dt / 6);
    return {qnormalize(y.q), y.w};
}
double rotational_energy(const AttState& s, const Inertia& I) {
    return 0.5 * (I.Ixx * s.w.x * s.w.x + I.Iyy * s.w.y * s.w.y + I.Izz * s.w.z * s.w.z);
}
Vec3 angular_momentum_inertial(const AttState& s, const Inertia& I) {
    return qrotate(s.q, Vec3(I.Ixx * s.w.x, I.Iyy * s.w.y, I.Izz * s.w.z));
}
} // namespace astro
