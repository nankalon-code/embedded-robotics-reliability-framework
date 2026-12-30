"""Predeclared V3 test schedule. No timing measurements or model training."""

from pathlib import Path

# profile, onset, duration, target wait (ms), competitor budget (ms)
PLAN = [
    ("clean", 0, 0, 0, 0),
    ("ramp", 13, 25, 122, 0),
    ("stall", 31, 1, 295, 0),
    ("plateau", 18, 35, 93, 0),
    ("combined", 24, 15, 86, 22),
    ("ramp", 25, 27, 94, 0),
    ("cpu", 15, 35, 0, 29),
    ("ramp", 10, 34, 114, 0),
    ("plateau", 27, 25, 96, 0),
    ("stall", 18, 1, 326, 0),
    ("combined", 21, 24, 73, 18),
    ("ramp", 11, 20, 139, 0),
    ("clean", 0, 0, 0, 0),
    ("ramp", 17, 31, 98, 0),
    ("combined", 15, 21, 91, 24),
    ("cpu", 30, 24, 0, 33),
    ("stall", 26, 1, 245, 0),
    ("ramp", 12, 29, 129, 0),
]
CYCLES = 80
BASE = 200


def render():
    return "".join(
        f"    {{{CYCLES}, {a}, {n}, {wait}, {cpu}, 0, {str(name == 'ramp').lower()}}},\n"
        for name, a, n, wait, cpu in PLAN
    )


if __name__ == "__main__":
    Path(__file__).with_name("firmware").joinpath("src/fresh.inc").write_text(render())
