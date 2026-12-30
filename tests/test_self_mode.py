import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from srs.cli import main

ANSWER = "The algebraic sum of all voltages around any closed loop is zero."


class SelfModeCompareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "s.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _seed(self):
        with contextlib.redirect_stdout(io.StringIO()):
            main(["--db", self.db, "add", "--deck", "ee", "--tier", "1", "--mode", "self",
                  "--prompt", "KVL", "--answer", ANSWER])

    def test_enter_accepts_exact_match(self):
        self._seed()
        inputs = iter([ANSWER, ""])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with mock.patch("builtins.input", side_effect=lambda _: next(inputs)):
                code = main(["--db", self.db, "study", "--limit", "1"])
        text = out.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("exact match", text)
        self.assertIn("Enter accepts good", text)
        self.assertIn("good 1", text)

    def test_enter_on_wrong_text_grades_again(self):
        self._seed()
        inputs = iter(["not a clue", "", "not a clue", "", "not a clue", ""])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with mock.patch("builtins.input", side_effect=lambda _: next(inputs)):
                code = main(["--db", self.db, "study", "--limit", "1"])
        text = out.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("differs", text)
        self.assertIn("Enter accepts again", text)
        self.assertIn("again 3", text)


if __name__ == "__main__":
    unittest.main()
