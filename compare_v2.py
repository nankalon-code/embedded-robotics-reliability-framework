"""Offline, boot-disjoint V2 benchmark. Hold out profiles and schedule metadata."""

import argparse
import csv
import json
import struct
from itertools import groupby
from pathlib import Path

from sklearn.tree import DecisionTreeClassifier, export_text

from benchmark import FEATURES, HORIZON, Run, rule, score, tune
from collect_v2 import verify


def by_split(folder):
    groups = {"train": [], "validation": [], "test": []}
    raw = verify(folder)
    with (folder / "timing.csv").open() as f:
        csv_rows = csv.reader(f)
        next(csv_rows)
        if list(csv_rows) != [list(map(str, row)) for row in raw]:
            raise ValueError("CSV does not match raw measurements")
    for _, rows in groupby(raw, key=lambda row: row[5]):
        rows = list(rows)
        boot, split, _, profile = rows[0][:4]
        times = [(r[7], r[9]) for r in rows]
        groups[split].append(Run(profile, boot, times, [bool(r[-1]) for r in rows]))
    return groups


def tree_rules(tree, node=0):
    """Preserve exact thresholds and learned labels without a pickle dependency."""
    model = tree.tree_
    if model.children_left[node] == model.children_right[node]:
        return bool(tree.classes_[model.value[node, 0].argmax()])
    return {
        "field": FEATURES[model.feature[node]],
        "cutoff_ms": float(model.threshold[node]),
        "le": tree_rules(tree, model.children_left[node]),
        "gt": tree_rules(tree, model.children_right[node]),
    }


def predict_rules(node, features):
    """Match sklearn's float32 input conversion at decision boundaries."""
    while isinstance(node, dict):
        value = features[FEATURES.index(node["field"])]
        x = struct.unpack("f", struct.pack("f", value))[0]
        node = node["le" if x <= node["cutoff_ms"] else "gt"]
    return node


def compare(folder):
    splits = by_split(folder)
    train = splits["train"]
    valid = splits["validation"]
    test = splits["test"]
    x, y = zip(*[(f, t) for r in train for _, f, t in r.examples()])
    tree = DecisionTreeClassifier(max_depth=2, min_samples_leaf=5, random_state=42)
    tree.fit(x, y)
    models = {"Frozen 95 ms": rule(0, 95)}
    for i, name in enumerate(["Threshold", "EWMA"]):
        cutoff = tune(valid, i)
        models[f"{name} {cutoff} ms"] = rule(i, cutoff)
    models["Decision tree"] = tree.predict
    rules = tree_rules(tree)
    for group in splits.values():
        batch = [f for r in group for _, f, _ in r.examples()]
        if [predict_rules(rules, f) for f in batch] != tree.predict(batch).tolist():
            raise ValueError("Exported model failed replay")
    artifact = {
        "features": FEATURES,
        "horizon_cycles": HORIZON,
        "ewma_alpha": 0.5,
        "period_us": 100000,
        "training_boots": [1, 2, 3],
        "rules": rules,
        "methods": list(models),
    }
    (folder / "model.json").write_text(json.dumps(artifact, indent=2) + "\n")
    print(
        f"Tree trained on {len(x)} windows, {sum(y)} positive. Alert horizon: 3 cycles."
    )
    print(export_text(tree, feature_names=FEATURES))
    for split, runs in splits.items():
        print(
            split,
            len(runs),
            "runs",
            sum(len(r.late) for r in runs),
            "cycles",
            sum(sum(r.late) for r in runs),
            "misses",
            sum(len(r.onsets()) for r in runs),
            "episodes",
        )
    results = []
    for profile in ["all"] + sorted({r.profile for r in test}):
        runs = [r for r in test if profile == "all" or r.profile == profile]
        print(f"\n{profile:<18}   warned / total    false   median lead")
        for name, fn in models.items():
            hits, n, false, lead = score(runs, fn)
            value = f"{lead:.2f} ms" if lead is not None else "--"
            print(f"{name:<19}  {hits:4} / {n:4}   {false:6}   {value:>12}")
            results.append([profile, name, hits, n, false, lead])
    with (folder / "scores.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow("profile method warned episodes false_alerts median_lead_ms".split())
        w.writerows(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    compare(parser.parse_args().folder)
