#include "astro/power_thermal.hpp"
namespace astro {
EpsStepResult eps_thermal_step(EpsThermalState& s, double f, double cosi, double dt) {
    double temp_c = s.thermal.nodes.empty() ? 28.0 : s.thermal.nodes[0].temp_k - 273.15;
    double gen = solar_power(s.array, f, cosi, temp_c, s.age_years);
    double load = s.bus_load_w + s.payload_load_w;
    double net = gen - load;
    double bus_power = battery_step(s.battery, net, dt);       // + absorbed, - supplied
    double shortfall = 0.0;
    if (net < 0 && -bus_power < -net) shortfall = -net + bus_power;   // battery could not cover the load
    if (!s.thermal.nodes.empty()) {
        double delivered = load - shortfall;
        s.thermal.nodes[0].heat_w = 0.9 * s.bus_load_w * (load > 0 ? delivered / load : 0.0);
        if (s.thermal.nodes.size() > 1) s.thermal.nodes[1].heat_w = 0.9 * s.payload_load_w * (load > 0 ? delivered / load : 0.0);
        s.thermal.step(dt);
    }
    return EpsStepResult{gen, net, s.battery.soc(), s.thermal.nodes.empty() ? 0.0 : s.thermal.nodes[0].temp_k, shortfall};
}
} // namespace astro
