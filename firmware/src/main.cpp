#include <Arduino.h>
#include <esp_timer.h>

struct Sample {
    int64_t due, start, finish;
    uint32_t heap, wait_ms;
};
static Sample trace[100];
static constexpr int period = 100000;
static volatile uint32_t sink;

void setup() { Serial.begin(115200); }

void loop() {
    const int cmd = Serial.read();
    const bool experiment = cmd >= 'a' && cmd <= 'o';
    if (!experiment && cmd != 'B') { delay(10); return; }
    const int profile = experiment ? (cmd - 'a') % 5 : 0;
    const int variant = experiment ? (cmd - 'a') / 5 : 0;
    const int onset = 20 + variant * 7;
    int cycle = 0;
    int64_t due = esp_timer_get_time() + period;
    for (auto &s : trace) {
        while (esp_timer_get_time() < due) delay(1);
        s.due = due;
        const int k = cycle++ - onset;
        // Controlled task blocking, not CPU saturation. No peripheral writes.
        s.wait_ms = 0;
        if (profile == 1) s.wait_ms = 70 + 10 * variant;
        if (profile == 2 && k >= 0 && k < 25) s.wait_ms = 10 + 5 * k;
        if (profile == 3 && k == 0) s.wait_ms = 200 + 75 * variant;
        if (profile == 4 && ((k >= 0 && k < 3) || (k >= 35 && k < 38)))
            s.wait_ms = 110 + 15 * variant;
        s.start = esp_timer_get_time();
        // Repeatable synthetic task. No external pins are driven.
        for (int j = 0; j < 10000; ++j) sink = sink * 33u + j;
        if (s.wait_ms) delay(s.wait_ms);
        s.finish = esp_timer_get_time();
        s.heap = ESP.getFreeHeap();
        due += period;
    }
    int i = 0;
    for (const auto &s : trace) {
        if (experiment)
            Serial.printf("LAB1,%c,%d,%lld,%lld,%lld,%u,%u\n", cmd, i++, s.due, s.start, s.finish, s.heap, s.wait_ms);
        else Serial.printf("ERRF,%d,%lld,%lld,%lld,%u\n", i++, s.due, s.start, s.finish, s.heap);
    }
}
