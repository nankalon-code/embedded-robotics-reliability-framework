"""Run a fixed five-restart campaign on one V5 board."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from live_v5 import PLAN, choose, run

ROOT = Path(__file__).resolve().parent
COUNT = 5


def connect(identity=None):
    import serial
    from serial.tools.list_ports import comports

    ports = list(comports())
    path = choose(ports)
    device = next(p for p in ports if p.device == path)
    if not device.serial_number or (identity and identity != device.serial_number):
        raise ValueError("Unexpected USB identity")
    s = serial.Serial(path, 115200, timeout=2)
    try:
        time.sleep(0.5)
        s.reset_input_buffer()
        s.write(b"Q")
        tag, boot, ready, count = s.readline().strip().split(b",")
        if (tag, ready, count) != (b"ERRF5", b"1", b"8"):
            raise ValueError("V5 not ready")
        s.write(b"?")
        tag, b, reset, ready, _ = s.readline().strip().split(b",")
        if (tag, b, ready) != (b"READY", boot, b"1"):
            raise ValueError("Boot changed during handshake")
        return s, device.serial_number, int(boot), int(reset)
    except BaseException:
        s.close()
        raise


def main():
    import serial

    folder = (
        ROOT / "live-v6-runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    )
    folder.mkdir(parents=True)
    s, identity, initial, _ = connect()
    seen = {initial}
    records = []
    try:
        for i in range(1, COUNT + 1):
            print(f"\nRestart {i}/{COUNT} | waiting for the same USB board", flush=True)
            s.write(b"!REBOOT\n")
            time.sleep(0.25)
            s.close()
            time.sleep(2)
            for attempt in range(12):
                try:
                    s, _, boot, reset = connect(identity)
                    break
                except (serial.SerialException, OSError, SystemExit, ValueError):
                    if attempt == 11:
                        raise
                    time.sleep(0.7)
            if boot in seen or reset != 3:
                raise ValueError(f"Restart unconfirmed {boot=} {reset=}")
            seen.add(boot)
            path = folder / f"boot-{i}"
            path.mkdir()
            records.append(dict(boot=boot, reset=reset))
            (folder / "boots.json").write_text(
                json.dumps(dict(initial=initial, records=records), indent=2)
            )
            result = run(s, path, boot, PLAN, False, f"BOOT {i}/{COUNT}")
            print(f"Stop lags (us) {[x['lag_us'] for x in result if x['stops']]}")
    finally:
        s.close()
    print("\033[2J\033[HESP32-S3 | V6 | 5 restarts verified | 1800 cycles")
    from bench_v6 import report

    print(report(folder))
    print(folder)


if __name__ == "__main__":
    main()
