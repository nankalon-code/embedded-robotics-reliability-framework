import csv
import unittest
from collections import defaultdict
from itertools import zip_longest

from experiments import ROOT, episodes


def read(name):
    with (ROOT / "day2" / f"{name}.csv").open() as f:
        yield from csv.DictReader(f)


class Audit(unittest.TestCase):
    def test_groups(self):
        groups = defaultdict(set)
        seen = set()
        for r in read("runs"):
            self.assertNotIn(r["run_id"], seen)
            seen.add(r["run_id"])
            groups[r["group_seed"]].add(r["split"])
        self.assertEqual(len(seen), 300)
        self.assertEqual(len(groups), 60)
        self.assertTrue(all(len(v) == 1 for v in groups.values()))

    def test_outcomes(self):
        flags = defaultdict(list)
        ends = defaultdict(int)
        for t, y in zip_longest(read("timing"), read("outcomes")):
            rid = t["run_id"]
            self.assertEqual((rid, t["cycle"]), (y["run_id"], y["cycle"]))
            i, rel, s, e, d, r = map(int, list(t.values())[1:])
            self.assertEqual((i, rel), (len(flags[rid]), i * 100000))
            self.assertGreaterEqual(s, max(ends[rid], rel))
            self.assertGreater(e, s)
            self.assertEqual((d, r), (s - rel, e - s))
            self.assertEqual(int(y["missed"]), int(d + r > 100000))
            flags[rid].append(int(y["missed"]))
            ends[rid] = e
        self.assertEqual(len(flags), 300)
        self.assertEqual(set(map(len, flags.values())), {160})
        expected = [(rid, a, b) for rid, seq in flags.items() for a, b in episodes(seq)]
        self.assertEqual(
            expected,
            [
                (r["run_id"], int(r["first_cycle"]), int(r["stop_exclusive"]))
                for r in read("episodes")
            ],
        )

    def test_windows(self):
        windows = defaultdict(list)
        for w in read("windows"):
            a, b = int(w["first_cycle"]), int(w["stop_exclusive"])
            self.assertTrue(0 <= a < b <= 160)
            windows[w["run_id"]].append((a, b))
        for row in read("runs"):
            self.assertEqual(
                len(windows[row["run_id"]]),
                {"normal": 0, "burst_pair": 2}.get(row["workload"], 1),
            )
