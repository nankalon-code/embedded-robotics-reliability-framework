#include "../firmware/src/schedule.h"
#include <cstdio>

int main() {
    using namespace lab;
    if (count != 102) return 1;
    int samples = 0;
    for (int index = 0; index < count; ++index) {
        auto t = schedule[index];
        if (!t.valid()) return 2;
        for (int i = 0; i < t.cycles; ++i) {
            int wait = t.wait(i);
            if (wait < 0 || wait > t.wait_ms || (!t.active(i) && wait)) return 3;
            if (t.ramp && i == t.onset + t.duration - 1 && wait != t.wait_ms) return 4;
            if (t.ramp && i == t.onset && wait != 0) return 5;
            ++samples;
        }
    }
    if (Trial{10,0,1,0,36,0,false}.valid() ||
        Trial{10,0,1,0,0,33,false}.valid() ||
        Trial{10,0,1,0,0,0,true}.valid()) return 6;
    std::printf("%d planned cycles checked\n", samples);
    return samples != 37200;
}
