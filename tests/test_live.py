import json
import unittest

from fresh_plan import PLAN, render
from live_v3 import ROOT, check_predictions, events, parse


class LiveTests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual((ROOT / "firmware/src/fresh.inc").read_text(), render())
        for _, a, n, w, c in PLAN:
            self.assertLessEqual(a + n, 65)
            self.assertLessEqual(w, 430)
            self.assertLessEqual(c, 35)

    def test_stall(self):
        rows = []
        finish = 0
        for i in range(80):
            due = (i + 1) * 100000
            start = max(due, finish)
            finish = start + (250000 if i == 10 else 500)
            rows.append(
                parse(
                    f"V3,1,202,{i},{due},{start},{finish},0,{int(finish > due + 100000)},1".encode(),
                    1,
                    202,
                    rows,
                )
            )
        self.assertEqual(events(rows), ([10], [], []))
        check_predictions(rows, json.loads((ROOT / "v3/tree.json").read_text()))
        rows[0]["warning"] = 1
        with self.assertRaises(ValueError):
            check_predictions(rows, json.loads((ROOT / "v3/tree.json").read_text()))

    def test_reject_stale(self):
        with self.assertRaises(ValueError):
            parse(b"V3,2,200,0,1,2,3,0,0,1", 1, 200, [])

    def test_horizon(self):
        rows = [
            dict(
                warning=i == 0,
                late=i >= 3,
                release_us=i * 100000,
                finish_us=i * 100000 + 90000,
                inference_us=2,
            )
            for i in range(5)
        ]
        self.assertEqual(events(rows), ([3], [0], [309.998]))
