#pragma once
#include <stdint.h>

namespace v4 {
// One sequential periodic job stream. Call under the same lock from both tasks.
// Closed means "reject simulated commands"; no actuator is connected.
struct Decision {
    int64_t detected_us;  // zero for on-time jobs
    bool by_monitor;
    bool closed;
    unsigned healthy;
};

class DeadlineGuard {
    int64_t deadline_ = 0;
    int64_t period_ = 0;
    int64_t detected_ = 0;
    bool closed_ = true;
    bool labRecovery_ = false;
    unsigned healthy_ = 0;

    void trip(int64_t now) {
        detected_ = now;
        closed_ = true;
        healthy_ = 0;
    }

public:
    bool active() const { return period_ != 0; }
    bool closed() const { return closed_; }

    // Recovery is opt-in for the virtual gate demo. Default trials stay latched.
    bool begin(int64_t release, int64_t period, bool labRecovery = false) {
        if (active() || period <= 0 || release < 0 || release > INT64_MAX - period)
            return false;
        labRecovery_ = labRecovery;
        period_ = period;
        deadline_ = release + period;
        detected_ = 0;
        healthy_ = 0;
        closed_ = false;
        return true;
    }

    bool poll(int64_t now) {
        if (!active() || detected_ || now <= deadline_) return false;
        trip(now);
        return true;
    }

    Decision complete(int64_t now, bool last) {
        if (!active()) return {0, false, true, 0};
        const bool monitor = detected_ != 0;
        if (!monitor && now > deadline_) trip(now);
        if (!detected_ && closed_ && healthy_ < 3) ++healthy_;
        if (labRecovery_ && closed_ && healthy_ == 3) closed_ = false;
        const Decision result{detected_, monitor, closed_, healthy_};
        if (!closed_) healthy_ = 0;
        if (last || deadline_ > INT64_MAX - period_) {
            stop();
        } else {
            deadline_ += period_;
            detected_ = 0;
        }
        return result;
    }

    void stop() {
        period_ = 0;
        closed_ = true;
        detected_ = 0;
        healthy_ = 0;
    }
};
} // namespace v4
