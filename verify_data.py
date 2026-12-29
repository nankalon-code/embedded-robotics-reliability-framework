"""Offline verification. Originals remain untouched. Use python3 -B verify_data.py."""

import collections
import csv
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments import ROOT, audit_samples, generate
from record import read_trace


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def verify_device(path):
    data = rows(path)
    check(
        len(data) == 100 and all(r["source"] == "ESP32-S3" for r in data),
        "source or count",
    )
    keys = "seq due_us start_us finish_us heap_bytes delay_us runtime_us missed".split()
    values = [tuple(int(r[k]) for k in keys) for r in data]
    check(values == read_trace(v[:5] for v in values), "measurements disagree")
    print(
        path.name,
        "100 device rows verified. SHA256",
        hashlib.sha256(path.read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so assertions are enabled.")
    audit_samples()
    with TemporaryDirectory() as tmp:
        generate(Path(tmp))
        for p in sorted(Path(tmp).iterdir()):
            original = (ROOT / "day2" / p.name).read_bytes()
            check(original == p.read_bytes(), f"Regeneration mismatch in {p.name}")
            print(hashlib.sha256(original).hexdigest(), p.name)
    counts = collections.Counter()
    run_map = {r["run_id"]: r for r in rows(ROOT / "day2/runs.csv")}
    for t in rows(ROOT / "day2/timing.csv"):
        counts[run_map[t["run_id"]]["split"]] += 1
        check(int(t["runtime_us"]) > 0 and int(t["delay_us"]) >= 0, "negative timing")
    check(counts == {"train": 28800, "validation": 9600, "test": 9600}, "split counts")
    print(counts)
    for path in sorted((ROOT / "captures").glob("trace-*.csv")):
        verify_device(path)
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)
