#include <Arduino.h>
#include <esp_freertos_hooks.h>
#include <esp_heap_caps.h>
#include <esp_system.h>
#include <esp_timer.h>
#include "schedule.h"
#include "warning_v3.h"
#include "deadline_guard.h"
#include "legacy.h"
#include "receiver.h"

namespace {
constexpr lab::Trial fresh[] = {
#include "fresh.inc"
};
constexpr int freshCount = sizeof(fresh) / sizeof(*fresh);
TaskHandle_t worker, idle, controller;
volatile uint32_t ticks, idleTicks, workTicks, busyElapsed;
uint32_t boot;
bool ready;
constexpr uint32_t caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;

// Tick sampling estimates how often each task is running on the controller core.
void IRAM_ATTR sampleTick() {
    const auto task = xTaskGetCurrentTaskHandle();
    ++ticks;
    if (task == idle) ++idleTicks;
    if (task == worker) ++workTicks;
}

void compete(void *) {
    for (;;) {
        uint32_t ms = 0;
        xTaskNotifyWait(0, UINT32_MAX, &ms, portMAX_DELAY);
        const int64_t begin = esp_timer_get_time();
        while (esp_timer_get_time() - begin < ms * 1000) {
            asm volatile("nop");
        }
        busyElapsed = esp_timer_get_time() - begin;
        xTaskNotifyGive(controller);
    }
}

portMUX_TYPE guardLock = portMUX_INITIALIZER_UNLOCKED;
v4::DeadlineGuard guard;
v5::Receiver receiver;
bool monitorReady = false;

// Fixed-size FIFO: no heap use, blocking calls or USB writes under guardLock.
struct Frame {
    int id, seq;
    int64_t due, start, finish, inference, detected;
    int warning, late, monitor, closed;
    unsigned healthy;
    bool event;
    int alarm;
    bool command;
};
constexpr unsigned capacity = 32;
Frame frames[capacity];
unsigned head = 0, tail = 0;
bool overflow = false;
int trialId = 0, sequence = 0;
int64_t releaseUs = 0;
bool previousLate = false, demo = false;

void enqueueLocked(const Frame &frame) {
    if ((head + 1) % capacity == tail) {
        overflow = true;
        guard.stop();
        return;
    }
    frames[head] = frame;
    head = (head + 1) % capacity;
}

void reportFrames(void *) {
    for (;;) {
        Frame f{};
        portENTER_CRITICAL(&guardLock);
        const bool available = head != tail;
        if (available) {
            f = frames[tail];
            tail = (tail + 1) % capacity;
        }
        portEXIT_CRITICAL(&guardLock);
        if (!available) {
            vTaskDelay(1);
            continue;
        }
        if (f.alarm) {
            Serial.printf("STOP,%u,%d,%d,%d,%lld,%lld\n",boot,f.id,f.seq,f.alarm,f.due,f.detected);
        } else if (f.command) {
            Serial.printf("V5,%u,%d,%d,%lld,%lld,%lld,%d,%d,%d,%u,%d,%lld\n",
                          boot,f.id,f.seq,f.due,f.start,f.finish,f.warning,f.late,
                          f.closed,f.healthy,f.monitor,f.inference);
        } else if (f.event) {
            Serial.printf("TRIP,%u,%d,%d,%lld,%lld\n", boot, f.id, f.seq,
                          f.due + period, f.detected);
        } else {
            Serial.printf("V4,%u,%d,%d,%lld,%lld,%lld,%d,%d,%lld,%lld,%d,%d,%u\n",
                          boot, f.id, f.seq, f.due, f.start, f.finish, f.warning,
                          f.late, f.inference, f.detected, f.monitor, f.closed, f.healthy);
        }
    }
}

#include "lab_v5.h"

// A different core can close the simulated gate even when loop() stops returning.
// Never print or wait while holding the cross-core lock.
void monitorDeadline(void *) {
    for (;;) {
        portENTER_CRITICAL(&guardLock);
        const int64_t now = esp_timer_get_time();
        checkReceiver(now);
        if (guard.poll(now) && demo && !previousLate) {
            Frame f{};
            f.id = trialId;
            f.seq = sequence;
            f.due = releaseUs;
            f.detected = now;
            f.event = true;
            enqueueLocked(f);
        }
        portEXIT_CRITICAL(&guardLock);
        vTaskDelay(1);
    }
}

void runTrial(int id, const lab::Trial &trial, bool advisory = false, bool guarded = false, bool recover = false) {
    warning_v3::Predictor predictor;
    if (!ready || !trial.valid()) {
        Serial.println("ERROR setup");
        return;
    }
    uint8_t *held = nullptr;
    int64_t due = esp_timer_get_time() + period;
    if (guarded) {
        portENTER_CRITICAL(&guardLock);
        trialId = id;
        sequence = 0;
        previousLate = false;
        releaseUs = due;
        demo = recover;
        overflow = false;
        const bool started = monitorReady && head == tail && guard.begin(due, period, recover);
        portEXIT_CRITICAL(&guardLock);
        if (!started) {
            Serial.println("ERROR monitor");
            return;
        }
    }
    for (int i = 0; i < trial.cycles; ++i, due += period) {
        while (esp_timer_get_time() < due) delay(1);
        if (!Serial) break;
        const bool active = trial.active(i);
        const int cpu = active ? trial.cpu_ms : 0;
        const int wait = trial.wait(i);
        const int bytes = active ? trial.kib * 1024 : 0;
        const int64_t start = esp_timer_get_time();
        if (bytes && !held) {
            if (heap_caps_get_free_size(caps) >= unsigned(bytes) + 65536u)
                held = static_cast<uint8_t *>(heap_caps_malloc(bytes, caps));
            if (!held) {
                Serial.println("ERROR allocation");
                break;
            }
            memset(held, 0xa5, bytes);
        } else if (!bytes && held) {
            heap_caps_free(held);
            held = nullptr;
        }
        busyElapsed = 0;
        if (cpu) {
            xTaskNotify(worker, cpu, eSetValueWithOverwrite);
            if (!ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(150))) {
                Serial.println("ERROR worker");
                break;
            }
        }
        for (int j = 0; j < 10000; ++j) sink = sink * 33u + j;
        if (wait) delay(wait);
        int64_t finish;
        v4::Decision verdict{};
        if (guarded) {
            portENTER_CRITICAL(&guardLock);
            finish = esp_timer_get_time();
            verdict = guard.complete(finish, i + 1 == trial.cycles);
            previousLate = verdict.detected_us != 0;
            ++sequence;
            releaseUs += period;
            portEXIT_CRITICAL(&guardLock);
        } else {
            finish = esp_timer_get_time();
        }
        // Advisory-only output. It never restarts or controls hardware.
        if (advisory) {
            const auto begin = esp_timer_get_time();
            const auto flags = predictor.observe(finish - due, trial.cycles - i - 1);
            const auto elapsed = esp_timer_get_time() - begin;
            if (guarded) {
                const Frame packet{id, i, due, start, finish, elapsed, verdict.detected_us,
                                   int(flags.warning), int(flags.late), int(verdict.by_monitor),
                                   int(verdict.closed), verdict.healthy, false, 0, false};
                portENTER_CRITICAL(&guardLock);
                if (!overflow) enqueueLocked(packet);
                const bool failed = overflow;
                portEXIT_CRITICAL(&guardLock);
                if (failed) {
                    Serial.println("ERROR telemetry overflow");
                    break;
                }
                continue;
            }
            Serial.printf("V3,%u,%d,%d,%lld,%lld,%lld,%d,%d,%lld\n",
                          boot, id, i, due, start, finish, int(flags.warning),
                          int(flags.late), elapsed);
            continue;
        }
        const auto freeBytes = heap_caps_get_free_size(caps);
        const auto low = heap_caps_get_minimum_free_size(caps);
        const auto largest = heap_caps_get_largest_free_block(caps);
        Serial.printf("V2,%u,%d,%d,%lld,%lld,%lld,%u,%u,%u,%d,%d,%u,%u,%u,%u\n",
                      boot, id, i, due, start, finish, freeBytes, low, largest,
                      held ? bytes : 0, wait, busyElapsed, ticks, idleTicks, workTicks);
    }
    if (guarded) {
        portENTER_CRITICAL(&guardLock);
        guard.stop();
        portEXIT_CRITICAL(&guardLock);
    }
    if (held) heap_caps_free(held);
}
} // namespace

void setup() {
    Serial.begin(115200);
    Serial.setTimeout(500);
    boot = esp_random();
    controller = xTaskGetCurrentTaskHandle();
    const int core = xPortGetCoreID();
    idle = xTaskGetIdleTaskHandleForCPU(core);
    monitorReady = xTaskCreatePinnedToCore(reportFrames, "report", 4096,
            nullptr, 2, nullptr, 1 - core) == pdPASS &&
            xTaskCreatePinnedToCore(monitorDeadline, "deadline", 3072,
            nullptr, 3, nullptr, 1 - core) == pdPASS;
    ready = idle && xTaskCreatePinnedToCore(compete, "competitor", 3072, nullptr,
            uxTaskPriorityGet(controller) + 1, &worker, core) == pdPASS &&
            esp_register_freertos_tick_hook_for_cpu(sampleTick, core) == ESP_OK;
}

void loop() {
    const int cmd = Serial.read();
    if (cmd == 'Q') {
        Serial.printf("ERRF5,%u,%d,8\n",boot,ready && monitorReady);
    } else if (cmd >= '0' && cmd <= '7') {
        commandTrial(cmd-'0');
    } else if (cmd == 'R') {
        Serial.printf("ERRF4R,%u,%d,%d\n", boot, ready && monitorReady, freshCount);
    } else if (cmd == 'G') {
        Serial.printf("ERRF4,%u,%d,%d\n", boot, ready && monitorReady, freshCount);
    } else if (cmd == 'V') {
        Serial.printf("ERRF3,%u,%d,%d\n", boot, ready, freshCount);
    } else if (cmd == '?') {
        Serial.printf("READY,%u,%d,%d,%d\n", boot, int(esp_reset_reason()), ready, lab::count);
    } else if (cmd == '!' || cmd == '@' || cmd == '#' || cmd == '~') {
        char line[12] = {};
        size_t len = Serial.readBytesUntil('\n', line, sizeof(line)-1);
        if (cmd == '!' && !strcmp(line, "REBOOT")) ESP.restart();
        else if (!strcmp(line, "SMOKE")) runTrial(-1, {20, 3, 4, 10, 5, 4, false}, cmd != '!', cmd == '#' || cmd == '~', cmd == '~');
        else if (cmd != '#' && cmd != '~' && len && len <= 3 && strspn(line,"0123456789") == len && atoi(line) < lab::count)
            runTrial(atoi(line), lab::schedule[atoi(line)], cmd == '@');
        else if ((cmd == '@' || cmd == '#' || cmd == '~') && len == 3 && strspn(line,"0123456789") == len &&
                 atoi(line) >= 200 && atoi(line) < 200 + freshCount)
            runTrial(atoi(line), fresh[atoi(line) - 200], true, cmd == '#' || cmd == '~', cmd == '~');
        else Serial.println("ERROR command");
    } else {
        legacy(cmd);
    }
}
