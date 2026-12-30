"""Summarize measured firmware V2 traces by profile and boot."""

import csv
from collections import defaultdict
from itertools import groupby
from pathlib import Path
from statistics import median

from collect_v2 import TRIALS, verify


def runs(folder):
    rows = verify(folder)
    for index, raw in groupby(rows, key=lambda r: r[5]):
        data = list(raw)
        boot, split, run, profile, cycles, onset, length, wait, cpu, kib = TRIALS[index]
        ticks, idle, worker = [data[-1][c] - data[0][c] for c in (16, 17, 18)]
        if not 0 < ticks or not 0 <= idle <= ticks or not 0 <= worker <= ticks:
            raise ValueError("Invalid sampled task counters")
        response = [r[9] - r[7] for r in data]
        events = sum(
            bool(r[-1]) and (i == 0 or not data[i - 1][-1]) for i, r in enumerate(data)
        )
        busy = [r[15] for r in data if r[15]]
        if cpu and (len(busy) != length or worker == 0):
            raise ValueError("Workload absent")
        yield dict(
            boot=boot,
            split=split,
            trial=index,
            profile=profile,
            cycles=cycles,
            late=sum(r[-1] for r in data),
            episodes=events,
            median_response_us=median(response),
            max_response_us=max(response),
            idle_sample_pct=round(100 * idle / ticks, 3),
            competitor_sample_pct=round(100 * worker / ticks, 3),
            competitor_target_ms=cpu,
            competitor_median_us=median(busy) if busy else "",
            heap_start=data[0][10],
            heap_min=min(r[10] for r in data),
            heap_end=data[-1][10],
            boot_heap_low_water=data[-1][11],
            min_largest_block=min(r[12] for r in data),
            held_peak=max(r[13] for r in data),
        )


def summarize(folder):
    trials = list(runs(folder))
    with (folder / "runs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(trials[0]))
        writer.writeheader()
        writer.writerows(trials)
    profiles = defaultdict(list)
    for r in trials:
        profiles[r["profile"]].append(r)
    print("ESP32-S3  |  measured V2  |  late cycles, all boots")
    print(
        "Profile          Cycles   Late  Episodes    Late cycles (scaled to peak count)"
    )
    peak = max(1, max(sum(r["late"] for r in p) for p in profiles.values()))
    for name, group in profiles.items():
        late = sum(r["late"] for r in group)
        events = sum(r["episodes"] for r in group)
        n = sum(r["cycles"] for r in group)
        bar = "#" * round(30 * late / peak)
        print(f"{name:16} {n:6} {late:6} {events:8}    {bar}".rstrip())
    mem = profiles["memory"]
    print(
        "Memory trials ending with initial free heap:",
        sum(r["heap_start"] == r["heap_end"] for r in mem),
        "/",
        len(mem),
    )
    print("Peak temporary reservation:", max(r["held_peak"] for r in mem), "bytes")
    print(
        "Minimum largest free block:",
        min(r["min_largest_block"] for r in trials),
        "bytes",
    )


if __name__ == "__main__":
    import sys

    summarize(Path(sys.argv[1]))
