#pragma once
#include <stdint.h>

namespace warning_v3 {
inline bool classify(const float f[3]) {
#include "trained_v3.inc"
}

struct Status {
    bool warning;
    bool late;
};

class Predictor {
    int64_t older = 0, previous = 0;
    int samples = 0, cooldown = 0;

public:
    // Construct one predictor per trial. A warning never changes the task's output.
    Status observe(int64_t response, int remaining) {
        const bool late = response > 100000;
        bool warn = false;
        if (cooldown > 0) {
            --cooldown;
        } else if (!late && samples >= 2 && remaining >= 3) {
            const auto currentStep = response - previous;
            const auto priorStep = previous - older;
            const auto smaller = currentStep < priorStep ? currentStep : priorStep;
            const auto rise = smaller > 0 ? smaller : 0;
            const float fields[] = {float(response), float(rise), float(response + 3 * rise)};
            warn = classify(fields);
            if (warn) cooldown = 2;
        }
        older = previous;
        previous = response;
        ++samples;
        return {warn, late};
    }
};
} // namespace warning_v3
