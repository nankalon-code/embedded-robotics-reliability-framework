"""Verify boot evidence and recompute all results directly from USB traces."""

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from statistics import median

from boot_v6 import COUNT
from compare_v6 import validate
from timeout_v6 import sweep


def report(folder):
    meta = json.loads((folder / "boots.json").read_text())
    records = meta["records"]
    if (
        len(records) != COUNT
        or len({meta["initial"], *(x["boot"] for x in records)}) != COUNT + 1
    ):
        raise ValueError("Expected five distinct restarts")
    lines = ["Boot   TTL lag   Stall lag    Held lag    TTL resume   Stall resume (us)"]
    lags = []
    gains = []
    resumes = []
    peaks = []
    for i, x in enumerate(records, 1):
        path = folder / f"boot-{i}"
        with redirect_stdout(io.StringIO()):
            info, rows = validate(path)
        if x["reset"] != 3 or x["boot"] != info["boot"]:
            raise ValueError("Boot metadata mismatch")
        a, b, c = [rows[j] for j in (5, 6, 8)]
        if (
            sum(r["stops"] for r in rows) != 3
            or not a["resume_us"]
            or not b["resume_us"]
            or c["resume_us"]
        ):
            raise ValueError("Invalid inhibit or restart count")
        delays = [r["lag_us"] for r in (a, b, c)]
        lags.extend(delays)
        resumes.append((a["resume_us"], b["resume_us"]))
        peaks.append(rows[0]["peak_us"])
        trace = (path / "06.raw").read_text().splitlines()
        idx = next(k for k, line in enumerate(trace) if line.startswith("STOP,"))
        last = int(trace[idx - 1].split(",")[-1])
        detected = int(trace[idx].split(",")[-1])
        gains.append(last + 250000 - detected)
        lines.append(
            f"{i:4} {delays[0]:9} {delays[1]:11} {delays[2]:11} {a['resume_us']:13} {b['resume_us']:14}"
        )
    lines += [
        "",
        "45 trials | 15 inhibits | 10 recoveries | 5 stayed blocked",
        f"Inhibit lag (us)   min {min(lags)}   median {median(lags)}   max {max(lags)}",
        f"Healthy peak response (us)   {max(peaks)}",
        f"Median recovery (ms)   heartbeat {median(a for a, b in resumes) / 1000:.3f}    stall {median(b for a, b in resumes) / 1000:.3f}",
        f"Stall vs ideal 250 ms timeout   {median(gains) / 1000:.3f} ms earlier (median)",
        sweep(folder),
        "Virtual output only | software restarts on one board",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    print(report(Path(sys.argv[1])))
