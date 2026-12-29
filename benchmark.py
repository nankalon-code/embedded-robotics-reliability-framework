"""Offline three-cycle early warning benchmark on verified LAB1 recordings."""

import csv
import io
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from sklearn.tree import DecisionTreeClassifier, export_text

from device_lab import report

ROOT = Path(__file__).resolve().parent
HORIZON = 3
FEATURES = ["response_ms", "ewma_ms", "two_step_change_ms"]


@dataclass
class Run:
    profile: str
    variant: int
    times: list
    late: list

    def onsets(self):
        return [
            i for i, v in enumerate(self.late) if v and (i == 0 or not self.late[i - 1])
        ]

    def examples(self):
        """Decide at completion. Ignore warm-up, late jobs and censored tails."""
        response = [(finish - release) / 1000 for release, finish in self.times]
        avg = response[0]
        for i, value in enumerate(response):
            avg = 0.5 * value + 0.5 * avg
            if i < 2 or self.late[i] or i + HORIZON >= len(response):
                continue
            features = [value, avg, value - response[i - 2]]
            yield i, features, any(self.late[i + 1 : i + 1 + HORIZON])


def load(folder):
    with redirect_stdout(io.StringIO()):
        report(folder)
    with (folder / "runs.csv").open() as stream:
        runs = {
            r["run_id"]: Run(r["profile"], int(r["variant"]), [], [])
            for r in csv.DictReader(stream)
        }
    with (folder / "timing.csv").open() as stream:
        for r in csv.DictReader(stream):
            run = runs[r["run_id"]]
            run.times.append((int(r["release_us"]), int(r["finish_us"])))
            run.late.append(bool(int(r["missed"])))
    return list(runs.values())


def score(runs, predict):
    """Issue at most one alert per forecast window. Count each onset once."""
    total = false = 0
    leads = []
    for run in runs:
        events = run.onsets()
        total += len(events)
        examples = list(run.examples())
        alerts = predict([x for _, x, _ in examples])
        next_allowed = 0
        for (i, _, _), alert in zip(examples, alerts):
            if not alert or i < next_allowed:
                continue
            next_allowed = i + HORIZON
            event = next((j for j in events if i < j <= i + HORIZON), None)
            if event is None:
                false += 1
            else:
                leads.append((run.times[event][0] + 100000 - run.times[i][1]) / 1000)
    return len(leads), total, false, median(leads) if leads else None


def rule(column, threshold):
    return lambda batch: [x[column] >= threshold for x in batch]


def tune(validation, column):
    # Prefer zero false warnings, then more hits, then the higher cutoff.
    candidates = []
    for threshold in range(50, 106, 5):
        hits, _, false, _ = score(validation, rule(column, threshold))
        candidates.append((-false, hits, threshold))
    return max(candidates)[2]


def main():
    first = load(ROOT / "hardware")
    train = [r for r in first if r.variant < 2]
    valid = [r for r in first if r.variant == 2]
    x, y = zip(*[(f, y) for r in train for _, f, y in r.examples()])
    tree = DecisionTreeClassifier(max_depth=2, min_samples_leaf=5, random_state=42)
    tree.fit(x, y)
    methods = {}
    for col, name in enumerate(["Threshold", "EWMA"]):
        cutoff = tune(valid, col)
        methods[f"{name} {cutoff} ms"] = rule(col, cutoff)
    methods["Decision tree"] = tree.predict
    print("ESP32-S3  |  3-cycle early warning  |  offline replay")
    print(
        f"Train: {len(train)} runs, {sum(y)} positive windows / {len(y)}. Validation: {len(valid)} runs."
    )
    print(export_text(tree, feature_names=FEATURES))
    test = load(ROOT / "repeat")
    for label, runs in [
        ("All profiles", test),
        ("Ramps", [r for r in test if r.profile == "ramp"]),
        (
            "Stalls and bursts",
            [r for r in test if r.profile in ("stall", "burst_pair")],
        ),
        ("Controls", [r for r in test if r.profile in ("baseline", "steady_wait")]),
    ]:
        print(f"\n{label:<20}  Warned/events    False alerts   Median lead")
        for name, fn in methods.items():
            hits, total, false, lead = score(runs, fn)
            duration = f"{lead:.2f} ms" if lead is not None else "--"
            print(f"{name:<20}  {hits:>3} / {total:<3} {false:>15}  {duration:>14}")


if __name__ == "__main__":
    main()
