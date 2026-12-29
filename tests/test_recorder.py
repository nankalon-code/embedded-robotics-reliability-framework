import unittest

from record import demo, read_trace


class Recorder(unittest.TestCase):
    def test_demo(self):
        rows = read_trace(demo())
        self.assertEqual([r[0] for r in rows if r[-1]], [54])

    def test_missing(self):
        with self.assertRaises(ValueError):
            read_trace(list(demo())[1:])

    def test_truncated(self):
        with self.assertRaises(ValueError):
            read_trace(list(demo())[:-1])

    def test_exact_deadline(self):
        rows = list(demo())
        rows[0] = (0, 100000, 100000, 200000, 240000)
        self.assertEqual(read_trace(rows)[0][-1], 0)


class Workloads(unittest.TestCase):
    def test_scenarios(self):
        from workloads import simulate

        for seed in range(20):
            for name in ("baseline", "busy", "overload", "stall"):
                rows = read_trace(simulate(name, seed))
                self.assertEqual(rows, read_trace(simulate(name, seed)))
                misses = sum(row[-1] for row in rows)
                self.assertEqual(misses > 0, name in ("overload", "stall"))
                if name == "stall":
                    self.assertIn(misses, (4, 5))
                    self.assertEqual(
                        [r[0] for r in rows if r[-1]], list(range(50, 50 + misses))
                    )
