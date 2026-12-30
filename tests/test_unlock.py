import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from srs.cli import main
from srs.domain import gating
from srs.domain.models import Grade, State


class FastTrackTests(unittest.TestCase):
    def test_four_passes_make_solid(self):
        self.assertTrue(gating.is_solid(State(stability=3.0, reps=4, last_grade=int(Grade.GOOD))))
        self.assertFalse(gating.is_solid(State(stability=3.0, reps=3, last_grade=int(Grade.GOOD))))
        self.assertFalse(gating.is_solid(State(stability=30.0, reps=4, last_grade=int(Grade.AGAIN))))


class UnlockAllTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "u.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--db", self.db, *argv])
        return code, out.getvalue()

    def test_unlock_all_queues_locked_concept(self):
        self._run("add", "--deck", "ee", "--tier", "2", "--mode", "auto",
                  "--prompt", "Div", "--answer", "x", "--prereq", "ghost")
        code, out = self._run("study")
        self.assertIn("locked", out)
        with mock.patch("builtins.input", return_value="x"):
            code, out = self._run("study", "--unlock-all")
        self.assertIn("correct", out)


if __name__ == "__main__":
    unittest.main()
