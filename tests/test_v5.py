import unittest
from v5 import Receiver, compare


class TestReceiver(unittest.TestCase):
    def test_expiry(self):
        r = Receiver(10)
        self.assertFalse(r.receive(1, 1))
        r.arm(2, True)
        self.assertFalse(r.receive(3, 2))
        self.assertTrue(r.receive(6, 4))
        self.assertFalse(r.receive(7, 4))
        self.assertFalse(r.receive(7, 8))
        r.tick(14)
        self.assertFalse(r.moving)
        self.assertFalse(r.receive(15, 15))

    def test_trip(self):
        r = Receiver(10)
        r.arm(0, True)
        r.receive(1, 1)
        r.tick(2, True)
        self.assertFalse(r.moving)
        self.assertFalse(r.arm(3, False))
        self.assertTrue(r.arm(4, True))
        self.assertFalse(r.receive(5, 3))
        self.assertFalse(r.receive(16, 6))
        self.assertTrue(r.receive(17, 17))

    def test_cutoff(self):
        rows = [
            dict(release_us=1, finish_us=2, late=0, detected_us=0),
            dict(release_us=100001, finish_us=300001, late=1, detected_us=200401),
        ]
        self.assertEqual(compare(rows, 250000, False), 50000)
        self.assertEqual(compare(rows, 250000, True), 400)
