"""Live or recorded ESP32-S3 command receiver trials."""

import argparse
import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from monitor import choose

ROOT = Path(__file__).resolve().parent
NAMES = [
    "Healthy",
    "Duplicate",
    "Out of order",
    "Future timestamp",
    "Stale command",
    "Heartbeat loss",
    "Controller stall",
    "CPU contention",
]
RESULT = "ACCEPT DUPLICATE OLD FUTURE STALE PROBE MISSING REARM DENIED".split()
FIELDS = "boot profile cycle release issued received result armed moving good request last".split()
PLAN = [(i, False) for i in range(8)] + [(5, True)]


def verify(rows, alarm, hold):
    if len(rows) != 40:
        raise ValueError("Incomplete trial")
    p = rows[0]["profile"]
    if bool(alarm) != (p in (5, 6)):
        raise ValueError("Unexpected stop count")
    last = 0
    armed = 1
    moving = 0
    good = 0
    seen = 0
    trip = 0
    resume = 0
    for i, r in enumerate(rows):
        due, issued, now = r["release"], r["issued"], r["received"]
        if (
            (r["boot"], r["profile"], r["cycle"]) != (rows[0]["boot"], p, i)
            or due != rows[0]["release"] + i * 100000
            or now < due
            or (i and now < rows[i - 1]["received"])
        ):
            raise ValueError("Sequence or clock mismatch")
        expected = due
        if i == 12:
            expected = {
                1: due - 100000,
                2: due - 200000,
                3: now + 50000,
                4: due - 300000,
            }.get(p, due)
        if p == 5 and 12 <= i <= 17:
            expected = 0
        if expected != issued:
            raise ValueError("Injection mismatch")
        if p == 6 and i == 12 and now - due < 310000:
            raise ValueError("Stall missing")
        if p == 7 and 10 <= i < 16 and now - due < 35000:
            raise ValueError("CPU load missing")
        if alarm and i == alarm[2]:
            b, profile, seq, cause, limit, trip = alarm
            if (
                (b, profile, seq, cause, limit)
                != (
                    r["boot"],
                    p,
                    14 if p == 5 else 12,
                    2 if p == 5 else 1,
                    last + 250000 if p == 5 else due + 100000,
                )
                or not limit <= trip < now
                or trip <= rows[i - 1]["received"]
            ):
                raise ValueError("Invalid cutoff")
            armed = moving = 0
        if armed and (now > due + 100000 or (moving and now - last >= 250000)):
            raise ValueError("Missing interlock")
        code = 0
        if not issued:
            code = 6
        elif issued > now:
            code = 3
        elif now - issued >= 250000:
            code = 4
        elif issued == seen:
            code = 1
        elif issued < seen:
            code = 2
        elif now > due + 100000 or issued <= trip:
            code = 8
        if r["request"] not in (0, 1) or (
            r["request"] and (hold or good != 3 or armed)
        ):
            raise ValueError("Unexpected re-arm")
        if code:
            good = 0
        else:
            seen = issued
            if armed:
                moving = 1
                last = issued
                if trip and not resume:
                    resume = now - trip
            elif r["request"]:
                code = 7
                armed = 1
                good = 0
            else:
                code = 5
                good = min(3, good + 1)
        if [r[k] for k in ("result", "armed", "moving", "good", "last")] != [
            code,
            armed,
            moving,
            good,
            last,
        ]:
            raise ValueError(f"Receiver mismatch at {p}/{i}")
    if alarm and bool(resume) == hold:
        raise ValueError("Restart policy failed")
    return dict(
        profile=NAMES[p],
        hold=int(hold),
        stops=int(bool(alarm)),
        lag_us=trip - alarm[4] if alarm else "",
        resume_us=resume or "",
        peak_us=max(r["received"] - r["release"] for r in rows),
    )


def draw(mode, n, p, hold, rows, alarm, history):
    r = rows[-1] if rows else None
    pending = alarm and alarm[2] == len(rows)
    state = (
        "BLOCKED"
        if pending or not r["armed"]
        else "WAIT FOR FRESH COMMAND"
        if not r["moving"]
        else "ACTIVE"
    )
    code = 91 if state == "BLOCKED" else 92
    event = "Awaiting event"
    if alarm:
        event = f"{'TTL expired' if alarm[3] == 2 else 'Deadline crossed'}   detection lag {alarm[5] - alarm[4]} us"
    elif any(x["result"] for x in rows):
        event = "Rejected " + next(RESULT[x["result"]] for x in rows if x["result"])
    if hold:
        event += "   RE-ARM WITHHELD"
    msg = (
        "STOP signal received"
        if pending
        else f"{RESULT[r['result']]}   Healthy probes {r['good']}/3   Response {(r['received'] - r['release']) / 1000:.1f} ms"
    )
    lines = [
        f"ESP32-S3 | V5 {mode} | Trial {n + 1} | {NAMES[p]} | {len(rows)}/40",
        f"\033[{code}mVirtual output   {state}\033[0m",
        msg,
        event,
        "",
        "Response time (ms)     X = over deadline     # = active output",
    ]
    for level in [200, 150, 100, 50, 0]:
        lines.append(
            f"{level:3} |"
            + "".join(
                ("X" if x["received"] - x["release"] > 100000 else "*")
                if min(4, (x["received"] - x["release"] + 25000) // 50000)
                == level // 50
                else "-"
                if level == 100
                else " "
                for x in rows
            )
        )
    lines += [
        "OUT |" + "".join("#" if x["moving"] else "." for x in rows),
        "CMD |" + "".join(".DOFS?MRA"[x["result"]] for x in rows),
        "",
        "Recent checks",
    ] + history[-5:]
    print("\033[H" + "\033[K\n".join(lines) + "\033[J", end="", flush=True)


def run(port, folder, boot, plan, quiet, label=""):
    history = []
    results = []
    hashes = {}
    mode = ("LIVE USB " + label).strip() if port else "REPLAY"
    if not quiet:
        print("\033[2J", end="")
    for n, (p, hold) in enumerate(plan):
        path = folder / f"{n:02d}.raw"
        rows = []
        alarm = None
        sent = False
        prev = None
        with path.open("xb" if port else "rb") as f:
            if port:
                port.write(str(p).encode())
            while len(rows) < 40:
                line = port.readline() if port else f.readline()
                if not line:
                    raise ValueError("Incomplete trial")
                if port:
                    f.write(line)
                    f.flush()
                tag, *parts = line.strip().split(b",")
                values = list(map(int, parts))
                if values[:3] != [boot, p, len(rows)]:
                    raise ValueError("Board changed or sample missing")
                if tag == b"STOP" and not alarm and len(values) == 6:
                    alarm = values
                    now = values[-1]
                elif tag == b"V5":
                    r = dict(zip(FIELDS, values, strict=True))
                    rows.append(r)
                    now = r["received"]
                    if (
                        port
                        and not hold
                        and not sent
                        and not r["armed"]
                        and r["good"] == 3
                    ):
                        port.write(b"A")
                        sent = True
                else:
                    raise ValueError(f"Unexpected frame {line!r}")
                if not quiet:
                    if not port and prev:
                        time.sleep(min(0.5, max(0, (now - prev) / 1e6)))
                    draw(mode, n, p, hold, rows, alarm, history)
                prev = now
            if not port and f.read():
                raise ValueError("Extra frame")
        report = verify(rows, alarm, hold)
        results.append(report)
        history.append(
            "PASS  "
            + NAMES[p]
            + ("   stayed blocked" if hold else "   recovered" if alarm else "")
        )
        if not quiet:
            draw(mode, n, p, hold, rows, alarm, history)
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if port:
        with (folder / "results.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0]))
            writer.writeheader()
            writer.writerows(results)
        (folder / "manifest.json").write_text(
            json.dumps(dict(boot=boot, plan=plan, hashes=hashes), indent=2)
        )
    print(
        f"\n{mode} PASS | {len(plan) * 40} cycles | {sum(x['stops'] for x in results)} stops | {sum(bool(x['resume_us']) for x in results)} restarts"
    )
    print(folder)
    return results


def main():
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--live", action="store_true")
    g.add_argument("--replay", type=Path)
    parser.add_argument("--port", help="Selected V5 serial port for live mode")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--profile", type=int, choices=range(8))
    parser.add_argument("--hold", action="store_true")
    a = parser.parse_args()
    if a.live:
        import serial
        from serial.tools.list_ports import comports

        with serial.Serial(a.port or choose(comports()), 115200, timeout=3) as s:
            time.sleep(0.7)
            s.reset_input_buffer()
            s.write(b"Q")
            tag, boot, ready, count = s.readline().strip().split(b",")
            if (tag, ready, count) != (b"ERRF5", b"1", b"8"):
                raise ValueError("V5 not ready")
            folder = (
                ROOT
                / "live-v5-runs"
                / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            )
            folder.mkdir(parents=True)
            plan = PLAN if a.profile is None else [(a.profile, a.hold)]
            if a.hold:
                plan = [(p, True) for p, _ in plan]
            run(s, folder, int(boot), plan, a.quiet)
    else:
        info = json.loads((a.replay / "manifest.json").read_text())
        for name, digest in info["hashes"].items():
            if hashlib.sha256((a.replay / name).read_bytes()).hexdigest() != digest:
                raise ValueError("Changed trace")
        run(None, a.replay, info["boot"], info["plan"], a.quiet)


if __name__ == "__main__":
    main()
