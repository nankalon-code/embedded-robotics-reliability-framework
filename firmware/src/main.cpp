#include <Arduino.h>
#include <esp_freertos_hooks.h>
#include <esp_heap_caps.h>
#include <esp_system.h>
#include <esp_timer.h>
#include "schedule.h"
#include "warning_v3.h"
#include "deadline_guard.h"
#include "legacy.h"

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
bool monitorReady = false;

// A different core can close the simulated gate even when loop() stops returning.
// Never print or wait while holding the cross-core lock.
void monitorDeadline(void *) {
    for (;;) {
        portENTER_CRITICAL(&guardLock);
        guard.poll(esp_timer_get_time());
        portEXIT_CRITICAL(&guardLock);
        vTaskDelay(1);
    }
}

void runTrial(int id, const lab::Trial &trial, bool advisory = false, bool guarded = false) {
    warning_v3::Predictor predictor;
    if (!ready || !trial.valid()) {
        Serial.println("ERROR setup");
        return;
    }
    uint8_t *held = nullptr;
    int64_t due = esp_timer_get_time() + period;
    if (guarded) {
        portENTER_CRITICAL(&guardLock);
        const bool started = monitorReady && guard.begin(due, period);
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
                Serial.printf("V4,%u,%d,%d,%lld,%lld,%lld,%d,%d,%lld,%lld,%d,%d,%u\n",
                              boot, id, i, due, start, finish, int(flags.warning),
                              int(flags.late), elapsed, verdict.detected_us,
                              int(verdict.by_monitor), int(verdict.closed), verdict.healthy);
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
    monitorReady = xTaskCreatePinnedToCore(monitorDeadline, "deadline", 3072,
            nullptr, 3, nullptr, 1 - core) == pdPASS;
    ready = idle && xTaskCreatePinnedToCore(compete, "competitor", 3072, nullptr,
            uxTaskPriorityGet(controller) + 1, &worker, core) == pdPASS &&
            esp_register_freertos_tick_hook_for_cpu(sampleTick, core) == ESP_OK;
}

void loop() {
    const int cmd = Serial.read();
    if (cmd == 'G') {
        Serial.printf("ERRF4,%u,%d,%d\n", boot, ready && monitorReady, freshCount);
    } else if (cmd == 'V') {
        Serial.printf("ERRF3,%u,%d,%d\n", boot, ready, freshCount);
    } else if (cmd == '?') {
        Serial.printf("READY,%u,%d,%d,%d\n", boot, int(esp_reset_reason()), ready, lab::count);
    } else if (cmd == '!' || cmd == '@' || cmd == '#') {
        char line[12] = {};
        size_t len = Serial.readBytesUntil('\n', line, sizeof(line)-1);
        if (cmd == '!' && !strcmp(line, "REBOOT")) ESP.restart();
        else if (!strcmp(line, "SMOKE")) runTrial(-1, {20, 3, 4, 10, 5, 4, false}, cmd != '!', cmd == '#');
        else if (cmd != '#' && len && len <= 3 && strspn(line,"0123456789") == len && atoi(line) < lab::count)
            runTrial(atoi(line), lab::schedule[atoi(line)], cmd == '@');
        else if ((cmd == '@' || cmd == '#') && len == 3 && strspn(line,"0123456789") == len &&
                 atoi(line) >= 200 && atoi(line) < 200 + freshCount)
            runTrial(atoi(line), fresh[atoi(line) - 200], true, cmd == '#');
        else Serial.println("ERROR command");
    } else {
        legacy(cmd);
    }
}
