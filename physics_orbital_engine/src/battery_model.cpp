#include "astro/battery_model.hpp"
#include <algorithm>
namespace astro {
double battery_step(Battery& b, double net, double dt) {
    if (net >= 0) {
        double p = std::min(net, b.max_charge_w);
        double room = (b.capacity_wh - b.energy_wh) * 3600.0 / dt / b.charge_eff;
        p = std::min(p, room);
        b.energy_wh += p * b.charge_eff * dt / 3600.0;
        return p;
    }
    double want = std::min(-net, b.max_discharge_w);
    double avail = b.energy_wh * 3600.0 / dt * b.discharge_eff;
    double p = std::min(want, avail);
    b.energy_wh -= p / b.discharge_eff * dt / 3600.0;
    if (b.energy_wh < 0) b.energy_wh = 0;
    return -p;
}
} // namespace astro
