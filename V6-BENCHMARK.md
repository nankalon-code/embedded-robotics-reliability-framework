# V6 • When should a robot stop accepting a command?

The board runs the same V5 receiver throughout. V6 evaluates that receiver across software restarts. It changes the test harness only. The output is a software flag. A physical driver may continue moving after the flag changes.

## Reproduce

Open Replay-V6.command or run the following from this folder. Python 3.10+ is sufficient for offline verification.

```sh
python3 bench_v6.py v6-boots
```

To collect new data, use one S3 already running V5. Close other serial monitors, install pyserial and run Live-V6.command or `python3 boot_v6.py`. The launcher restarts the board five times. It checks the USB identity locally, requires a distinct boot ID and a software reset reason for each run, plots the results and saves raw frames in live-v6-runs. A partial campaign fails validation. Save any failed attempts separately.

## What counts as a pass?

Each boot runs nine four-second trials. The host checks 40 cycles per trial and validates the clock, packet injection, rejection code, output state, monitor events, re-arm and subsequent command. Each test starts from a fresh receiver.

- Healthy traffic, duplicate, reordered, future, stale and CPU-load trials should produce no cutoffs. A single rejected packet must never extend command life.
- Six missing messages should expire the last accepted command after 250 ms. A separate trial repeats this interruption with re-arm withheld.
- A 310 ms task stall should be detected just after the 100 ms deadline while the job is pending.
- When enabled, the host sends re-arm after three healthy probes. A new accepted command must follow. The held trial must stay inhibited.

## Reading the benchmark

Each lag is measured from the relevant threshold to inhibition on the S3 clock. Each recovery spans inhibition to the next accepted command. USB scheduling can affect recovery. The held trial has no recovery time. The table uses medians by scenario. Reported peaks are the largest observed measurements.

The timeout comparison replays each recorded stream to its first cutoff. It retains the S3 packet validation decisions and original issue times. An ideal timer expires exactly at the last accepted issue time plus the selected timeout. The 200, 205, 225 and 250 ms settings are exploratory. Only the S3 row comes from measured inhibition events. The model assumes zero scheduling delay. An extra cut means interruption during a trial whose specified behavior was to maintain output. A negative heartbeat lag means earlier than the 250 ms policy threshold.

These trials cover one clock, one board, one firmware build, deterministic injection and warm restarts. They do not establish cold-start behavior, field failure rates, real motor response or worst-case timing. No additional ML training or resource profiling is part of this benchmark.

## The robotics question

Can a controller tolerate one invalid update while minimizing unwanted travel after a stall? Start with an encoder-equipped wheel on a secured test fixture. Record the deadline, inhibit, driver output, wheel speed and time to rest on a shared timeline. Compare a tuned timeout and the monitor under the same load and varying packet delays. Keep the same independent emergency stop and restart procedure. Report unwanted interruptions per hour alongside speed decay and encoder travel after the deadline. A later vehicle test is needed to measure ground stopping distance.

## What the five boots showed

[Recomputed results](v6-results.txt) cover 1,800 cycles across 45 trials. All 15 intended inhibitions occurred. Ten recovered after the host requested re-arm and five remained blocked. Inhibition lag ranged from 497 to 501 µs. The largest healthy response was 1.014 ms.

In the ideal 200 ms replay, a single rejected update left a 200 ms interval between valid issue times. Processing took additional time, so the timeout expired before the replacement arrived. That produced 20 extra cuts in 30 trials where none was intended. The 205 ms replay and the real S3 both avoided extra cuts. The S3 responded 4.5 ms earlier to a stall but about 45.5 ms later to heartbeat loss than that replay. The latter difference mainly reflects the configured 250 ms lifetime. To isolate the value of the separate monitor, test both policies on hardware at the same command lifetime while varying arrival jitter and fault onset.
