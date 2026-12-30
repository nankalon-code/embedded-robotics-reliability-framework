"""Offline V3 training. The audited data, selection scores and model are saved locally."""

import csv
import hashlib
import json
import os
import sqlite3
import tempfile
from itertools import groupby
from pathlib import Path
from statistics import median

import numpy as np
from sklearn.tree import DecisionTreeClassifier, export_text

from benchmark import Run
from collect_v2 import FIELDS, verify

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "measured-v2-complete"
OUT = ROOT / "v3"
FEATURES = ["response_us", "sustained_rise_us", "projected_us"]
HEADER = [
    "boot",
    "split",
    "run",
    "profile",
    *FIELDS,
    "delay_us",
    "runtime_us",
    "missed",
]
# A trusted reference to the reviewed V2 measurement export. Raw serial files
# must also agree with the independent manifest checks and derived labels.
EXPECTED = "3cfd08f2120fb9d9fcfeee324698cb1fce938fc9484d3b44c58df67306b35c35"


def features(a, b, c):
    rise = max(0, min(b - a, c - b))
    return (c, rise, c + 3 * rise)


def examples(rows):
    """Reset history at run boundaries. Labels exclusively use future samples."""
    response = [r[9] - r[7] for r in rows]
    for i in range(2, len(rows) - 3):
        if response[i] <= 100000:
            yield (
                rows[i][5],
                i,
                *features(*response[i - 2 : i + 1]),
                int(any(x > 100000 for x in response[i + 1 : i + 4])),
            )


def database(folder, db):
    raw = verify(folder)
    path = folder / "timing.csv"
    if hashlib.sha256(path.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("Expected the reviewed V2 export. Raw files left untouched.")
    with path.open() as f:
        csv_rows = csv.reader(f)
        if next(csv_rows) != HEADER or list(csv_rows) != [
            list(map(str, r)) for r in raw
        ]:
            raise ValueError("Export is inconsistent with serial measurements")
    if len(raw) != 37200:
        raise ValueError("Unexpected sample count")
    db.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE runs(trial INTEGER PRIMARY KEY,boot INTEGER NOT NULL,
      split TEXT NOT NULL,profile TEXT NOT NULL,
      CHECK((boot BETWEEN 1 AND 3 AND split='train') OR
            (boot=4 AND split='validation') OR (boot IN (5,6) AND split='test')),
      CHECK(profile!='cpu_plus_wait' OR split='test'));
    CREATE TABLE samples(trial INTEGER REFERENCES runs,cycle INTEGER,
      release_us INTEGER NOT NULL,start_us INTEGER NOT NULL,finish_us INTEGER NOT NULL,
      heap_bytes INTEGER NOT NULL,missed INTEGER NOT NULL,
      PRIMARY KEY(trial,cycle), CHECK(start_us>=release_us AND finish_us>start_us),
      CHECK(missed=(finish_us-release_us>100000)));
    CREATE TABLE windows(trial INTEGER,cycle INTEGER,response_us INTEGER NOT NULL,
      sustained_rise_us INTEGER NOT NULL,projected_us INTEGER NOT NULL,
      target INTEGER NOT NULL CHECK(target IN (0,1)),PRIMARY KEY(trial,cycle),
      FOREIGN KEY(trial,cycle) REFERENCES samples);
    """)
    for trial, group in groupby(raw, lambda r: r[5]):
        rows = list(group)
        boot, split, _, profile = rows[0][:4]
        db.execute("INSERT INTO runs VALUES (?,?,?,?)", (trial, boot, split, profile))
        db.executemany(
            "INSERT INTO samples VALUES (?,?,?,?,?,?,?)",
            [(trial, r[6], r[7], r[8], r[9], r[10], r[-1]) for r in rows],
        )
        db.executemany("INSERT INTO windows VALUES (?,?,?,?,?,?)", examples(rows))
    db.commit()
    if (
        db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Database integrity check failed")


def load(db, split):
    query = """SELECT trial,profile,cycle,release_us,finish_us,missed
             FROM samples JOIN runs USING(trial) WHERE split=? ORDER BY trial,cycle"""
    traces = []
    for trial, rows in groupby(db.execute(query, (split,)), lambda r: r[0]):
        data = list(rows)
        traces.append(
            Run(
                data[0][1],
                trial,
                [(r[3], r[4]) for r in data],
                [bool(r[5]) for r in data],
            )
        )
    query = """SELECT trial,cycle,response_us,sustained_rise_us,projected_us,target
             FROM windows JOIN runs USING(trial) WHERE split=? ORDER BY trial,cycle"""
    windows = list(db.execute(query, (split,)))
    print(
        f"{split:12} {len(traces):3} runs   {len(windows):6,} windows   {sum(r[-1] for r in windows):3} positive"
    )
    return traces, windows


def evaluate(data, predict):
    """Score non-overlapping alerts against each new late episode."""
    traces, windows = data
    probs = predict([r[2:5] for r in windows])
    alerts = {(r[0], r[1]) for r, y in zip(windows, probs, strict=True) if y}
    leads = []
    false = total = 0
    for run in traces:
        events = run.onsets()
        total += len(events)
        eligible = 0
        for i in range(len(run.times)):
            if i < eligible or (run.variant, i) not in alerts:
                continue
            eligible = i + 3
            event = next((j for j in events if i < j <= i + 3), None)
            if event is None:
                false += 1
            else:
                leads.append((run.times[event][0] + 100000 - run.times[i][1]) / 1000)
    hits = len(leads)
    return dict(
        hits=hits,
        episodes=total,
        false_alerts=false,
        precision=hits / (hits + false) if hits + false else None,
        recall=hits / total if total else None,
        f1=2 * hits / (hits + false + total) if hits + false + total else 0,
        median_lead_ms=median(leads) if leads else None,
    )


def select(train, valid):
    rows = train[1]
    x = [r[2:5] for r in rows]
    y = [r[5] for r in rows]
    candidates = []
    for depth in (1, 2, 3):
        for weight in (1, 5, 20):
            model = DecisionTreeClassifier(
                max_depth=depth,
                min_samples_leaf=5,
                class_weight={False: 1, True: weight},
                random_state=42,
            )
            model.fit(x, np.asarray(y, dtype=bool))
            metrics = evaluate(valid, model.predict)
            print(
                f"depth {depth}   weight {weight:2}   validation F1 {metrics['f1']:.3f}   false alerts {metrics['false_alerts']}"
            )
            candidates.append((model, metrics))
    return max(
        candidates,
        key=lambda pair: (
            pair[1]["f1"],
            -pair[1]["false_alerts"],
            -pair[0].get_depth(),
            -pair[0].class_weight[True],
        ),
    )


def percent(value):
    return "  n/a" if value is None else f"{value:5.1%}"


def export_cpp(tree):
    def branch(i, level):
        indent = "    " * level
        if tree.children_left[i] == tree.children_right[i]:
            label = "true" if tree.value[i, 0].argmax() else "false"
            return indent + "return " + label + ";\n"
        test = f"if (f[{tree.feature[i]}] <= {float(tree.threshold[i])}f) {{"
        return (
            indent
            + test
            + "\n"
            + branch(tree.children_left[i], level + 1)
            + indent
            + "}\n"
            + branch(tree.children_right[i], level)
        )

    return "// Generated by train_v3.py. Inputs in microseconds.\n" + branch(0, 1)


def replay(db, model):
    """Export reference outputs for the native parity test including cooldown."""
    with (OUT / "replay.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        for (trial,) in db.execute("SELECT trial FROM runs ORDER BY trial"):
            rows = db.execute(
                "SELECT finish_us-release_us FROM samples WHERE trial=? ORDER BY cycle",
                (trial,),
            )
            values = [r[0] for r in rows]
            batch = [features(*values[i - 2 : i + 1]) for i in range(2, len(values))]
            predictions = [False, False, *model.predict(batch)]
            next_allowed = 0
            for i, (value, pred) in enumerate(zip(values, predictions, strict=True)):
                warn = (
                    value <= 100000
                    and i >= next_allowed
                    and i + 3 < len(values)
                    and pred
                )
                if warn:
                    next_allowed = i + 3
                writer.writerow(
                    [
                        trial,
                        i,
                        value,
                        len(values) - i - 1,
                        int(warn),
                        int(value > 100000),
                    ]
                )


def main():
    OUT.mkdir(exist_ok=True)
    print("ERRF V3   |   ESP32-S3 offline training\n")
    print("[1/4] Checking 102 USB records, their hashes and every CSV field...")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp) / "training.sqlite"
        db = sqlite3.connect(path)
        try:
            database(DATA, db)
            print("37,200 measured cycles verified. No simulated rows.")
            print("[2/4] Building causal windows by boot...")
            train = load(db, "train")
            valid = load(db, "validation")
            print("[3/4] Training nine trees using boots 1-3. Boot 4 selects event F1.")
            model, metrics = select(train, valid)
            print(export_text(model, feature_names=FEATURES))
            print("[4/4] Retrospective replay on boots 5-6 (previously studied in V2)")
            test = load(db, "test")
            replay(db, model)
        finally:
            db.close()
        os.replace(path, OUT / "training.sqlite")
    results = {}
    print("Method          Hits    False  Precision  Recall")
    with (DATA / "scores.csv").open() as f:
        for row in csv.DictReader(f):
            if row["profile"] != "all" or row["method"] not in (
                "Frozen 95 ms",
                "Decision tree",
            ):
                continue
            hits, total, false = map(
                int, (row["warned"], row["episodes"], row["false_alerts"])
            )
            print(
                f"V2 {row['method']:<13} {hits}/{total}    {false:3}     {percent(hits / (hits + false))}   {percent(hits / total)}"
            )
    for profile in ["all"] + sorted({r.profile for r in test[0]}):
        runs = [r for r in test[0] if profile == "all" or r.profile == profile]
        ids = {r.variant for r in runs}
        windows = [w for w in test[1] if w[0] in ids]
        result = evaluate((runs, windows), model.predict)
        results[profile] = result
        print(
            f"V3 {profile:<13} {result['hits']}/{result['episodes']:<2}    {result['false_alerts']:3}     {percent(result['precision'])}   {percent(result['recall'])}"
        )
    artifact = {
        "columns": FEATURES,
        "data_sha256": EXPECTED,
        "weight": model.class_weight[True],
        "max_depth": model.max_depth,
        "validation": metrics,
        "test_replay": results,
        "nodes": [],
    }
    tree = model.tree_
    for i in range(tree.node_count):
        artifact["nodes"].append(
            dict(
                feature=int(tree.feature[i]),
                cutoff=float(tree.threshold[i]),
                left=int(tree.children_left[i]),
                right=int(tree.children_right[i]),
                warn=bool(model.classes_[tree.value[i, 0].argmax()]),
            )
        )
    (ROOT / "firmware/src/trained_v3.inc").write_text(export_cpp(tree))
    (OUT / "tree.json").write_text(json.dumps(artifact, indent=2) + "\n")
    print("\nRetrospective comparison     Precision             Recall")
    for label, precision, recall in [
        ("V2", 0.40, 4 / 14),
        ("V3", results["all"]["precision"], results["all"]["recall"]),
    ]:
        bars = ["#" * round(20 * (v or 0)) for v in (precision, recall)]
        print(f"{label}                          {bars[0]:20}  {bars[1]}")
    print("Saved v3/training.sqlite and v3/tree.json. No device changes.")


if __name__ == "__main__":
    main()
