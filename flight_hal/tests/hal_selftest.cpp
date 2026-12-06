#include "simulated_hal.hpp"
#include <cstdio>
#include <cmath>
using namespace hal;
static int fails = 0;
#define CHECK(c, m) do { if (!(c)) { ++fails; std::printf("FAIL %d: %s\n", __LINE__, m); } } while (0)
int main() {
    SimClock clk;
    SimSensor s(clk, 10.0, 0.5);
    Reading r{};
    for (int i = 0; i < 1000; ++i) { CHECK(s.read(r) == Status::Ok && std::fabs(r.value - 10.0) <= 0.5 + 1e-12, "noise bound"); clk.advance(0.1); }
    s.inject_dropout(true); CHECK(s.read(r) == Status::SensorFault, "dropout"); s.inject_dropout(false);
    s.set_truth(20.0); s.inject_stuck(true); clk.advance(60);
    CHECK(s.read(r) == Status::Ok && r.confidence < 0.2, "stuck sensor -> low confidence");
    s.inject_stuck(false); s.inject_bias(2.0); s.read(r); CHECK(std::fabs(r.value - 22.0) <= 0.5 + 1e-9, "bias");
    SimRadio rad(clk, 100, 64);
    uint8_t f[64] = {1};
    CHECK(rad.send(0, f, 10) == Status::LinkDown, "link down");
    rad.set_link(0, true);
    CHECK(rad.send(0, nullptr, 10) == Status::InvalidArg && rad.send(0, f, 65) == Status::InvalidArg && rad.send(0, f, 0) == Status::InvalidArg, "args");
    CHECK(rad.send(0, f, 60) == Status::Ok && rad.send(0, f, 60) == Status::Busy, "rate budget");
    clk.advance(1.0); CHECK(rad.send(0, f, 60) == Status::Ok, "budget refills next second");
    uint8_t buf[8]; size_t n = 0;
    CHECK(rad.receive(0, buf, 8, n) == Status::NotReady, "empty rx");
    rad.inject_rx(0, std::vector<uint8_t>(20, 7));
    CHECK(rad.receive(0, buf, 8, n) == Status::NoSpace, "small buffer keeps frame");
    uint8_t big[32]; CHECK(rad.receive(0, big, 32, n) == Status::Ok && n == 20 && big[0] == 7, "rx");
    SimStorage st(100);
    uint8_t d[60] = {9};
    CHECK(st.write(1, d, 60) == Status::Ok && st.free_bytes() == 40, "write");
    CHECK(st.write(2, d, 60) == Status::NoSpace, "no space");
    CHECK(st.write(1, d, 30) == Status::Ok && st.free_bytes() == 70, "overwrite shrinks");
    CHECK(st.write_cycles() == 2, "wear counter");
    size_t ln = 0; uint8_t rb[64];
    CHECK(st.read(1, rb, 64, ln) == Status::Ok && ln == 30 && st.read(9, rb, 64, ln) == Status::NotReady, "read");
    SimWatchdog wd(clk, 5.0);
    clk.advance(4.0); CHECK(!wd.expired(), "not yet"); wd.kick(); clk.advance(4.0); CHECK(!wd.expired(), "kicked");
    clk.advance(2.0); CHECK(wd.expired(), "expired");
    std::printf(fails ? "HAL SELFTEST FAILED (%d)\n" : "HAL SELFTEST OK\n", fails);
    return fails ? 1 : 0;
}
