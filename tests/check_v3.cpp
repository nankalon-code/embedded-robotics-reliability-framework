#include "../firmware/src/warning_v3.h"
#include <cstdio>
int main() {
    int trial, seq, us, left, expected, late, prior = -1, n = 0;
    warning_v3::Predictor predictor;
    while (std::scanf("%d,%d,%d,%d,%d,%d", &trial, &seq, &us, &left, &expected, &late) == 6) {
        if (prior != trial) {
            if (seq != 0 || trial != prior + 1) return 1;
            predictor = warning_v3::Predictor();
            prior = trial;
        }
        auto s = predictor.observe(us, left);
        if (s.warning != expected || s.late != late) {
            std::fprintf(stderr, "Mismatch at trial %d cycle %d\n", trial, seq);
            return 2;
        }
        ++n;
    }
    std::printf("%d predictions and deadline flags checked\n", n);
    return n == 37200 && prior == 101 ? 0 : 3;
}
