# V5 • Try a fault yourself

Connect the flashed S3 using its native USB port and close other serial monitors. Open Test-V5.command on macOS. Choose 5 to interrupt the heartbeat, then 8 to repeat with re-arm withheld. Compare the OUT row. Each # means the virtual output was active at that sample. A dot means it was off. Choose 6 to stall the controller. The STOP frame should precede the stalled cycle's completion. Choose 9 for all nine trials. Each trial lasts four seconds and ends disarmed.

Live-V5.command runs everything. Replay-V5.command replays the saved frames without touching the board. For other terminals use Python 3.10+ and pyserial for live capture.

```sh
python3 live_v5.py --live --profile 5
python3 live_v5.py --live --profile 5 --hold
python3 live_v5.py --live --profile 6
python3 live_v5.py --live
python3 live_v5.py --replay v5-session --quiet
```

The board generates timestamped virtual commands every 100 ms. USB selects a profile, receives results and sends the lab re-arm request automatically after three healthy probes unless withheld. The next fresh command is required to activate output. The test does not simulate an operator deciding it is safe to move. The heartbeat interruption happens inside firmware. Disconnecting USB is a different experiment.

CMD shows a dot for accepted, D duplicate, O old, F future, S stale, M missing, ? healthy probe, R re-arm and A denied. An isolated invalid packet cannot refresh the previous command, which remains valid for up to 250 ms from issue. A missed 100 ms job deadline can inhibit earlier. The response graph rounds to 50 ms bands and clips at 200 ms. Exact values are in the raw frames.

Each V5 frame contains boot, profile, cycle, release, issue (0 if missing), receiver time, result code, armed, active, consecutive probes, arm request and last accepted issue. STOP records boot, profile, pending cycle, cause (1 deadline or 2 expiry), limit and detection. Times use the ESP32 clock in microseconds. Results report lag from limit to detection and resume time from detection to the first accepted command. The firmware clears the virtual output after each trial. No motor, sensor or physical shutdown is tested.

See [the next robot experiment](V5.md) for the staged physical validation plan. V5 uses deterministic checks. The earlier V3/V4 ML modes are still separate.

## Recorded S3 run

[All nine trials](v5-session/results.csv) passed on one boot with 360 measured cycles. The heartbeat loss caused inhibition 497 µs after expiration and a fresh accepted command 850.501 ms after inhibition. The stalled cycle lasted 311 ms. The monitor inhibited at 100.500 ms, 210.500 ms before the receiver processed the delayed command. Recovery took 600.501 ms. With re-arm withheld the heartbeat loss caused inhibition 500 µs after expiration and no subsequent activation. These single-run timings do not establish worst-case performance.

Verified application SHA-256 `c166edfc99652a00d48a0b27ab2d0ec26d569b20be195e910f40a40a9dd9c6c4`.
