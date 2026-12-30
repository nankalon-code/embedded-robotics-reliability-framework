"""Offline first-cutoff counterfactual. Hold packet acceptance and arrivals fixed."""

from statistics import median
from live_v5 import PLAN
from boot_v6 import COUNT


def first_cutoff(path, ttl):
    last = None
    for line in path.read_text().splitlines():
        tag, *parts = line.split(",")
        if tag == "STOP":
            continue
        _, _, _, _, issued, received, result, *_ = map(int, parts)
        if last is not None and last + ttl <= received:
            return last + ttl
        if result == 0:
            last = issued
    return None


def sweep(folder):
    lines = ["Policy          Extra cuts/30   Stall lag ms   Heartbeat lag ms"]
    for ms in [200, 205, 225, 250, None]:
        stall = []
        loss = []
        extra = 0
        for i in range(1, COUNT + 1):
            for n, (profile, _) in enumerate(PLAN):
                path = folder / f"boot-{i}" / f"{n:02}.raw"
                stop = next(
                    (
                        line.split(",")
                        for line in path.read_text().splitlines()
                        if line.startswith("STOP,")
                    ),
                    None,
                )
                cutoff = (
                    (int(stop[-1]) if stop else None)
                    if ms is None
                    else first_cutoff(path, ms * 1000)
                )
                if profile not in (5, 6):
                    extra += int(cutoff is not None)
                else:
                    if cutoff is None or stop is None:
                        raise ValueError("Missing expected cutoff")
                    (stall if profile == 6 else loss).append(
                        (cutoff - int(stop[-2])) / 1000
                    )
        label = "S3 measured" if ms is None else f"{ms} ms ideal"
        lines.append(f"{label:16}{extra:9}{median(stall):16.3f}{median(loss):19.3f}")
    return "\n".join(lines)
