import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from srs.cli import main


class CramAndDeckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "x.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--db", self.db, *argv])
        return code, out.getvalue()

    def test_cram_ignores_due(self):
        self._run("add", "--deck", "ee", "--tier", "1", "--mode", "auto", "--prompt", "Ohm", "--answer", "V=IR")
        with mock.patch("builtins.input", return_value="V=IR"):
            self._run("study", "--limit", "1")
        code, out = self._run("study")
        self.assertIn("nothing due", out)
        with mock.patch("builtins.input", return_value="V=IR"):
            code, out = self._run("study", "--cram")
        self.assertIn("correct", out)

    def test_decks_lists_counts(self):
        self._run("add", "--deck", "ee", "--tier", "1", "--mode", "auto", "--prompt", "Ohm", "--answer", "V=IR", "--id", "ee/ohm")
        self._run("add", "--deck", "ee", "--tier", "2", "--mode", "self", "--prompt", "Div", "--answer", "x", "--prereq", "ee/ohm")
        code, out = self._run("decks")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"ee\s+2\s+1\s+1\s+2\s+0\s+1")


if __name__ == "__main__":
    unittest.main()
