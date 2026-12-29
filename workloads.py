"""Deterministic synthetic timing traces. All durations are in microseconds."""

from random import Random

SCENARIOS = ("baseline", "busy", "overload", "stall")


def runtime(i, scenario, rng):
    if scenario == "baseline":
        return rng.randint(120, 180)
    normal = rng.randint(30000, 45000)
    if scenario == "busy":
        return rng.randint(70000, 95000)
    if scenario == "stall" and i == 50:
        return 350000
    if scenario == "overload" and 30 <= i < 60:
        return min(115000, normal + (i - 30) * 3500)
    return normal


def simulate(scenario, seed=1):
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    rng = Random(seed)
    finish = 0
    for i in range(100):
        due = (i + 1) * 100000
        start = max(finish, due + rng.randint(0, 999))
        finish = start + runtime(i, scenario, rng)
        yield i, due, start, finish, 240000
