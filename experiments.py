"""Day 2 synthetic single-worker benchmark. All times in microseconds."""

import csv
from itertools import groupby
from pathlib import Path
from random import Random

from workloads import SCENARIOS, simulate

ROOT = Path(__file__).parent
PERIOD = 100000
KINDS = ("normal", "busy", "ramp", "stall", "burst_pair")


def audit_samples():
    for kind in SCENARIOS:
        with (ROOT / "samples" / f"{kind}.csv").open() as f:
            rows = list(csv.reader(f))[1:]
        assert len(rows) == 100
        last = misses = 0
        for i, row in enumerate(rows):
            assert row[:3] == ["SIMULATED", kind, "1"]
            seq, due, start, end, heap, delay, runtime, missed = map(int, row[3:])
            assert seq == i and due == PERIOD * (i + 1)
            assert start >= max(last, due) and end > start
            assert (delay, runtime, missed) == (
                start - due,
                end - start,
                int(end > due + PERIOD),
            )
            assert heap == 240000
            last = end
            misses += missed
        assert [tuple(map(int, r[3:8])) for r in rows] == list(simulate(kind))
        print(f"{kind:10} 100 verified rows, {misses:2} missed deadlines")


def episodes(flags):
    pos = 0
    for flag, group in groupby(flags):
        stop = pos + len(list(group))
        if flag:
            yield pos, stop
        pos = stop


def trial(seed, kind):
    rng = Random(seed)
    start = rng.randint(25, 75)
    length = rng.randint(14, 34)
    base = rng.randint(22000, 46000)
    windows = []
    if kind in ("busy", "ramp"):
        peak = (
            rng.randint(78000, 98000) if kind == "busy" else rng.randint(96000, 135000)
        )
        windows.append((start, start + length, peak))
    elif kind == "stall":
        windows.append((start, start + 1, rng.randint(140000, 440000)))
    elif kind == "burst_pair":
        for offset in (0, 55):
            a = start + offset
            windows.append((a, a + rng.randint(2, 6), rng.randint(105000, 170000)))
    # Same background across all five variants in a group.
    noise = Random(seed + 100000)
    end = 0
    samples = []
    for i in range(160):
        release = i * PERIOD
        actual = max(end, release + noise.randint(0, 1800))
        runtime = base + noise.randint(-5000, 5000)
        for a, b, peak in windows:
            if a <= i < b:
                if kind in ("busy", "ramp"):
                    runtime += (peak - base) * (i - a + 1) // (b - a)
                    if kind == "busy":
                        runtime = min(runtime, 97500)
                else:
                    runtime = peak
        end = actual + runtime
        samples.append((i, release, actual, end, actual - release, runtime))
    return windows, samples


def write(folder, name, header, rows):
    with (folder / name).open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header.split())
        writer.writerows(rows)


def generate(folder):
    folder.mkdir(exist_ok=True, parents=True)
    runs, times, events, late, labels = [], [], [], [], []
    summary = [
        "SIMULATED | 100 ms period | 160 cycles/run",
        "Workload     Runs   Windows   Late runs   Episodes   Misses",
    ]
    rng = Random(2026)
    ids = rng.sample(range(10000, 99999), 300)
    for kind in KINDS:
        ne = nr = nl = nm = 0
        for group in range(60):
            split = "train" if group < 36 else "validation" if group < 48 else "test"
            seed = 7000 + group
            rid = ids.pop()
            windows, rows = trial(seed, kind)
            runs.append((rid, split, seed, kind, "SIMULATED"))
            events.extend(
                (rid, "control" if kind == "busy" else "injection", *w) for w in windows
            )
            flags = []
            for row in rows:
                i, release, actual, end, delay, runtime = row
                times.append((rid, *row))
                flag = int(end - release > PERIOD)
                flags.append(flag)
                labels.append((rid, i, flag))
            spans = list(episodes(flags))
            late.extend((rid, *span) for span in spans)
            ne += len(windows)
            nr += any(flags)
            nl += len(spans)
            nm += sum(flags)
        summary.append(f"{kind:12}   60 {ne:9} {nr:11} {nl:10} {nm:8}")
    write(folder, "runs.csv", "run_id split group_seed workload source", sorted(runs))
    write(
        folder,
        "timing.csv",
        "run_id cycle release_us start_us finish_us delay_us runtime_us",
        sorted(times),
    )
    write(
        folder,
        "windows.csv",
        "run_id role first_cycle stop_exclusive target_us",
        sorted(events),
    )
    write(folder, "outcomes.csv", "run_id cycle missed", sorted(labels))
    write(folder, "episodes.csv", "run_id first_cycle stop_exclusive", sorted(late))
    report = "\n".join(summary) + "\n"
    (folder / "summary.txt").write_text(report)
    print(report)


if __name__ == "__main__":
    audit_samples()
    generate(ROOT / "day2")
