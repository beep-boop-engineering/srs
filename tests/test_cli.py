import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from srs.cli import build_parser, main


class CliSmokeTests(unittest.TestCase):
    """Guards against import breakage and exercises the real argparse wiring."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "cli.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--db", self.db, *argv])
        return code, buf.getvalue()

    def test_parser_builds(self):
        self.assertIsNotNone(build_parser())

    def test_add_list_stats(self):
        code, out = self._run("add", "--tier", "1", "--prompt", "p", "--answer", "a", "--mode", "auto")
        self.assertEqual(code, 0)
        self.assertIn("added", out)

        code, out = self._run("list")
        self.assertEqual(code, 0)
        self.assertIn("new", out)

        code, out = self._run("stats")
        self.assertEqual(code, 0)
        self.assertIn("foundations : 0/1 solid", out)

    def test_foundation_rejects_prereq(self):
        code, _ = self._run("add", "--tier", "1", "--prompt", "p", "--answer", "a", "--prereq", "x")
        self.assertEqual(code, 1)

    def test_study_auto_correct(self):
        self._run("add", "--tier", "1", "--prompt", "Ohm", "--answer", "V=IR", "--mode", "auto")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with mock.patch("builtins.input", return_value="V = I*R"):
                code = main(["--db", self.db, "study", "--limit", "1"])
        self.assertEqual(code, 0)
        self.assertIn("correct", buf.getvalue())

    def test_blank_attempt_is_refused(self):
        self._run("add", "--tier", "1", "--prompt", "Ohm", "--answer", "V=IR", "--mode", "auto")
        answers = iter(["", "V=IR"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with mock.patch("builtins.input", side_effect=lambda _: next(answers)):
                code = main(["--db", self.db, "study", "--limit", "1"])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("type your answer", out)
        self.assertIn("correct", out)


if __name__ == "__main__":
    unittest.main()
