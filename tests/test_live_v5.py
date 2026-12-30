import unittest
from unittest.mock import patch

from live_v5 import FIELDS, draw, verify


def heartbeat(hold):
    rows = []
    for i in range(40):
        due = 1000000 + i * 100000
        missing = 12 <= i <= 17
        armed = i < 14 or (not hold and i >= 21)
        moving = i < 14 or (not hold and i >= 22)
        good = min(3, i - 17) if not armed and i >= 18 else 0
        code = 6 if missing else 5 if good else 7 if i == 21 and not hold else 0
        values = [
            9,
            5,
            i,
            due,
            0 if missing else due,
            due + 500,
            code,
            int(armed),
            int(moving),
            good,
            int(code == 7),
            due if moving and not missing else 2100000,
        ]
        rows.append(dict(zip(FIELDS, values, strict=True)))
    return rows, [9, 5, 14, 2, 2350000, 2350400]


class TestLive(unittest.TestCase):
    def test_hold(self):
        rows, alarm = heartbeat(True)
        self.assertFalse(verify(rows, alarm, True)["resume_us"])
        rows[-1]["moving"] = 1
        with self.assertRaises(ValueError):
            verify(rows, alarm, True)

    def test_rearm(self):
        rows, alarm = heartbeat(False)
        self.assertEqual(verify(rows, alarm, False)["resume_us"], 850100)
        with patch("builtins.print") as output:
            draw("TEST", 0, 5, False, rows[:14], alarm, [])
            self.assertIn("BLOCKED", output.call_args.args[0])
            draw("TEST", 0, 5, False, rows, alarm, [])
            self.assertIn("ACTIVE", output.call_args.args[0])
        with self.assertRaises(ValueError):
            verify(rows, None, False)
