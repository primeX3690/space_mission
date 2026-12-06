#include "simulated_hal.hpp"
#include <cmath>
#include <cstring>

namespace hal {

Status SimSensor::read(Reading& out) {
    if (dropout_) return Status::SensorFault;
    lcg_ = lcg_ * 1664525u + 1013904223u;
    double n = (static_cast<double>(lcg_ >> 8) / 16777216.0 - 0.5) * 2.0 * noise_;   // deterministic bounded noise
    double v = stuck_ ? stuck_val_ : truth_ + bias_ + n;
    last_ = v;
    out.value = v;
    out.timestamp_s = clk_.now_s();
    double stale = stuck_ ? (clk_.now_s() - last_ts_) : 0.0;     // stuck hint: confidence decays while value is frozen
    if (!stuck_) last_ts_ = clk_.now_s();
    out.confidence = stuck_ ? std::exp(-stale / 30.0) : 1.0;
    return Status::Ok;
}

Status SimRadio::send(int link, const uint8_t* data, size_t len) {
    if (!data || len == 0 || len > max_frame_) return Status::InvalidArg;
    if (!link_up(link)) return Status::LinkDown;
    long w = static_cast<long>(clk_.now_s());
    if (w != window_) { window_ = w; used_ = 0; }
    if (used_ + len > rate_) return Status::Busy;
    used_ += len;
    ++sent_;
    return Status::Ok;
}

Status SimRadio::receive(int link, uint8_t* buf, size_t cap, size_t& len) {
    auto& q = rx_[link];
    if (q.empty()) return Status::NotReady;
    if (q.front().size() > cap) return Status::NoSpace;       // caller buffer too small; frame stays queued
    len = q.front().size();
    std::memcpy(buf, q.front().data(), len);
    q.pop_front();
    return Status::Ok;
}

Status SimStorage::write(uint32_t key, const uint8_t* data, size_t len) {
    if (!data && len) return Status::InvalidArg;
    size_t old = kv_.count(key) ? kv_[key].size() : 0;
    if (used_ - old + len > cap_) return Status::NoSpace;
    kv_[key].assign(data, data + len);
    used_ = used_ - old + len;
    ++cycles_;
    return Status::Ok;
}

Status SimStorage::read(uint32_t key, uint8_t* buf, size_t cap, size_t& len) {
    auto it = kv_.find(key);
    if (it == kv_.end()) return Status::NotReady;
    if (it->second.size() > cap) return Status::NoSpace;
    len = it->second.size();
    std::memcpy(buf, it->second.data(), len);
    return Status::Ok;
}

} // namespace hal
