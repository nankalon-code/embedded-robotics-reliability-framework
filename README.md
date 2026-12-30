# Embedded Robotics Reliability Framework

When a robot controller stalls, how long can its last command remain active? This ESP32-S3 experiment injects faults, tracks deadlines on a second core and plots the response in your terminal. The board controls a **virtual output**. No motors are attached.

## Reproduce the results

Use Python 3.10+ from the repository root. The included recordings need no board or extra packages.

```sh
python3 bench_v6.py v6-boots
python3 live_v5.py --replay v5-session
```

The first command verifies five boots from raw USB frames. The second replays a 36-second demo. Watch the **OUT** row. In the final trial, healthy messages return but output stays blocked because the host withholds re-arm.

## What we measured

One board completed **45 trials and 1,800 cycles across five software restarts**. All 15 expected interruptions occurred. Ten recovered after re-arm and five stayed blocked.

| Policy | Extra interruptions in 30 trials | Median lag after stall deadline |
|---|---:|---:|
| Ideal 200 ms timeout · replay | 20 | 0 ms |
| Ideal 205 ms timeout · replay | 0 | 5 ms |
| Ideal 250 ms timeout · replay | 0 | 50 ms |
| ESP32-S3 monitor · measured | 0 | 0.5 ms |

Compared with the 205 ms replay, the monitor acted 4.5 ms earlier on stalls and about 45.5 ms later on heartbeat loss. The receiver allows 250 ms of command silence. These timings describe one bench setup. Physical stopping distance remains unmeasured.

[Full results](v6-results.txt) · [Method and limitations](V6-BENCHMARK.md) · [Second-board protocol](V6.md)

## Run a live test

Use one compatible S3 running [V5 firmware](firmware/src), native USB and Python with `pyserial`. Run `python3 live_v5.py --live` for one suite or `python3 boot_v6.py` for five software restarts. V6 keeps the firmware fixed. On macOS, open **Test-V5.command** or **Live-V6.command**.

[Fault menu](V5-LIVE.md) · [ML evaluation](V3.md) · [Deadline monitor](V4.md) · [Build and experiment history](HISTORY.md)
