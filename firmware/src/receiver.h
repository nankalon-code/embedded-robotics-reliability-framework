#pragma once
#include <stdint.h>

namespace v5 {
// Virtual receiver. All timestamps use the board's monotonic microsecond clock.
struct Receiver {
    enum Result { ACCEPT, DUPLICATE, OLD, FUTURE, STALE, PROBE, MISSING, REARM, DENIED };
    enum Cause { NONE, DEADLINE, EXPIRED };
    static constexpr int64_t ttl = 250000;
    int64_t deadline = 0, last = 0, observed = 0, barrier = 0, trip = 0, limit = 0;
    unsigned good = 0;
    bool armed = false, moving = false;
    Cause cause = NONE;

    void start(int64_t now) {
        *this = Receiver{};
        armed = true; // explicit start of a bounded lab trial
        barrier = now;
    }
    bool poll(int64_t now) {
        if (!armed) return false;
        const bool expired = moving && now - last >= ttl;
        const bool late = deadline && now > deadline;
        if (!expired && !late) return false;
        cause = expired && (!late || last + ttl <= deadline) ? EXPIRED : DEADLINE;
        limit = cause == EXPIRED ? last + ttl : deadline;
        trip = now;
        good = 0;
        armed = moving = false;
        return true;
    }
    Result update(int64_t now, int64_t issued, bool request) {
        poll(now);
        const bool late = deadline && now > deadline;
        deadline = 0;
        Result result = ACCEPT;
        if (!issued) result = MISSING;
        else if (issued > now) result = FUTURE;
        else if (now - issued >= ttl) result = STALE;
        else if (issued == observed) result = DUPLICATE;
        else if (issued < observed || issued <= barrier) result = OLD;
        if (result != ACCEPT || late || (!armed && issued <= trip)) {
            good = 0;
            return result == ACCEPT ? DENIED : result;
        }
        observed = issued;
        if (!armed) {
            if (request && good == 3) {
                armed = true;
                barrier = now;
                good = 0;
                return REARM;
            }
            if (good < 3) ++good;
            return PROBE;
        }
        last = issued;
        moving = true;
        return ACCEPT;
    }
};
}
