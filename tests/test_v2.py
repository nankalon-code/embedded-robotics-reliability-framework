import unittest
from pathlib import Path

from collect_v2 import TRIALS, check_boundary, decode
from export_plan import render


class Protocol(unittest.TestCase):
    def test_firmware_table(self):
        self.assertEqual(
            render(),
            (
                Path(__file__).resolve().parents[1] / "firmware/src/trials.inc"
            ).read_text(),
        )

    def test_all_scheduled_cycles(self):
        count = 0
        for idx, trial in enumerate(TRIALS):
            _, _, _, name, n, onset, length, wait, cpu, kib = trial
            end = 0
            prev = None
            for i in range(n):
                active = onset <= i < onset + length
                w = wait if active else 0
                if active and name == "ramp":
                    w = int(wait * (i - onset) / (length - 1))
                due = (i + 1) * 100000
                start = max(due, end)
                busy = cpu * 1000 if active else 0
                end = start + w * 1000 + busy + 400
                line = f"V2,7,{idx},{i},{due},{start},{end},90000,50000,30000,{kib * 1024 if active else 0},{w},{busy},{i},0,0".encode()
                prev = decode(line, 7, idx, i, prev)
                count += 1
        self.assertEqual(count, 37200)

    def test_invalid(self):
        for raw in [
            b"ERROR allocation",
            b"",
            b"V2,7,0,0,1,2,3,100,10,50,0,10,0,2,1,0",
            b"V2,8,0,0,1,2,3,100,10,50,0,0,0,2,1,0",
        ]:
            with self.assertRaises(ValueError):
                decode(raw, 7, 0, 0, None)

    def test_queue_and_trial_boundaries(self):
        check_boundary(1, 108, 314132393, 314202379)
        check_boundary(0, 0, 123, 314202379)
        with self.assertRaises(ValueError):
            check_boundary(1, 0, 314132393, 314202379)

    def test_overlap_rejected(self):
        first = decode(
            b"V2,7,0,0,100000,100001,220000,90000,70000,60000,0,0,0,20,1,0",
            7,
            0,
            0,
            None,
        )
        with self.assertRaises(ValueError):
            decode(
                b"V2,7,0,1,200000,219999,221000,90000,70000,60000,0,0,0,21,2,0",
                7,
                0,
                1,
                first,
            )
