import unittest

from live_v4 import validate


class TestGate(unittest.TestCase):
    def test_recovery(self):
        rows = []
        for i in range(4):
            due = 100000 * (i + 1)
            end = due + (110000 if i == 0 else 20000)
            start = max(due, rows[-1]["finish_us"] if i else due)
            flags = "1,1,200050,1,1,0" if not i else f"0,1,0,0,{int(i < 3)},{i}"
            line = f"V4,1,200,{i},{due},{start},{end},0,{flags}".encode()
            trip = None if i else [1, 200, 0, 200000, 200050]
            rows.append(validate(line, 1, 200, rows, trip))
        self.assertEqual([r["closed"] for r in rows], [1, 1, 1, 0])

    def test_missing_trip(self):
        with self.assertRaisesRegex(ValueError, "trip"):
            validate(
                b"V4,1,200,0,100000,100000,210000,0,1,1,200050,1,1,0", 1, 200, [], None
            )

    def test_early_reopen(self):
        with self.assertRaisesRegex(ValueError, "Gate"):
            validate(
                b"V4,1,200,0,100000,100000,210000,0,1,1,210000,0,0,0", 1, 200, [], None
            )
