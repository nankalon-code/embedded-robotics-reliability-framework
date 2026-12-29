"""Find the ERRF board and save a fresh terminal trace."""

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def choose(ports):
    devices = [
        p.device
        for p in ports
        if p.vid == 0x303A
        and p.pid in (0x4001, 0x1001)
        and "ESP32-S3-DevKitC" in (p.description or "")
    ]
    if len(devices) != 1:
        raise SystemExit(
            "Expected one native Espressif CDC port. Check USB or specify --port for the ERRF board."
        )
    return devices[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--port")
    group.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    cmd = [sys.executable, "-B", str(root / "record.py")]
    if args.demo:
        return subprocess.call(cmd + ["--demo"])
    from serial.tools.list_ports import comports

    port = args.port or choose(comports())
    dest = root / "captures"
    dest.mkdir(exist_ok=True)
    path = dest / datetime.now().strftime("trace-%Y%m%d-%H%M%S-%f.csv")
    print(f"Using {port}. Recording 100 cycles. Allow about 12 seconds.", flush=True)
    rc = subprocess.call(cmd + ["--port", port, "--csv", str(path)])
    if rc == 0:
        print(f"Saved {path}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
