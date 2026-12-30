import sqlite3
import unittest

from train_v3 import DATA, database, examples, features


class Training(unittest.TestCase):
    def test_sustained_change(self):
        self.assertEqual(features(1000, 88000, 88000), (88000, 0, 88000))
        self.assertEqual(features(75000, 82000, 90000), (90000, 7000, 111000))

    def test_no_future_features(self):
        def row(i, elapsed):
            return [0, 0, 0, 0, 0, 0, i, i * 100000, 0, i * 100000 + elapsed]

        rows = [row(i, 500) for i in range(6)]
        original = list(examples(rows))
        rows[5] = row(5, 100001)
        changed = list(examples(rows))
        self.assertEqual(len(original), 1)
        self.assertEqual(original[0][:-1], changed[0][:-1])
        self.assertNotEqual(original[0][-1], changed[0][-1])

    def test_measured_database(self):
        db = sqlite3.connect(":memory:")
        try:
            database(DATA, db)
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 37200
            )
            counts = db.execute(
                "SELECT split,count(*),sum(target) FROM windows JOIN runs USING(trial) GROUP BY split ORDER BY split"
            ).fetchall()
            self.assertEqual(
                counts,
                [("test", 12872, 42), ("train", 17713, 48), ("validation", 5899, 18)],
            )
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE runs SET split='train' WHERE boot=5")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "UPDATE samples SET missed=1-missed WHERE trial=0 AND cycle=1"
                )
        finally:
            db.close()
