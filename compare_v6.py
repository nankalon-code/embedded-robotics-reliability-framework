"""Paired validation of two complete V5 command test sessions."""

import argparse
import hashlib
import json
from pathlib import Path

from live_v5 import PLAN, run


def validate(folder):
    info = json.loads((folder / "manifest.json").read_text())
    if info["plan"] != [list(step) for step in PLAN]:
        raise ValueError("Expected the full nine-trial schedule")
    names = {f"{i:02}.raw" for i in range(len(PLAN))}
    if set(info["hashes"]) != names or {p.name for p in folder.glob("*.raw")} != names:
        raise ValueError("Expected exactly nine raw traces")
    for name in names:
        if (
            hashlib.sha256((folder / name).read_bytes()).hexdigest()
            != info["hashes"][name]
        ):
            raise ValueError(f"Changed recording {name}")
    return info, run(None, folder, info["boot"], PLAN, True)


def compare(first, second):
    a, x = validate(first)
    b, y = validate(second)
    if set(a["hashes"].values()) & set(b["hashes"].values()):
        raise ValueError("Reused trace. Capture another full run.")
    print(
        "Same boot ID" if a["boot"] == b["boot"] else "Different boot IDs",
        "| Physical board identity requires operator confirmation",
    )
    print(
        "Trial                     Peak A/B (us)       Stop lag A/B (us)    Resume A/B (us)"
    )
    for i, (u, v) in enumerate(zip(x, y, strict=True)):

        def pair(k):
            return f"{u[k]}/{v[k]}" if u[k] != "" else "-"

        label = u["profile"] + (" (held)" if u["hold"] else "")
        print(f"{label:26}{pair('peak_us'):20}{pair('lag_us'):21}{pair('resume_us')}")
    print(
        "PASS | Both sessions reproduced the expected receiver behavior. Timing differences are descriptive."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    compare(args.first, args.second)
