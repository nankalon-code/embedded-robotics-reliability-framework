"""Capture the ERRF LAB1 protocol or verify a saved hardware session offline."""

import argparse
import csv
import hashlib
import io
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from monitor import choose
from record import read_trace

profiles = ["baseline", "steady_wait", "ramp", "stall", "burst_pair"]
commands = "adbec" + "ihjfg" + "mokln"
assert sorted(commands) == list("abcdefghijklmno")


def requested(cmd, i):
    v, p = divmod(ord(cmd) - 97, 5)
    k = i - 20 - 7 * v
    return [
        0,
        70 + v * 10,
        10 + 5 * k if 0 <= k < 25 else 0,
        200 + 75 * v if k == 0 else 0,
        110 + 15 * v if k in (0, 1, 2, 35, 36, 37) else 0,
    ][p]


def parse(raw, cmd):
    data = []
    for i, line in enumerate(raw.decode("ascii").splitlines()):
        tag, key, *nums = line.split(",")
        seq, due, start, finish, heap, wait = map(int, nums)
        if (tag, key, seq, wait) != ("LAB1", cmd, i, requested(cmd, i)) or heap <= 0:
            raise ValueError("Invalid packet or injection schedule")
        data.append((seq, due, start, finish, heap))
    if len(data) != 100:
        raise ValueError("Expected exactly 100 samples")
    return read_trace(data)


def capture(dest, port):
    import serial
    from serial.tools.list_ports import comports

    port = port or choose(comports())
    dest.mkdir(exist_ok=False, parents=True)
    with serial.Serial(port, 115200, timeout=1) as dev:
        time.sleep(2)
        dev.reset_input_buffer()
        with (dest / "session.csv").open("x") as log:
            print("command,utc_request,port,sha256", file=log)
            for cmd in commands:
                stamp = datetime.now(timezone.utc).isoformat()
                dev.write(cmd.encode())
                buf = bytearray()
                limit = time.monotonic() + 24
                while buf.count(b"\n") < 100 and time.monotonic() < limit:
                    buf.extend(dev.readline())
                (dest / f"{cmd}.txt").write_bytes(buf)
                trace = parse(buf, cmd)
                print(
                    cmd,
                    stamp,
                    port,
                    hashlib.sha256(buf).hexdigest(),
                    sep=",",
                    file=log,
                    flush=True,
                )
                print(
                    cmd,
                    profiles[(ord(cmd) - 97) % 5],
                    len(trace),
                    "cycles, misses",
                    sum(r[-1] for r in trace),
                    flush=True,
                )


def report(dest, create=False):
    all_rows = []
    injections = []
    summary = []
    manifest = dest / "manifest.csv"
    if not manifest.exists():
        manifest = dest / "session.csv"
    with manifest.open() as f:
        stamps = list(csv.DictReader(f))
    if "".join(r["command"] for r in stamps) != commands:
        raise ValueError("Incomplete session")
    last = -1
    for rec in stamps:
        cmd = rec["command"]
        v, p = divmod(ord(cmd) - 97, 5)
        raw = (dest / f"{cmd}.txt").read_bytes()
        if hashlib.sha256(raw).hexdigest() != rec["sha256"]:
            raise ValueError("Raw bytes changed")
        trace = parse(raw, cmd)
        if trace[0][1] <= last:
            raise ValueError("Device clock reset or out-of-order trace")
        last = trace[-1][3]
        for row in trace:
            all_rows.append(("ESP32-S3", cmd, *row))
            if requested(cmd, row[0]):
                injections.append((cmd, row[0], requested(cmd, row[0])))
        summary.append(
            (
                cmd,
                profiles[p],
                v,
                median(r[6] for r in trace),
                max(r[5] for r in trace),
                min(r[4] for r in trace),
                sum(r[-1] for r in trace),
            )
        )
    for name, header, data in [
        (
            "timing",
            "source run_id cycle release_us start_us finish_us heap_bytes delay_us runtime_us missed",
            all_rows,
        ),
        ("schedule", "run_id cycle requested_wait_ms", injections),
        (
            "runs",
            "run_id profile variant median_runtime_us max_delay_us min_heap_bytes misses",
            summary,
        ),
    ]:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(header.split())
        w.writerows(data)
        path = dest / (name + ".csv")
        if create:
            with path.open("xb") as f:
                f.write(buf.getvalue().encode())
        if path.read_bytes() != buf.getvalue().encode():
            raise ValueError("Mismatch in " + name)
    for i, name in enumerate(profiles):
        count = sum(r[-1] for r in summary if r[1] == name)
        print(f"{name:14} {count:3}/300  " + ("#" * count))
    print("Verified 1,500 cycles against 15 raw serial traces.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--capture", action="store_true")
    cli.add_argument("--port")
    args = cli.parse_args()
    if args.capture:
        capture(args.folder, args.port)
    report(args.folder, args.capture)
