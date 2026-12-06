// C ABI over the physics engine (no C++ types cross the boundary; all arrays are caller-owned).
// Ownership: the library never retains pointers. Threading: reentrant/pure. Errors: return codes (0 = OK, negative =
// error, see bridges/error_mapping.md); never throws across the boundary. Units: SI, radians.
#pragma once
#include "abi_version.hpp"
#if defined(_WIN32)
#define ASTRO_API __declspec(dllexport)
#else
#define ASTRO_API __attribute__((visibility("default")))
#endif
#ifdef __cplusplus
extern "C" {
#endif
#define ASTRO_OK 0
#define ASTRO_ERR_ARG -1
#define ASTRO_ERR_NUMERIC -2
#define ASTRO_ERR_INTERNAL -3

ASTRO_API int astro_abi_major(void);
ASTRO_API int astro_abi_minor(void);
// state6 = [x y z vx vy vz]. flags bit0 = J2, bit1 = drag.
ASTRO_API int astro_propagate_rk4(const double* state6, double dt, double max_step, int flags, double cd_a_over_m, double* out6);
ASTRO_API int astro_propagate_dopri(const double* state6, double dt, int flags, double cd_a_over_m, double rtol, double atol, double* out6);
ASTRO_API int astro_elements_to_state(const double* elements6, double* out_state6);     // elements = [a e i raan argp nu]
ASTRO_API int astro_state_to_elements(const double* state6, double* out_elements6);
ASTRO_API int astro_julian_date(int y, int mo, int d, int h, int mi, double s, double* out_jd);
ASTRO_API int astro_gmst(double jd, double* out_rad);
ASTRO_API int astro_sun_eci(double jd, double* out3);
ASTRO_API int astro_illumination(const double* r_sat3, const double* r_sun3, double* out_fraction);
ASTRO_API int astro_line_of_sight(const double* a3, const double* b3, double grazing_alt_m, int* out_clear);
ASTRO_API int astro_eci_to_ecef(const double* r3, double gmst, double* out3);
ASTRO_API int astro_ecef_to_geodetic(const double* r3, double* out_lat_lon_alt3);
ASTRO_API int astro_elevation(const double* site_ecef3, const double* target_ecef3, double* out_rad);
ASTRO_API int astro_eps_demo_step(double* battery_wh, double capacity_wh, double illum, double load_w, double dt, double* out_soc);
#ifdef __cplusplus
}
#endif
