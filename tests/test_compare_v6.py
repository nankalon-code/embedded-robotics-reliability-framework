import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from compare_v6 import compare, validate

ROOT = Path(__file__).resolve().parents[1]


class Comparison(unittest.TestCase):
    def test_pair(self):
        with redirect_stdout(io.StringIO()) as out:
            compare(ROOT / "v5-session", ROOT / "v6-repeat")
        self.assertIn("Same boot ID", out.getvalue())
        self.assertIn("497/500", out.getvalue())

    def test_reuse(self):
        with (
            redirect_stdout(io.StringIO()),
            self.assertRaisesRegex(ValueError, "Reused"),
        ):
            compare(ROOT / "v5-session", ROOT / "v5-session")

    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / "capture"
            shutil.copytree(ROOT / "v6-repeat", copy)
            (copy / "01.raw").write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "Changed recording"):
                validate(copy)
            (copy / "01.raw").unlink()
            with self.assertRaisesRegex(ValueError, "nine raw"):
                validate(copy)
