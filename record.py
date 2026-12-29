"""Record a buffered ERRF baseline or exercise the terminal with simulated data."""

import argparse
import csv
import time
from pathlib import Path

from workloads import SCENARIOS, simulate


def capture(port):
    import serial

    with serial.Serial(port, 115200, timeout=1) as device:
        time.sleep(2)
        device.reset_input_buffer()
        device.write(b"B")
        end = time.monotonic() + 20
        while time.monotonic() < end:
            line = device.readline()
            if line.startswith(b"ERRF,"):
                yield tuple(map(int, line.strip().split(b",")[1:]))
        raise TimeoutError("Incomplete capture. Check firmware and port.")


def demo():
    for i in range(100):
        due = (i + 1) * 100000
        start = due + (1200 if i == 55 else i * 57 % 1000)
        yield i, due, start, start + (101000 if i == 54 else 150), 240000


def read_trace(source):
    rows = []
    for seq, due, start, finish, heap in source:
        if (
            seq != len(rows)
            or not 0 <= due <= start <= finish
            or heap < 0
            or (rows and (due - rows[-1][1] != 100000 or start < rows[-1][3]))
        ):
            raise ValueError("Invalid timing or missing sequence number")
        rows.append(
            (
                seq,
                due,
                start,
                finish,
                heap,
                start - due,
                finish - start,
                int(finish > due + 100000),
            )
        )
        if len(rows) == 100:
            return rows
    raise ValueError("Incomplete trace")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--demo", action="store_true")
    g.add_argument("--scenario", choices=SCENARIOS)
    p.add_argument("--seed", type=int, default=1)
    g.add_argument("--port", help="Only use with ERRF firmware installed")
    p.add_argument("--csv", type=Path)
    args = p.parse_args()
    kind = "ESP32-S3" if args.port else "SIMULATED"
    if args.scenario:
        print("Scenario", args.scenario, "| seed", args.seed)
    print(kind, "| 100 cycles | 100 ms period")
    source = (
        simulate(args.scenario, args.seed)
        if args.scenario
        else (demo() if args.demo else capture(args.port))
    )
    rows = read_trace(source)
    if args.csv:
        with args.csv.open("x", newline="") as file:
            out = csv.writer(file)
            out.writerow(
                "source scenario seed seq due_us start_us finish_us heap_bytes delay_us runtime_us missed".split()
            )
            out.writerows(
                (
                    kind,
                    args.scenario or ("demo" if args.demo else "device"),
                    args.seed if args.scenario else "",
                    *row,
                )
                for row in rows
            )
    peak = max(r[5] for r in rows)
    print("Peak start delay per 10 cycles (us)")
    for i in range(0, 100, 10):
        delay = max(r[5] for r in rows[i : i + 10])
        print(f"{i:02}-{i + 9:02} | {'#' * (30 * delay // max(1, peak)):<30} {delay}")
    print("Minimum free heap (bytes)", min(r[4] for r in rows))
    print("Deadline misses", sum(r[-1] for r in rows), "/ 100")

    print("Peak runtime per 10 cycles (each # represents up to 5 ms)")
    for i in range(0, 100, 10):
        block = rows[i : i + 10]
        peak_us = max(r[6] for r in block)
        bar = "#" * min(40, (peak_us + 4999) // 5000)
        print(
            f"{i:02}-{i + 9:02} | {bar:<40} {peak_us / 1000:7.3f} ms  misses {sum(r[7] for r in block)}"
        )
    print("A miss means completion after the 100 ms deadline, including start delay.")
