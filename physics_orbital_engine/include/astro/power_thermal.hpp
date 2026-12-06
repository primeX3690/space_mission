#pragma once
#include "astro/battery_model.hpp"
#include "astro/solar_array_model.hpp"
#include "astro/thermal_network.hpp"
namespace astro {
struct EpsThermalState {
    Battery battery;
    SolarArray array;
    ThermalNetwork thermal;      // node 0 = bus (electronics), node 1 = optional payload
    double bus_load_w = 20.0;
    double payload_load_w = 0.0;
    double age_years = 0.0;
};
struct EpsStepResult { double solar_w, net_w, soc, bus_temp_k, shortfall_w; };
EpsStepResult eps_thermal_step(EpsThermalState& s, double illum_fraction, double cos_incidence, double dt_s);
} // namespace astro
