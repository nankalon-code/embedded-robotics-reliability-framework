# Beat the deadline

Open **Show-V3.command** on this Mac. Choose 1 for three live rounds, or 2 for an offline replay. The audience challenge and speaker notes are on page 7 of ERRF-V3-Field-Guide.pdf. **Live-V3.command** records a fresh 18-trial suite to a new folder. Close other serial monitors first. Use the board already running V3.

**W** is a warning about the next three cycles. **X** is a confirmed late completion. The graph marks values above 150 ms with triangles. The text reports exact peaks. Replays use fixed visual intervals. Real measurements are retained in both modes.

For other computers use Python 3.12. Install pyserial for a USB session. From the extracted demo folder run:

```sh
python3 live_v3.py --replay session --demo
python3 live_v3.py --replay session --quiet
python3 live_v3.py --live --demo
```

The saved session contains 1,440 measured cycles from one boot, separate from training. Review the raw files, manifest, cycle table and run summary before quoting the results. The current build targets the specific 16 MB ESP32-S3 setup. Confirm chip variant and flash layout before using another device.
