#pragma once
#include <cstdint>

namespace robot {
using Tick = std::uint32_t;
enum class State { waiting, running, tripped };
enum Fault : unsigned { sensor = 1, control = 2, inhibit = 4, configuration = 8 };

struct Status {
    State state;
    unsigned active;
    unsigned latched;
    bool permit_motion() const { return state == State::running; }
};

class Supervisor {
    struct Watch {
        Tick limit;
        Tick last = 0;
        bool seen = false;

        bool stale(Tick now) const {
            return !seen || Tick(now - last) >= limit;
        }
        void update(Tick now) {
            last = now;
            seen = true;
        }
    };
    Watch sensor_, control_;
    State state_ = State::waiting;
    unsigned latched_ = 0;

    unsigned faults(Tick now, bool blocked) const {
        unsigned bits = 0;
        if (sensor_.stale(now)) bits |= sensor;
        if (control_.stale(now)) bits |= control;
        if (blocked) bits |= inhibit;
        if (!sensor_.limit || !control_.limit) bits |= configuration;
        return bits;
    }

public:
    Supervisor(Tick sensor_ms, Tick control_ms)
        : sensor_{sensor_ms}, control_{control_ms} {}

    // Call from one execution context. Each true event represents new work.
    Status step(Tick now, bool new_sensor, bool control_done,
                bool blocked, bool arm_event = false) {
        // Check old timestamps first so a late arrival cannot hide a missed deadline.
        const unsigned prior = faults(now, blocked);
        if (new_sensor) sensor_.update(now);
        if (control_done) control_.update(now);
        const unsigned active = faults(now, blocked);

        if (state_ == State::running && prior) {
            state_ = State::tripped;
            latched_ = prior;
        } else if (arm_event && !active) {
            state_ = State::running;
            latched_ = 0;
        } else if (state_ == State::tripped) {
            latched_ |= active;
        }
        return {state_, active, latched_};
    }
};
} // namespace robot
