import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from srs import helpkb
from srs.cli import main
from srs.domain.models import Grade, Item, Mode, Tier, utcnow
from srs.domain.scheduler import review
from srs.storage.store import Store


class HelpDocTests(unittest.TestCase):
    def test_doc_and_topics(self):
        doc = helpkb.load_help()
        for topic in ("overview", "commands", "grades-and-modes", "scheduling", "glossary"):
            self.assertIn(topic, helpkb.topics(doc))
        self.assertTrue(helpkb.find_section(doc, "grades").startswith("## Grades"))
        self.assertIsNone(helpkb.find_section(doc, "nope-xyz"))


class HelpCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "h.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--db", self.db, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_help_all_and_alias(self):
        code, out, _ = self._run("help")
        self.assertEqual(code, 0)
        self.assertIn("## Glossary", out)
        code, out, _ = self._run("?")
        self.assertEqual(code, 0)
        self.assertIn("## Commands", out)

    def test_help_topic_and_unknown(self):
        code, out, _ = self._run("help", "scheduling")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("## Scheduling"))
        code, _, err = self._run("help", "nonsense")
        self.assertEqual(code, 1)
        self.assertIn("grades", err)

    def test_explain(self):
        store = Store(self.db)
        store.upsert(Item(id="d/f", deck="d", tier=Tier.FOUNDATION, prompt="p", answer="a", mode=Mode.AUTO))
        store.upsert(Item(id="d/c", deck="d", tier=Tier.CONCEPT, prompt="p2", answer="a2", prereqs=["d/f"]))
        store.save_state("d/f", review(store.get("d/f").state, Grade.GOOD, utcnow()))
        store.close()
        code, out, _ = self._run("explain", "d/f")
        self.assertEqual(code, 0)
        self.assertIn("seen      : 1", out)
        self.assertIn("not solid", out)
        code, out, _ = self._run("explain", "d/c")
        self.assertIn("locked by d/f", out)
        code, _, err = self._run("explain", "nope")
        self.assertEqual(code, 1)
        self.assertIn("no item", err)


if __name__ == "__main__":
    unittest.main()
