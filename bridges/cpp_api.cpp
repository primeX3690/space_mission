#include "cpp_api.hpp"
#include "astro/orbit_propagator.hpp"
#include "astro/coordinate_frames.hpp"
#include "astro/eclipse_model.hpp"
#include "astro/link_geometry.hpp"
#include "astro/time_system.hpp"
#include "astro/power_thermal.hpp"
#include <cmath>
#include <exception>
#include <stdexcept>

using namespace astro;

#define GUARD(...)                                                              \
    try { __VA_ARGS__ } catch (const std::invalid_argument&) { return ASTRO_ERR_ARG; } \
    catch (const std::exception&) { return ASTRO_ERR_NUMERIC; } catch (...) { return ASTRO_ERR_INTERNAL; }

static State S(const double* p) { return State{Vec3(p[0], p[1], p[2]), Vec3(p[3], p[4], p[5])}; }
static void W(const State& s, double* o) { o[0] = s.r.x; o[1] = s.r.y; o[2] = s.r.z; o[3] = s.v.x; o[4] = s.v.y; o[5] = s.v.z; }
static Vec3 V(const double* p) { return Vec3(p[0], p[1], p[2]); }
static bool finite6(const double* p) { for (int i = 0; i < 6; ++i) if (!std::isfinite(p[i])) return false; return true; }

extern "C" {
int astro_abi_major(void) { return ASTRO_ABI_MAJOR; }
int astro_abi_minor(void) { return ASTRO_ABI_MINOR; }

int astro_propagate_rk4(const double* s, double dt, double h, int flags, double cda, double* out) {
    if (!s || !out || !(h > 0) || !finite6(s) || !std::isfinite(dt)) return ASTRO_ERR_ARG;
    GUARD(ForceModel fm; fm.j2 = flags & 1; fm.drag = flags & 2; fm.cd_a_over_m = cda;
          State r = propagate_rk4(S(s), dt, h, fm); W(r, out); return std::isfinite(out[0]) ? ASTRO_OK : ASTRO_ERR_NUMERIC;)
}
int astro_propagate_dopri(const double* s, double dt, int flags, double cda, double rtol, double atol, double* out) {
    if (!s || !out || !(rtol > 0) || !(atol > 0) || !finite6(s) || !std::isfinite(dt)) return ASTRO_ERR_ARG;
    GUARD(ForceModel fm; fm.j2 = flags & 1; fm.drag = flags & 2; fm.cd_a_over_m = cda;
          State r = propagate_adaptive(S(s), dt, fm, rtol, atol); W(r, out); return std::isfinite(out[0]) ? ASTRO_OK : ASTRO_ERR_NUMERIC;)
}
int astro_elements_to_state(const double* e, double* out) {
    if (!e || !out || e[0] <= 0 || e[1] < 0 || e[1] >= 1) return ASTRO_ERR_ARG;
    GUARD(State r = elements_to_state(Elements{e[0], e[1], e[2], e[3], e[4], e[5]}); W(r, out); return ASTRO_OK;)
}
int astro_state_to_elements(const double* s, double* out) {
    if (!s || !out || !finite6(s)) return ASTRO_ERR_ARG;
    GUARD(Elements e = state_to_elements(S(s)); out[0] = e.a; out[1] = e.e; out[2] = e.i; out[3] = e.raan; out[4] = e.argp; out[5] = e.nu; return ASTRO_OK;)
}
int astro_julian_date(int y, int mo, int d, int h, int mi, double s, double* out) {
    if (!out || mo < 1 || mo > 12 || d < 1 || d > 31) return ASTRO_ERR_ARG;
    *out = julian_date(y, mo, d, h, mi, s);
    return ASTRO_OK;
}
int astro_gmst(double jd, double* out) {
    if (!out) return ASTRO_ERR_ARG;
    *out = gmst_rad(jd);
    return ASTRO_OK;
}
int astro_sun_eci(double jd, double* out) {
    if (!out) return ASTRO_ERR_ARG;
    Vec3 v = sun_position_eci(jd);
    out[0] = v.x; out[1] = v.y; out[2] = v.z;
    return ASTRO_OK;
}
int astro_illumination(const double* r, const double* s, double* out) {
    if (!r || !s || !out) return ASTRO_ERR_ARG;
    *out = illumination_fraction(V(r), V(s));
    return ASTRO_OK;
}
int astro_line_of_sight(const double* a, const double* b, double g, int* out) {
    if (!a || !b || !out) return ASTRO_ERR_ARG;
    *out = line_of_sight(V(a), V(b), g) ? 1 : 0;
    return ASTRO_OK;
}
int astro_eci_to_ecef(const double* r, double g, double* out) {
    if (!r || !out) return ASTRO_ERR_ARG;
    Vec3 v = eci_to_ecef(V(r), g);
    out[0] = v.x; out[1] = v.y; out[2] = v.z;
    return ASTRO_OK;
}
int astro_ecef_to_geodetic(const double* r, double* out) {
    if (!r || !out) return ASTRO_ERR_ARG;
    Geodetic g = ecef_to_geodetic(V(r));
    out[0] = g.lat; out[1] = g.lon; out[2] = g.alt;
    return ASTRO_OK;
}
int astro_elevation(const double* a, const double* b, double* out) {
    if (!a || !b || !out) return ASTRO_ERR_ARG;
    *out = elevation(V(a), V(b));
    return ASTRO_OK;
}
int astro_eps_demo_step(double* wh, double cap, double illum, double load, double dt, double* out_soc) {
    if (!wh || !out_soc || cap <= 0 || dt <= 0) return ASTRO_ERR_ARG;
    EpsThermalState s;
    s.battery.capacity_wh = cap; s.battery.energy_wh = *wh; s.bus_load_w = load;
    eps_thermal_step(s, illum, 1.0, dt);
    *wh = s.battery.energy_wh; *out_soc = s.battery.soc();
    return ASTRO_OK;
}
}
