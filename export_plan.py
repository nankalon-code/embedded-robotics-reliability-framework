"""Compile the seeded experiment plan into a bounded, read-only firmware table."""

from pathlib import Path

from campaign import plan


def render():
    return "".join(
        f"    {{{cycles}, {onset}, {duration}, {wait}, {cpu}, {heap}, {str(profile == 'ramp').lower()}}},\n"
        for _, _, _, profile, cycles, onset, duration, wait, cpu, heap in plan()
    )


if __name__ == "__main__":
    Path(__file__).with_name("firmware").joinpath("src/trials.inc").write_text(render())
