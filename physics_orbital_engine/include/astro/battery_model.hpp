#pragma once
namespace astro {
struct Battery {
    double capacity_wh = 100.0;
    double energy_wh = 100.0;
    double charge_eff = 0.95;
    double discharge_eff = 0.95;
    double max_charge_w = 60.0;
    double max_discharge_w = 120.0;
    double soc() const { return energy_wh / capacity_wh; }
};
// Apply net bus power (positive = surplus into battery). Returns power absorbed(+)/supplied(-) at the bus.
double battery_step(Battery& b, double net_bus_w, double dt_s);
} // namespace astro
