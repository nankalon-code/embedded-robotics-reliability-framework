"""Read, check and plot advisory predictions from ERRF V3, or replay raw traces."""

import argparse
import csv
import hashlib
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from fresh_plan import BASE, CYCLES, PLAN
from monitor import choose

ROOT = Path(__file__).resolve().parent
DEMO = [0, 1, 2]
FIELDS = (
    "boot trial cycle release_us start_us finish_us warning late inference_us".split()
)
RESET = "\033[0m"


def color(text, code):
    return f"\033[{code}m{text}{RESET}"


def parse(line, boot, trial, history):
    packet = line.decode("ascii").strip().split(",")
    if packet[0] != "V3" or len(packet) != 10:
        raise ValueError(f"Expected a V3 packet, got {line!r}")
    row = dict(zip(FIELDS, map(int, packet[1:]), strict=True))
    i = len(history)
    if (row["boot"], row["trial"], row["cycle"]) != (boot, trial, i):
        raise ValueError("Device restart, wrong trial or missing cycle")
    due, start, end = row["release_us"], row["start_us"], row["finish_us"]
    if not 0 < due <= start < end or row["inference_us"] < 0:
        raise ValueError("Invalid timer reading")
    if i and (
        due - history[-1]["release_us"] != 100000 or start < history[-1]["finish_us"]
    ):
        raise ValueError("Unexpected timing or overlap")
    row["response_us"] = end - due
    if row["late"] != int(end - due > 100000) or row["warning"] not in (0, 1):
        raise ValueError("Invalid device flags")
    return row


def check_predictions(rows, model):
    if len(rows) != CYCLES:
        raise ValueError("Incomplete trace")
    next_allowed = 0
    for i, r in enumerate(rows):
        warn = False
        if i >= max(2, next_allowed) and not r["late"] and i + 3 < len(rows):
            a, b, c = [v["response_us"] for v in rows[i - 2 : i + 1]]
            slope = max(0, min(b - a, c - b))
            features = [c, slope, c + 3 * slope]
            node = model["nodes"][0]
            while node["left"] >= 0:
                node = model["nodes"][
                    node["left"]
                    if features[node["feature"]] <= node["cutoff"]
                    else node["right"]
                ]
            warn = node["warn"]
            if warn:
                next_allowed = i + 3
        if warn != r["warning"]:
            raise ValueError(f"Model mismatch in trial {r['trial']} cycle {i}")


def events(rows):
    onsets = [
        i
        for i, r in enumerate(rows)
        if r["late"] and (not i or not rows[i - 1]["late"])
    ]
    alerts = [i for i, r in enumerate(rows) if r["warning"]]
    leads = []
    for i in alerts:
        j = next((j for j in onsets if i < j <= i + 3), None)
        if j is not None:
            # Device clock, adjusted for measured inference call duration.
            leads.append(
                (
                    rows[j]["release_us"]
                    + 100000
                    - rows[i]["finish_us"]
                    - rows[i]["inference_us"]
                )
                / 1000
            )
    return onsets, alerts, leads


def graph(rows, width):
    sub = rows[-width:]
    ms = [r["response_us"] / 1000 for r in sub]
    lines = []
    for level in (150, 125, 100, 75, 50, 25, 0):
        chars = []
        for v in ms:
            point = min(150, 25 * int(v / 25 + 0.5))
            glyph = (
                "▲"
                if level == 150 and v > 150
                else "●"
                if level == point
                else "─"
                if level == 100
                else " "
            )
            chars.append(
                color(glyph, 91 if v > 100 else 96) if glyph in "▲●" else glyph
            )
        lines.append(f"{level:>3} │" + "".join(chars))
    lines.append(
        " ML │" + "".join(color("W", 93) if r["warning"] else " " for r in sub)
    )
    lines.append(" D/L│" + "".join(color("X", 91) if r["late"] else " " for r in sub))
    return lines


def draw(mode, rows, number, total, blind):
    last = rows[-1]
    width = max(12, min(80, shutil.get_terminal_size().columns - 9))
    title = (
        "BLIND"
        if blind and len(rows) < CYCLES
        else PLAN[last["trial"] - BASE][0].upper()
    )
    state = (
        color("MISS", 91)
        if last["late"]
        else color("WARNING", 93)
        if last["warning"]
        else color("ON TIME", 92)
    )
    onsets, alerts, _ = events(rows)
    msg = [
        color(f" ERRF V3   /   {mode}   /   {number:02}/{total:02}   {title}", 96),
        f" Cycle {len(rows):2}/80    {last['response_us'] / 1000:7.2f} ms    {state}     Inference {last['inference_us']} us",
        " Response (ms)   |   Deadline 100 ms   |   ▲ above 150 ms",
        *graph(rows, width),
        " W = predicts a miss in next 3 cycles     X = actual miss",
        f" Warnings {len(alerts)}    Late episodes {len(onsets)}    Peak {max(r['response_us'] for r in rows) / 1000:.1f} ms",
    ]
    recent = [i for i, r in enumerate(rows) if r["warning"] or i in onsets]
    if recent:
        j = recent[-1]
        msg.append(
            f" Last event at cycle {j}: "
            + ("WARNING" if rows[j]["warning"] else "LATE EPISODE BEGAN")
        )
    print("\033[H" + "\033[K\n".join(msg) + "\033[K\033[J", flush=True)


def session(device, folder, ids, boot, mode, show=True, blind=False):
    model = json.loads((ROOT / "v3/tree.json").read_text())
    manifest = []
    trials = []
    flat = []
    all_leads = []
    if device:
        folder.mkdir(parents=True, exist_ok=False)
    else:
        manifest = json.loads((folder / "manifest.json").read_text())["trials"]
    for number, idx in enumerate(ids, 1):
        trial = BASE + idx
        path = folder / f"{trial}.txt"
        rows = []
        if device:
            device.write(f"@{trial}\n".encode())
        elif hashlib.sha256(path.read_bytes()).hexdigest() != next(
            m["sha256"] for m in manifest if m["trial"] == trial
        ):
            raise ValueError("Trace digest mismatch")
        with path.open("xb" if device else "rb") as f:
            for i in range(CYCLES):
                if device:
                    line = device.readline()
                    f.write(line)
                else:
                    line = f.readline()
                    if show:
                        time.sleep(0.1)
                rows.append(parse(line, boot, trial, rows))
                if show:
                    draw(mode, rows, number, len(ids), blind)
            if not device and f.read(1):
                raise ValueError("Unexpected extra data")
        check_predictions(rows, model)
        if device:
            manifest.append(
                dict(trial=trial, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            )
            (folder / "manifest.json").write_text(
                json.dumps(dict(boot=boot, trials=manifest), indent=2)
            )
        flat.extend(rows)
        onsets, alerts, leads = events(rows)
        all_leads += leads
        trials.append(
            dict(
                trial=trial,
                profile=PLAN[idx][0],
                episodes=len(onsets),
                hits=len(leads),
                false_alerts=len(alerts) - len(leads),
                late_cycles=sum(r["late"] for r in rows),
                peak_ms=max(r["response_us"] for r in rows) / 1000,
            )
        )
        if show and blind:
            time.sleep(1.5)
    if device:
        for name, data in [("cycles", flat), ("runs", trials)]:
            with (folder / f"{name}.csv").open("x", newline="") as f:
                w = csv.DictWriter(f, fieldnames=data[0])
                w.writeheader()
                w.writerows(data)
    hits = len(all_leads)
    total = sum(t["episodes"] for t in trials)
    false = sum(t["false_alerts"] for t in trials)

    def ratio(k):
        return f"{hits / k:.1%}" if k else "n/a"

    text = [
        f"ERRF V3   /   {mode}   /   {len(flat)} hardware cycles",
        f"Warnings matched {hits}/{total} episodes   |   {false} false alerts",
        f"Precision {ratio(hits + false)}   Recall {ratio(total)}   Median lead "
        + (f"{median(all_leads):.2f} ms" if hits else "n/a"),
        "Trial  Profile     Hits / episodes   False    Peak ms",
    ]
    for t in trials:
        text.append(
            f"{t['trial']:>4}   {t['profile']:<10}    {t['hits']} / {t['episodes']}         {t['false_alerts']}      {t['peak_ms']:7.2f}"
        )
    if device:
        (folder / "summary.txt").write_text("\n".join(text) + "\n")
    print("\n" + "\n".join(text), flush=True)
    return flat, trials


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group()
    g.add_argument("--replay", type=Path)
    g.add_argument("--live", action="store_true")
    p.add_argument("--demo", action="store_true", help="Three blind rounds")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--port")
    arg = p.parse_args()
    show = not arg.quiet and sys.stdout.isatty()
    if show:
        print("\033[2J\033[?25l", end="")
    try:
        if arg.replay:
            info = json.loads((arg.replay / "manifest.json").read_text())
            ids = DEMO if arg.demo else [t["trial"] - BASE for t in info["trials"]]
            session(None, arg.replay, ids, info["boot"], "REPLAY", show, arg.demo)
        elif arg.live:
            import serial
            from serial.tools.list_ports import comports

            port = arg.port or choose(comports())
            with serial.Serial(port, 115200, timeout=2, write_timeout=2) as dev:
                time.sleep(0.8)
                dev.reset_input_buffer()
                dev.write(b"V")
                reply = dev.readline().strip().split(b",")
                if (
                    len(reply) != 4
                    or reply[0] != b"ERRF3"
                    or reply[2] != b"1"
                    or int(reply[3]) != len(PLAN)
                ):
                    raise SystemExit(
                        "V3 handshake failed. Close other serial monitors and check the board."
                    )
                folder = (
                    ROOT
                    / "live-runs"
                    / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                )
                session(
                    dev,
                    folder,
                    DEMO if arg.demo else list(range(len(PLAN))),
                    int(reply[1]),
                    "LIVE",
                    show,
                    arg.demo,
                )
                print("Saved", folder)
        else:
            p.error("Select --live or --replay FOLDER")
    finally:
        if show:
            print("\033[?25h", end="", flush=True)


if __name__ == "__main__":
    main()
