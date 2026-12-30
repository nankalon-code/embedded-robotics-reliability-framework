"""Replay a virtual motor receiver using the same clock as the controller."""

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Receiver:
    def __init__(self, ttl):
        if ttl <= 0:
            raise ValueError("TTL must be positive")
        self.ttl = ttl
        self.last = -1
        self.armed = False
        self.moving = False
        self.after = -1
        self.now = -1

    def tick(self, now, trip=False):
        if now < self.now:
            raise ValueError("Clock reversal")
        self.now = now
        if trip or (self.moving and now >= self.last + self.ttl):
            self.armed = self.moving = False

    def arm(self, now, ready):
        self.tick(now)
        if not ready or self.armed:
            return False
        self.after = now
        self.armed = True
        return True

    def receive(self, now, issued):
        self.tick(now)
        if (
            not self.armed
            or not max(self.after, self.last) < issued <= now
            or now - issued >= self.ttl
        ):
            return False
        self.last = issued
        self.moving = True
        return True


def compare(rows, ttl, guard):
    receiver = Receiver(ttl)
    receiver.arm(0, True)
    for r in rows:
        due = r["release_us"] + 100000
        end = r["finish_us"]
        if receiver.moving:
            expiry = receiver.last + ttl
            detection = r["detected_us"]
            cutoff = min(expiry, detection) if guard and detection else expiry
            if cutoff <= end:
                receiver.tick(cutoff, guard and cutoff == detection)
                return cutoff - due if r["late"] else "early"
        receiver.receive(end, r["release_us"])
    return None


def report(path, ttl):
    groups = {}
    with path.open() as f:
        for row in csv.DictReader(f):
            r = {k: int(v) for k, v in row.items()}
            groups.setdefault(r["trial"], []).append(r)
    print(
        f"SIMULATION | TTL {ttl / 1000:g} ms | first cutoff relative to deadline (us)"
    )
    print("Trial    Timeout    Timeout + guard")
    for trial, rows in groups.items():
        a, b = [compare(rows, ttl, g) for g in (False, True)]
        print(f"{trial:5} {str(a):>10} {str(b):>18}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--ttl-ms", type=int, default=250)
    report(ROOT / "v4-session/cycles.csv", p.parse_args().ttl_ms * 1000)
