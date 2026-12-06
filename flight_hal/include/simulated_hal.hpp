#pragma once
#include "hal.hpp"
#include <cstdint>
#include <deque>
#include <map>
#include <vector>

namespace hal {

class SimClock : public IClock {
public:
    double now_s() const override { return t_; }
    void advance(double dt) { if (dt > 0) t_ += dt; }
private:
    double t_ = 0.0;
};

// Sensor with injectable faults: stuck-at, dropout, bias, bounded deterministic noise.
class SimSensor : public ISensor {
public:
    SimSensor(const SimClock& clk, double truth, double noise_amp = 0.0) : clk_(clk), truth_(truth), noise_(noise_amp) {}
    void set_truth(double v) { truth_ = v; }
    void inject_stuck(bool on) { stuck_ = on; if (on) stuck_val_ = last_; }
    void inject_dropout(bool on) { dropout_ = on; }
    void inject_bias(double b) { bias_ = b; }
    Status read(Reading& out) override;
private:
    const SimClock& clk_;
    double truth_, noise_, bias_ = 0.0, last_ = 0.0, stuck_val_ = 0.0;
    bool stuck_ = false, dropout_ = false;
    uint32_t lcg_ = 12345u;
    double last_ts_ = 0.0;
};

class SimRadio : public IRadio {
public:
    SimRadio(const SimClock& clk, size_t bytes_per_s, size_t max_frame) : clk_(clk), rate_(bytes_per_s), max_frame_(max_frame) {}
    void set_link(int link, bool up) { up_[link] = up; }
    void inject_rx(int link, const std::vector<uint8_t>& f) { rx_[link].push_back(f); }
    Status send(int link, const uint8_t* data, size_t len) override;
    Status receive(int link, uint8_t* buf, size_t cap, size_t& len) override;
    bool link_up(int link) const override { auto it = up_.find(link); return it != up_.end() && it->second; }
    size_t sent_frames() const { return sent_; }
private:
    const SimClock& clk_;
    size_t rate_, max_frame_, sent_ = 0, used_ = 0;
    long window_ = -1;
    std::map<int, bool> up_;
    std::map<int, std::deque<std::vector<uint8_t>>> rx_;
};

class SimStorage : public IStorage {
public:
    explicit SimStorage(size_t capacity) : cap_(capacity) {}
    Status write(uint32_t key, const uint8_t* data, size_t len) override;
    Status read(uint32_t key, uint8_t* buf, size_t cap, size_t& len) override;
    size_t free_bytes() const override { return cap_ - used_; }
    uint64_t write_cycles() const override { return cycles_; }
private:
    size_t cap_, used_ = 0;
    uint64_t cycles_ = 0;
    std::map<uint32_t, std::vector<uint8_t>> kv_;
};

class SimWatchdog : public IWatchdog {
public:
    SimWatchdog(const SimClock& clk, double timeout_s) : clk_(clk), timeout_(timeout_s), last_(clk.now_s()) {}
    void kick() override { last_ = clk_.now_s(); }
    bool expired() const override { return clk_.now_s() - last_ > timeout_; }
private:
    const SimClock& clk_;
    double timeout_, last_;
};

} // namespace hal
