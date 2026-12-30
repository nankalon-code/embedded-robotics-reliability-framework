"""Capture or replay the V4 virtual command gate experiment."""

import argparse
import csv
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from fresh_plan import BASE, CYCLES, PLAN
from live_v3 import check_predictions, choose, color, graph, parse

ROOT = Path(__file__).resolve().parent


def validate(line, boot, t, rows, trip):
    p = line.strip().split(b",")
    if len(p) != 14 or p[0] != b"V4":
        raise ValueError(f"Unexpected frame {line!r}")
    r = parse(b",".join([b"V3", *p[1:10]]), boot, t, rows)
    d, m, c, h = map(int, p[10:])
    prev = rows[-1] if rows else {}
    due = r["release_us"] + 100000
    late = r["late"]
    good = prev.get("healthy", 0) + 1 if prev.get("closed") and not late else 0
    if (h, c) != (good, int(bool(late or 0 < good < 3))):
        raise ValueError("Gate mismatch")
    if late:
        if (
            not due < d <= r["finish_us"]
            or m not in (0, 1)
            or (not m and d != r["finish_us"])
        ):
            raise ValueError("Bad detection timing")
    elif d or m:
        raise ValueError("Unexpected detection")
    expected = [boot, t, len(rows), due, d] if m and not prev.get("late") else None
    if trip != expected:
        raise ValueError("Incorrect or missing trip")
    r.update(detected_us=d, monitor=m, closed=c, healthy=h)
    return r


def save(path, rows):
    with path.open("w", newline="") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def run(port, folder, ids, boot, quiet):
    model = json.loads((ROOT / "v3/tree.json").read_text())
    allrows = []
    events = []
    hashes = {}
    mode = "LIVE USB" if port else "REPLAY"
    if not quiet:
        print("\033[2J", end="")
    for n, t in enumerate(ids, 1):
        rows = []
        trip = None
        last = "Waiting for first deadline miss"

        def draw(state, code):
            if quiet:
                return
            width = max(10, min(80, shutil.get_terminal_size().columns - 7))
            lines = [
                f"ERRF V4   {mode}   ESP32-S3   {n}/{len(ids)}   {t} {PLAN[t - BASE][0]}   {len(rows)}/80",
                color(state, code),
                last,
                "Response (ms)   W = ML warning   X = missed deadline   ▲ > 150 ms",
                *graph(rows, width),
                f"Virtual gate closures {len(events)}    Recoveries {sum(bool(e['recovery_us']) for e in events)}",
            ]
            print("\033[H" + "\033[K\n".join(lines) + "\033[J", end="", flush=True)

        path = folder / f"{t}.raw"
        with path.open("xb" if port else "rb") as f:
            if port:
                port.write(f"~{t}\n".encode())
            stamp = None
            while len(rows) < CYCLES:
                line = port.readline() if port else f.readline()
                if not line:
                    raise ValueError("Incomplete recording or USB timeout")
                if port:
                    f.write(line)
                    f.flush()
                if line.startswith(b"TRIP,"):
                    if trip is not None:
                        raise ValueError("Repeated trip")
                    trip = list(map(int, line.strip().split(b",")[1:]))
                    if (
                        len(trip) != 5
                        or trip[:3] != [boot, t, len(rows)]
                        or trip[4] <= trip[3]
                    ):
                        raise ValueError("Invalid trip")
                    now = trip[-1]
                    state = (
                        "FAULT DETECTED    Virtual gate BLOCKED    Job still pending"
                    )
                    code = 91
                else:
                    r = validate(line, boot, t, rows, trip)
                    now = r["finish_us"]
                    if r["late"]:
                        if not rows or not rows[-1]["closed"]:
                            events.append(
                                dict(
                                    trial=t,
                                    cycle=len(rows),
                                    source="monitor" if r["monitor"] else "completion",
                                    lag_us=r["detected_us"] - r["release_us"] - 100000,
                                    before_finish_us=now - r["detected_us"],
                                    trip_received=int(bool(trip)),
                                    recovery_us=0,
                                    reopened_cycle=-1,
                                )
                            )
                            last = f"Fault at cycle {len(rows)}   Detected {events[-1]['lag_us']} us after deadline"
                        state = "MISSED DEADLINE    Virtual gate BLOCKED"
                        code = 91
                    elif r["closed"]:
                        state = f"RECOVERY {r['healthy']}/3    Virtual gate BLOCKED"
                        code = 93
                    else:
                        if r["healthy"] == 3:
                            e = events[-1]
                            e["recovery_us"] = now - rows[e["cycle"]]["detected_us"]
                            e["reopened_cycle"] = len(rows)
                            last += f"   Recovered in {e['recovery_us'] / 1000:.0f} ms"
                        state = "RECOVERED 3/3" if r["healthy"] else "ON TIME"
                        state += "    Virtual gate OPEN"
                        code = 92
                    state += f"    {r['response_us'] / 1000:.2f} ms"
                    rows.append(r)
                    trip = None
                if not port and not quiet and stamp is not None:
                    time.sleep(max(0, min(1, (now - stamp) / 1e6)))
                stamp = now
                draw(state, code)
            if not port and f.read():
                raise ValueError("Extra frames")
        check_predictions(rows, model)
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        allrows.extend(rows)
    summary = f"{len(allrows)} cycles | {sum(r['late'] for r in allrows)} late | {len(events)} closures | {sum(bool(e['recovery_us']) for e in events)} recoveries"
    if port:
        save(folder / "cycles.csv", allrows)
        save(folder / "events.csv", events)
        (folder / "manifest.json").write_text(
            json.dumps(dict(boot=boot, trials=ids, sha256=hashes), indent=2)
        )
        (folder / "summary.txt").write_text(summary + "\n")
    print("\n" + mode + "   " + summary + "\n" + str(folder))


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--live", action="store_true")
    g.add_argument("--replay", type=Path)
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--demo", action="store_true")
    a = p.parse_args()
    ids = list(range(BASE, BASE + (3 if a.demo else len(PLAN))))
    if a.live:
        import serial
        from serial.tools.list_ports import comports

        with serial.Serial(choose(comports()), 115200, timeout=3) as s:
            time.sleep(0.7)
            s.reset_input_buffer()
            s.write(b"R")
            tag, boot, ready, count = s.readline().strip().split(b",")
            if tag != b"ERRF4R" or ready != b"1" or int(count) != len(PLAN):
                raise ValueError("V4 not ready")
            folder = (
                ROOT
                / "live-v4-runs"
                / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            )
            folder.mkdir(parents=True)
            run(s, folder, ids, int(boot), a.quiet)
    else:
        info = json.loads((a.replay / "manifest.json").read_text())
        if not a.demo:
            ids = info["trials"]
        for t in ids:
            name = f"{t}.raw"
            if (
                hashlib.sha256((a.replay / name).read_bytes()).hexdigest()
                != info["sha256"][name]
            ):
                raise ValueError("Recording changed")
        run(None, a.replay, ids, info["boot"], a.quiet)


if __name__ == "__main__":
    main()
