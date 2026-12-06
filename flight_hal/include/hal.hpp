// Flight Hardware Abstraction Layer interfaces. Mesh and Space Grid OS talk to hardware ONLY through these. Real drivers
// implement the same interfaces; simulated ones live in simulated_hal.cpp. No exceptions, every call returns a Status,
// all values SI, all calls bounded-time.
#pragma once
#include <cstddef>
#include <cstdint>

namespace hal {

enum class Status : int { Ok = 0, Timeout = -1, SensorFault = -2, Busy = -3, NoSpace = -4, InvalidArg = -5, NotReady = -6, LinkDown = -7 };

struct Reading { double value; double timestamp_s; double confidence; };   // confidence in [0,1]

class IClock { public: virtual ~IClock() = default; virtual double now_s() const = 0; };
class ISensor { public: virtual ~ISensor() = default; virtual Status read(Reading& out) = 0; };

class IRadio {
public:
    virtual ~IRadio() = default;
    virtual Status send(int link, const uint8_t* data, size_t len) = 0;                  // Busy if per-second rate budget exhausted
    virtual Status receive(int link, uint8_t* buf, size_t cap, size_t& len) = 0;         // NotReady if nothing queued
    virtual bool link_up(int link) const = 0;
};

class IStorage {
public:
    virtual ~IStorage() = default;
    virtual Status write(uint32_t key, const uint8_t* data, size_t len) = 0;
    virtual Status read(uint32_t key, uint8_t* buf, size_t cap, size_t& len) = 0;
    virtual size_t free_bytes() const = 0;
    virtual uint64_t write_cycles() const = 0;
};

class IWatchdog { public: virtual ~IWatchdog() = default; virtual void kick() = 0; virtual bool expired() const = 0; };

} // namespace hal
