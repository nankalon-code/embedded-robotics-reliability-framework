import unittest

from benchmark import Run, rule, score
from device_lab import parse


def run_with_late_cycles(indices):
    times = [
        (i * 100000, i * 100000 + (110000 if i in indices else 1000)) for i in range(14)
    ]
    return Run("test", 0, times, [i in indices for i in range(14)])


class ForecastTests(unittest.TestCase):
    def test_future_cannot_change_features(self):
        normal = next(run_with_late_cycles([]).examples())
        fault = next(run_with_late_cycles([5]).examples())
        self.assertEqual(normal[:2], fault[:2])
        self.assertNotEqual(normal[2], fault[2])

    def test_no_duplicate_credit(self):
        run = run_with_late_cycles([5, 6, 7])
        self.assertEqual(run.onsets(), [5])
        hits, total, _, lead = score([run], rule(0, 0))
        self.assertEqual((hits, total, lead), (1, 1, 399.0))

    def test_late_job_cannot_predict_itself(self):
        self.assertEqual(
            score([run_with_late_cycles([6])], rule(0, 90)), (0, 1, 0, None)
        )

    def test_false_alert_cooldown(self):
        self.assertEqual(score([run_with_late_cycles([])], rule(0, 0)), (0, 0, 3, None))

    def test_bad_capture_rejected(self):
        with self.assertRaises(ValueError):
            parse(b"LAB1,a,0,0,1,10,100,0\n", "b")
