# Embedded Robotics Reliability Framework

What happens when a robot controller stops sending fresh commands? This ESP32-S3 lab injects timing and command faults, monitors the receiver on a second core and plots the response in a terminal. It measures **virtual command output**. No motor is connected.

## Try it in 36 seconds

From the repository root with Python 3.10 or newer, replay the nine recorded trials. No board or extra packages are needed.

```sh
python3 live_v5.py --replay v5-session
```

Watch the **OUT** row. A `#` means active and a dot means blocked or idle. In the final trial, healthy messages return but the output stays blocked because the host withholds re-arm.

## V6 • Five independent software restarts

Run `python3 bench_v6.py v6-boots` to verify the [benchmark](v6-results.txt) from raw packets. Launch **Live-V6.command** to repeat it on the connected V5 board. This restarts the board five times and takes about 3½ minutes. [Method and limitations](V6-BENCHMARK.md)

## V5 • One recorded run

| Injected fault | Time from threshold to inhibition | Time from inhibition to fresh output |
|---|---:|---:|
| Missing heartbeat | 0.497 ms | 850.501 ms |
| Controller stall | 0.500 ms | 600.501 ms |
| Missing heartbeat, re-arm withheld | 0.500 ms | Stayed blocked |

[All 360 cycles across nine trials](v5-session/) came from one board and one boot. These are individual observations, not worst-case guarantees or physical stopping times.

## Run on hardware

Use an ESP32-S3 already running V5 with native USB. Install `pyserial` in your Python environment. Run `python3 live_v5.py --live` or open **Test-V5.command** on macOS. Choose 5 and then 8 to compare recovery with and without re-arm. See the [test guide](V5-LIVE.md) for individual faults.

The receiver rejects invalid timestamps. A command expires after 250 ms. A missed 100 ms task deadline can block output earlier. Recovery requires three healthy updates, an explicit host request and a fresh command. Earlier ML warnings are advisory.

## Reproduce or extend

- [V6 repeatability and second-board tests](V6.md)
- [Firmware configuration](firmware/platformio.ini) · [Receiver logic](firmware/src/receiver.h)
- [ML evaluation](V3.md) · [Deadline monitor](V4.md) · [Earlier experiments and builds](HISTORY.md)

This is a bench prototype. Physical stopping, independent emergency protection and robot restart behavior remain unverified.
