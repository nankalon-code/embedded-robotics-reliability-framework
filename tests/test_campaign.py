import unittest

from campaign import plan


class PlanTests(unittest.TestCase):
    def test_split_isolation(self):
        rows = list(plan())
        self.assertEqual(rows, list(plan()))
        self.assertNotEqual(rows, list(plan(100)))
        self.assertEqual(len(rows), 102)
        self.assertEqual(sum(r[4] for r in rows), 37200)
        for boot in range(1, 7):
            group = [r for r in rows if r[0] == boot]
            self.assertEqual(len({r[1] for r in group}), 1)
            self.assertEqual(sum(r[3] == "clean" for r in group), 1)
        held = [r for r in rows if r[3] == "cpu_plus_wait"]
        self.assertEqual(len(held), 6)
        self.assertTrue(all(r[1] == "test" for r in held))

    def test_recovery_margin(self):
        for _, _, _, _, cycles, onset, duration, wait, cpu, heap in plan():
            self.assertGreaterEqual(cycles - onset - duration, 30)
            self.assertLessEqual(wait, 430)
            self.assertLessEqual(cpu, 35)
            self.assertLessEqual(heap, 32)
