// Standalone C++ validation against analytic references. Exit code != 0 on any failure.
#include "astro/orbital_mechanics.hpp"
#include "astro/orbit_propagator.hpp"
#include "astro/perturbations.hpp"
#include "astro/time_system.hpp"
#include "astro/coordinate_frames.hpp"
#include "astro/eclipse_model.hpp"
#include "astro/link_geometry.hpp"
#include "astro/battery_model.hpp"
#include "astro/thermal_network.hpp"
#include "astro/attitude_dynamics.hpp"
#include "astro/adcs_pointing.hpp"
#include <cstdio>
using namespace astro;

static int failures = 0;
#define CHECK(cond, ...) do { if (!(cond)) { ++failures; std::printf("FAIL %s:%d ", __FILE__, __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

int main() {
    // PHYS-01a: circular LEO returns to start after one period (two-body, RK4 10 s step)
    {
        double a = R_EARTH + 500e3;
        State s0 = elements_to_state({a, 0.0, 0.9, 0.3, 0.0, 0.0});
        ForceModel fm; fm.j2 = false;
        State s1 = propagate_rk4(s0, period(a), 10.0, fm);
        double err = (s1.r - s0.r).norm();
        CHECK(err < 50.0, "period closure error %.3f m", err);
        std::printf("period closure: %.3f m\n", err);
    }
    // PHYS-01b: energy and angular momentum conserved (two-body, eccentric)
    {
        double a = 8000e3;
        State s0 = elements_to_state({a, 0.2, 0.5, 1.0, 0.7, 0.3});
        ForceModel fm; fm.j2 = false;
        State s1 = propagate_adaptive(s0, 5 * period(a), fm, 1e-12, 1e-6);
        double de = std::fabs(specific_energy(s1) / specific_energy(s0) - 1.0);
        double dh = (angular_momentum(s1) - angular_momentum(s0)).norm() / angular_momentum(s0).norm();
        CHECK(de < 1e-9 && dh < 1e-9, "energy drift %.3e, h drift %.3e", de, dh);
        std::printf("energy drift %.3e  h drift %.3e\n", de, dh);
    }
    // PHYS-01c: Kepler element round trip
    {
        Elements e{7200e3, 0.05, 1.2, 2.0, 1.0, 2.5};
        Elements r = state_to_elements(elements_to_state(e));
        CHECK(std::fabs(r.a - e.a) < 1e-3 && std::fabs(r.e - e.e) < 1e-10 && std::fabs(r.i - e.i) < 1e-10 &&
              std::fabs(r.raan - e.raan) < 1e-10 && std::fabs(r.argp - e.argp) < 1e-9 && std::fabs(r.nu - e.nu) < 1e-9, "element roundtrip");
        double E = solve_kepler(1.0, 0.3);
        CHECK(std::fabs(E - 0.3 * std::sin(E) - 1.0) < 1e-13, "kepler eq");
    }
    // PHYS-01d: J2 nodal regression within 2% of analytic over 10 orbits
    {
        double a = R_EARTH + 700e3, inc = 98.2 * PI / 180;
        State s0 = elements_to_state({a, 0.0, inc, 1.0, 0.0, 0.0});
        ForceModel fm; fm.j2 = true;
        double T = period(a);
        State s1 = propagate_adaptive(s0, 10 * T, fm, 1e-12, 1e-6);
        double d = state_to_elements(s1).raan - state_to_elements(s0).raan;
        while (d > PI) d -= TWO_PI;
        while (d < -PI) d += TWO_PI;
        double meas = d / (10 * T), theory = nodal_regression_rate(a, 0.0, inc);
        double rel = std::fabs(meas / theory - 1.0);
        CHECK(rel < 0.02, "J2 regression rel err %.4f (meas %.4e theory %.4e)", rel, meas, theory);
        std::printf("J2 regression: measured %.5e rad/s theory %.5e rel err %.4f\n", meas, theory, rel);
    }
    // PHYS-02: GMST at J2000 = 280.46061837 deg; Julian date
    {
        double g = gmst_rad(JD_J2000) * 180 / PI;
        CHECK(std::fabs(g - 280.46061837) < 1e-6, "gmst %.8f", g);
        CHECK(std::fabs(julian_date(2000, 1, 1, 12, 0, 0.0) - 2451545.0) < 1e-9, "jd");
    }
    // PHYS-02b: geodetic roundtrip, pole, zenith
    {
        Geodetic g{0.7, -1.2, 450e3};
        Geodetic r = ecef_to_geodetic(geodetic_to_ecef(g));
        CHECK(std::fabs(r.lat - g.lat) < 1e-11 && std::fabs(r.lon - g.lon) < 1e-12 && std::fabs(r.alt - g.alt) < 1e-4, "geodetic roundtrip");
        Vec3 site = geodetic_to_ecef({0.0, 0.0, 0.0});
        CHECK(std::fabs(elevation(site, geodetic_to_ecef({0.0, 0.0, 500e3})) - PI / 2) < 1e-9, "zenith elevation");
        Geodetic pole = ecef_to_geodetic(Vec3(0, 0, 6356752.314245));
        CHECK(std::fabs(pole.lat - PI / 2) < 1e-9 && std::fabs(pole.alt) < 1e-3, "pole");
    }
    // PHYS-03: eclipse fraction vs analytic (beta=0, 500 km)
    {
        double h = 500e3, a = R_EARTH + h;
        Vec3 sun(AU_M, 0, 0);
        State s0 = elements_to_state({a, 0.0, 0.0, 0.0, 0.0, 0.0});
        ForceModel fm; fm.j2 = false;
        int n = 3600, dark = 0;
        double T = period(a);
        for (int k = 0; k < n; ++k) {
            State s = propagate_rk4(s0, T * k / n, 10.0, fm);
            if (illumination_fraction(s.r, sun) < 0.5) ++dark;
        }
        double f = double(dark) / n, th = analytic_eclipse_fraction(h, 0.0);
        CHECK(std::fabs(f - th) < 0.004, "eclipse frac %.4f vs %.4f", f, th);
        std::printf("eclipse fraction: sim %.4f analytic %.4f\n", f, th);
        CHECK(analytic_eclipse_fraction(h, 80 * PI / 180) == 0.0, "no eclipse at high beta");
        Vec3 behind(-(R_EARTH + 400e3), 0, 0), front(R_EARTH + 400e3, 0, 0);
        CHECK(illumination_fraction(behind, sun) == 0.0 && illumination_fraction(front, sun) == 1.0, "umbra/sun");
        CHECK(in_cylindrical_shadow(behind, sun) && !in_cylindrical_shadow(front, sun), "cyl shadow");
    }
    // PHYS-04: sun position sanity
    {
        Vec3 s = sun_position_eci(julian_date(2024, 3, 20, 3, 6, 0));
        double dec = std::asin(s.z / s.norm()) * 180 / PI;
        CHECK(std::fabs(dec) < 0.3 && s.x > 0.99 * s.norm(), "equinox dec %.3f", dec);
        Vec3 w = sun_position_eci(julian_date(2024, 12, 21, 9, 20, 0));
        CHECK(std::fabs(std::asin(w.z / w.norm()) * 180 / PI + 23.44) < 0.1, "solstice dec");
        CHECK(std::fabs(s.norm() / AU_M - 0.9960) < 0.002, "equinox distance");
    }
    // PHYS-05: link geometry
    {
        double r = R_EARTH + 500e3;
        Vec3 a(r, 0, 0), opp(-r, 0, 0), near(r * std::cos(0.2), r * std::sin(0.2), 0);
        CHECK(!line_of_sight(a, opp) && line_of_sight(a, near), "LOS basic");
        double half = std::acos((R_EARTH + 100e3) / r);
        auto at = [r](double ang) { return Vec3(r * std::cos(ang), r * std::sin(ang), 0); };
        CHECK(line_of_sight(at(half - 1e-4), at(-half + 1e-4)), "just above grazing is clear");
        CHECK(!line_of_sight(at(half + 1e-4), at(-half - 1e-4)), "just below grazing is blocked");
        CHECK(std::fabs(segment_min_radius(at(half), at(-half)) - (R_EARTH + 100e3)) < 1e-3, "grazing radius exact");
        CHECK(std::fabs(fspl_db(1e6, 2.2e9) - 159.3) < 0.3, "fspl %.2f", fspl_db(1e6, 2.2e9));
    }
    // PHYS-06: battery accounting + limits
    {
        Battery b; b.energy_wh = 20;
        battery_step(b, 100.0, 3600.0);                      // capped at max_charge 60 W
        CHECK(std::fabs(b.energy_wh - (20 + 60 * 0.95)) < 1e-9, "charge %.4f", b.energy_wh);
        Battery c; c.energy_wh = 1.0;
        double got = battery_step(c, -100.0, 3600.0);
        CHECK(c.energy_wh >= 0 && -got < 100.0, "no over-discharge");
    }
    // PHYS-07: thermal equilibrium vs analytic radiator balance + two-node conduction
    {
        ThermalNetwork n;
        n.nodes.push_back({2000.0, 40.0, 0.5, 0.85, 250.0});
        n.sink_k = 3.0;
        for (int i = 0; i < 20000; ++i) n.step(1.0);
        double th = radiator_equilibrium_k(40.0, 0.5, 0.85, 3.0);
        CHECK(std::fabs(n.nodes[0].temp_k - th) < 0.05, "T %.3f vs %.3f", n.nodes[0].temp_k, th);
        ThermalNetwork m;
        m.nodes.push_back({100.0, 0, 0, 0.85, 300.0}); m.nodes.push_back({100.0, 0, 0, 0.85, 200.0});
        m.links.push_back({0, 1, 5.0});
        for (int i = 0; i < 2000; ++i) m.step(1.0);
        CHECK(std::fabs(m.nodes[0].temp_k - 250.0) < 1e-3 && std::fabs(m.nodes[1].temp_k - 250.0) < 1e-3, "conduction to mean");
    }
    // PHYS-08: torque-free attitude conserves |H| and energy; PD control converges; nadir target
    {
        Inertia I{10, 15, 20};
        AttState s{Quat{}, Vec3(0.2, 0.05, 0.1)};
        double e0 = rotational_energy(s, I);
        Vec3 h0 = angular_momentum_inertial(s, I);
        for (int i = 0; i < 20000; ++i) s = attitude_step(s, I, Vec3(), 0.01);
        CHECK(std::fabs(rotational_energy(s, I) / e0 - 1) < 1e-8, "E drift");
        CHECK((angular_momentum_inertial(s, I) - h0).norm() / h0.norm() < 1e-8, "H drift");
        CHECK(std::fabs(std::sqrt(s.q.w * s.q.w + s.q.x * s.q.x + s.q.y * s.q.y + s.q.z * s.q.z) - 1.0) < 1e-12, "quat norm");
        AttState c{qnormalize(Quat{0.8, 0.3, -0.2, 0.4}), Vec3(0.01, 0, 0)};
        Quat tgt;
        for (int i = 0; i < 60000; ++i) c = attitude_step(c, I, pd_control_torque(c, tgt, 2.0, 12.0, 0.5), 0.01);
        double ang = 2 * std::acos(std::fmin(1.0, std::fabs(qmul(qconj(tgt), c.q).w)));
        CHECK(ang < 1e-3 && c.w.norm() < 1e-4, "PD converge ang %.5f w %.5f", ang, c.w.norm());
        State o = elements_to_state({R_EARTH + 500e3, 0, 1.0, 0, 0, 0});
        CHECK(nadir_pointing_error(nadir_target(o), o.r) < 1e-9, "nadir target error");
    }
    std::printf(failures ? "SELFTEST FAILED (%d)\n" : "SELFTEST OK\n", failures);
    return failures ? 1 : 0;
}
