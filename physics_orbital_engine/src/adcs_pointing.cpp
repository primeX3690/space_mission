#include "astro/adcs_pointing.hpp"
#include <algorithm>
#include <cmath>
namespace astro {
Vec3 pd_control_torque(const AttState& s, const Quat& qt, double kp, double kd, double tmax) {
    Quat qe = qmul(qconj(qt), s.q);
    double sg = qe.w >= 0 ? 1.0 : -1.0;
    Vec3 t(-kp * sg * qe.x - kd * s.w.x, -kp * sg * qe.y - kd * s.w.y, -kp * sg * qe.z - kd * s.w.z);
    auto sat = [tmax](double v) { return std::max(-tmax, std::min(tmax, v)); };
    return Vec3(sat(t.x), sat(t.y), sat(t.z));
}
Quat nadir_target(const State& o) {
    Vec3 z = (o.r * -1.0).unit();
    Vec3 y = z.cross(o.v).unit();
    Vec3 x = y.cross(z).unit();
    double m00 = x.x, m01 = y.x, m02 = z.x, m10 = x.y, m11 = y.y, m12 = z.y, m20 = x.z, m21 = y.z, m22 = z.z;
    double tr = m00 + m11 + m22;
    Quat q;
    if (tr > 0) {
        double s = std::sqrt(tr + 1.0) * 2;
        q = {0.25 * s, (m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s};
    } else if (m00 > m11 && m00 > m22) {
        double s = std::sqrt(1.0 + m00 - m11 - m22) * 2;
        q = {(m21 - m12) / s, 0.25 * s, (m01 + m10) / s, (m02 + m20) / s};
    } else if (m11 > m22) {
        double s = std::sqrt(1.0 + m11 - m00 - m22) * 2;
        q = {(m02 - m20) / s, (m01 + m10) / s, 0.25 * s, (m12 + m21) / s};
    } else {
        double s = std::sqrt(1.0 + m22 - m00 - m11) * 2;
        q = {(m10 - m01) / s, (m02 + m20) / s, (m12 + m21) / s, 0.25 * s};
    }
    return qnormalize(q);
}
double nadir_pointing_error(const Quat& q, const Vec3& r) {
    Vec3 bz = qrotate(q, Vec3(0, 0, 1));
    return std::acos(std::fmax(-1.0, std::fmin(1.0, bz.dot((r * -1.0).unit()))));
}
} // namespace astro
