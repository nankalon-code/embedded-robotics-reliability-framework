#pragma once
#include <cstdint>

namespace lab {
struct Trial {
    int cycles, onset, duration, wait_ms, cpu_ms, kib;
    bool ramp;
    bool valid() const {
        return cycles > 0 && cycles <= 3000 && onset >= 0 && onset <= cycles &&
               duration >= 0 && duration <= 35 && onset + duration <= cycles &&
               wait_ms >= 0 && wait_ms <= 430 && cpu_ms >= 0 && cpu_ms <= 35 &&
               kib >= 0 && kib <= 32 && (!ramp || duration > 1);
    }
    bool active(int i) const { return i >= onset && i < onset + duration; }
    int wait(int i) const {
        if (!active(i)) return 0;
        return ramp ? wait_ms * (i - onset) / (duration - 1) : wait_ms;
    }
};
constexpr Trial schedule[] = {
#include "trials.inc"
};
constexpr int count = sizeof(schedule) / sizeof(*schedule);
} // namespace lab
