"""Capture bounded V2 experiments. Run without --capture for offline verification."""

import argparse
import csv
import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path

from campaign import plan
from monitor import choose

TRIALS = list(plan())
SMOKE = (0, "smoke", 0, "smoke", 20, 3, 4, 10, 5, 4)
FIELDS = (
    "boot_id trial cycle release_us start_us finish_us heap_bytes min_heap_bytes "
    "largest_bytes held_bytes wait_ms competitor_elapsed_us ticks idle_ticks competitor_ticks"
).split()


def decode(line, boot, index, cycle, previous):
    trial = TRIALS[index] if index >= 0 else SMOKE
    _, _, _, profile, _, start, length, wait, cpu, kib = trial
    tag, *fields = line.decode("ascii").strip().split(",")
    values = tuple(map(int, fields))
    if tag != "V2" or values[:3] != (boot, index, cycle) or len(values) != len(FIELDS):
        raise ValueError(f"Unexpected packet at trial {index}, cycle {cycle}: {line!r}")
    (
        due,
        actual,
        finish,
        free,
        low,
        largest,
        held,
        requested,
        elapsed,
        ticks,
        idle,
        worker,
    ) = values[3:]
    if not (0 < due <= actual < finish and 0 < low <= free and 0 < largest <= free):
        raise ValueError(f"Invalid measured times or memory: {values}")
    if previous and (
        due != previous[3] + 100000
        or actual < previous[5]
        or any(a < b for a, b in zip(values[-3:], previous[-3:]))
    ):
        raise ValueError("Clock, counters or release period changed")
    active = start <= cycle < start + length
    if not active:
        wait = cpu = kib = 0
    elif profile == "ramp":
        wait = wait * (cycle - start) // (length - 1)
    if (held, requested) != (kib * 1024, wait) or (
        elapsed < cpu * 1000 if cpu else elapsed != 0
    ):
        raise ValueError(f"Workload mismatch: {values}")
    return values


def connect(old=None):
    import serial
    from serial.tools.list_ports import comports

    for _ in range(30):
        try:
            port = choose(comports())
        except SystemExit:
            time.sleep(1)
            continue
        try:
            dev = serial.Serial(port, 115200, timeout=2, write_timeout=2)
            time.sleep(0.6)
            dev.reset_input_buffer()
            dev.write(b"?")
            reply = dev.readline().strip().split(b",")
            if len(reply) == 5 and reply[0] == b"READY":
                boot, reset, ready, count = map(int, reply[1:])
                if ready == 1 and count == len(TRIALS) and old != boot:
                    return dev, boot, reset
            dev.close()
        except serial.SerialException:
            time.sleep(1)
    raise RuntimeError("No ready V2 board after reconnect")


def record(dev, boot, index, path):
    n = (TRIALS[index] if index >= 0 else SMOKE)[4]
    previous = None
    with path.open("xb") as out:
        dev.write(f"!{index}\n".encode() if index >= 0 else b"!SMOKE\n")
        for i in range(n):
            line = dev.readline()
            out.write(line)
            previous = decode(line, boot, index, i, previous)
            if (i + 1) % 100 == 0:
                out.flush()
                if (i + 1) % 600 == 0:
                    print(f"  {i + 1}/{n}", flush=True)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checkpoint(source):
    """Retain only complete boots for analysis. Never modify the original session."""
    with (source / "manifest.csv").open() as f:
        rows = list(csv.DictReader(f))
    if not 0 < len(rows) < len(TRIALS):
        raise ValueError("Expected a partial campaign")
    stop = max(i for i, r in enumerate(TRIALS) if r[2] == 0 and i <= len(rows))
    boots = {}
    for idx, r in enumerate(rows):
        trial = TRIALS[idx]
        boot = int(r["boot_id"])
        if (
            int(r["trial"]) != idx
            or int(r["reset_reason"]) != 3
            or boots.setdefault(trial[0], boot) != boot
        ):
            raise ValueError("Invalid checkpoint metadata")
        data = (source / f"{idx:03}.txt").read_bytes()
        if (
            len(data.splitlines()) != trial[4]
            or hashlib.sha256(data).hexdigest() != r["sha256"]
        ):
            raise ValueError("Incomplete or modified trial")
        prev = None
        for seq, line in enumerate(data.splitlines()):
            prev = decode(line, boot, idx, seq, prev)
    if len(set(boots.values())) != len(boots):
        raise ValueError("Duplicate boot")
    return rows[:stop]


def capture(folder, smoke=False, resume=None):
    prior = checkpoint(resume) if resume else []

    folder.mkdir(exist_ok=False, parents=True)
    for idx in range(len(prior)):
        name = f"{idx:03}.txt"
        (folder / name).write_bytes((resume / name).read_bytes())
    dev, boot, reset = connect()
    try:
        if smoke:
            record(dev, boot, -1, folder / "smoke.txt")
            print("Smoke verified", boot, reset)
            return
        with (folder / "manifest.csv").open("x", newline="") as f:
            log = csv.writer(f)
            log.writerow("trial boot_id reset_reason utc_request sha256".split())
            for row in prior:
                log.writerow(
                    [
                        row[k]
                        for k in "trial boot_id reset_reason utc_request sha256".split()
                    ]
                )
            f.flush()
            for index in range(len(prior), len(TRIALS)):
                trial = TRIALS[index]
                if trial[2] == 0:
                    dev.write(b"!REBOOT\n")
                    time.sleep(0.6)
                    dev.close()
                    time.sleep(2)
                    dev, boot, reset = connect(boot)
                    if reset != 3:
                        raise RuntimeError(f"Unexpected restart reason {reset}")
                    print(f"Boot {trial[0]} ID {boot}", flush=True)
                stamp = datetime.now(timezone.utc).isoformat()
                digest = record(dev, boot, index, folder / f"{index:03}.txt")
                log.writerow((index, boot, reset, stamp, digest))
                f.flush()
                print(f"{index + 1}/{len(TRIALS)} {trial[3]} recorded", flush=True)
    finally:
        dev.close()


def check_boundary(run, cycle, release, last_finish):
    # Within a run, a release can precede the previous finish. decode() checks
    # actual execution order. Separate trials start after the last job finished.
    if run and cycle == 0 and release <= last_finish:
        raise ValueError("Time reversed across trials")


def verify(folder):
    with (folder / "manifest.csv").open() as f:
        manifest = list(csv.DictReader(f))
    if len(manifest) != len(TRIALS):
        raise ValueError("Missing runs")
    boots = {}
    result = []
    last = 0
    for idx, (trial, meta) in enumerate(zip(TRIALS, manifest)):
        group, split, run, profile, n = trial[:5]
        boot = int(meta["boot_id"])
        if (
            int(meta["trial"]) != idx
            or boots.setdefault(group, boot) != boot
            or int(meta["reset_reason"]) != 3
        ):
            raise ValueError("Invalid session metadata")
        raw = (folder / f"{idx:03}.txt").read_bytes()
        lines = raw.splitlines()
        if hashlib.sha256(raw).hexdigest() != meta["sha256"] or len(lines) != n:
            raise ValueError(f"Invalid raw file {idx}")
        prev = None
        for i, line in enumerate(lines):
            prev = decode(line, boot, idx, i, prev)
            due, start, end = prev[3:6]
            check_boundary(run, i, due, last)
            last = end
            result.append(
                (
                    group,
                    split,
                    run,
                    profile,
                    *prev,
                    start - due,
                    end - start,
                    int(end - due > 100000),
                )
            )
    if len(set(boots.values())) != 6:
        raise ValueError("Repeated boot ID")
    return result


def save(folder):
    data = verify(folder)
    with (folder / "timing.csv").open("x", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "boot",
                "split",
                "run",
                "profile",
                *FIELDS,
                "delay_us",
                "runtime_us",
                "missed",
            ]
        )
        w.writerows(data)
    print(len(data), "cycles verified;", sum(r[-1] for r in data), "misses")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--capture", action="store_true")
    g.add_argument("--smoke", action="store_true")
    g.add_argument(
        "--resume", type=Path, help="Source folder. Destination must be new."
    )
    args = p.parse_args()
    if args.capture or args.smoke or args.resume:
        capture(args.folder, args.smoke, args.resume)
        if args.capture or args.resume:
            save(args.folder)
    else:
        print(len(verify(args.folder)), "raw samples verified")
