import json
import tempfile
import unittest
from pathlib import Path

from bench_v6 import report
from timeout_v6 import first_cutoff

ROOT = Path(__file__).resolve().parents[1]


class BootAudit(unittest.TestCase):
    def test_invalid_packets_do_not_refresh(self):
        path = ROOT / "v5-session/01.raw"
        previous = int(path.read_text().splitlines()[11].split(",")[-1])
        self.assertEqual(first_cutoff(path, 200000), previous + 200000)
        self.assertIsNone(first_cutoff(path, 205000))

    def test_five_restarts_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for boots in ([1, 2, 3, 4], [1, 2, 3, 4, 4], [0, 1, 2, 3, 4]):
                meta = dict(initial=0, records=[dict(boot=b, reset=3) for b in boots])
                (path / "boots.json").write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, "distinct restarts"):
                    report(path)

    def test_wrong_reset_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            meta = dict(initial=0, records=[dict(boot=b, reset=1) for b in range(1, 6)])
            (path / "boots.json").write_text(json.dumps(meta))
            from unittest.mock import patch

            with patch("bench_v6.validate", return_value=({"boot": 1}, [])):
                with self.assertRaisesRegex(ValueError, "metadata"):
                    report(path)

    def test_recorded_campaign(self):
        result = report(ROOT / "v6-boots")
        self.assertEqual(result + "\n", (ROOT / "v6-results.txt").read_text())
