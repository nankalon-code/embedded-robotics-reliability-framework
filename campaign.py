"""Generate an experiment plan only. No device access and no synthetic observations."""

import csv
import random
import sys

SPLITS = ("train",) * 3 + ("validation", "test", "test")
PERIOD_MS = 100
CYCLES = 200
PROFILES = ("ramp", "stall", "steady", "cpu", "memory")


def plan(seed=2026):
    """Randomize within each boot. Keep compound stress entirely out of training."""
    for boot, split in enumerate(SPLITS, 1):
        rng = random.Random(seed + boot)
        profiles = list(PROFILES) * 3
        if split == "test":
            profiles.extend(["cpu_plus_wait"] * 3)
        rng.shuffle(profiles)
        yield (boot, split, 0, "clean", 3000, 0, 0, 0, 0, 0)
        for run, profile in enumerate(profiles, 1):
            start = rng.randint(20, 135)
            duration = rng.randint(10, 35)
            wait = cpu = heap = 0
            if profile == "ramp":
                wait = rng.randint(80, 145)
            elif profile == "stall":
                duration, wait = 1, rng.randint(130, 430)
            elif profile == "steady":
                wait = rng.randint(65, 97)
            elif profile == "memory":
                heap = rng.choice([4, 8, 16, 32])
            else:
                cpu = rng.randint(5, 35)
                if profile == "cpu_plus_wait":
                    wait = rng.randint(75, 95)
            yield (boot, split, run, profile, CYCLES, start, duration, wait, cpu, heap)


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        "planned_boot split run profile cycles onset_cycle duration_cycles "
        "target_wait_ms competitor_ms_per_period allocation_kib".split()
    )
    writer.writerows(plan())
