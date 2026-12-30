import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import yaml

from srs.domain import gating
from srs.domain.models import Grade, Item, Mode, State, Tier, auto_grade, utcnow
from srs.domain.scheduler import interval_days, review, retrievability
from srs.ingest.loader import load_file
from srs.storage.store import Store


class SchedulerTests(unittest.TestCase):
    def test_interval_hits_target_retention(self):
        self.assertAlmostEqual(retrievability(10.0, interval_days(10.0)), 0.9, places=2)

    def test_interval_grows_after_success(self):
        now = utcnow()
        first = review(State(), Grade.GOOD, now)
        self.assertAlmostEqual((first.due - now).days, 3, delta=1)
        later = now + timedelta(days=(first.due - now).days)
        second = review(first, Grade.GOOD, later)
        self.assertGreater(second.stability, first.stability * 2)

    def test_lapse_returns_quickly(self):
        now = utcnow()
        state = review(State(), Grade.GOOD, now)
        later = now + timedelta(days=3)
        lapsed = review(state, Grade.AGAIN, later)
        self.assertLess(lapsed.due - later, timedelta(hours=1))
        self.assertEqual(lapsed.lapses, 1)
        self.assertLess(lapsed.stability, state.stability)

    def test_hard_earns_less_than_easy(self):
        now = utcnow()
        base = review(State(), Grade.GOOD, now)
        probe = now + timedelta(days=3)
        hard = review(base, Grade.HARD, probe)
        easy = review(base, Grade.EASY, probe)
        self.assertLess(hard.stability, easy.stability)


class AutoGradeTests(unittest.TestCase):
    def test_exact_after_normalising(self):
        self.assertIs(auto_grade("  v = i * r ", "V=IR | V = I*R"), Grade.GOOD)

    def test_alternative_accepted(self):
        self.assertIs(auto_grade("mho", "siemens (S) | S | mho"), Grade.GOOD)

    def test_near_miss_is_hard(self):
        self.assertIs(auto_grade("siemenz", "siemens"), Grade.HARD)

    def test_wrong_is_again(self):
        self.assertIs(auto_grade("capacitance", "siemens"), Grade.AGAIN)
        self.assertIs(auto_grade("", "siemens"), Grade.AGAIN)


class GatingTests(unittest.TestCase):
    def _solid(self):
        return Item(
            id="a",
            deck="d",
            tier=Tier.FOUNDATION,
            prompt="p",
            answer="a",
            state=State(stability=30.0, reps=4, last_grade=int(Grade.GOOD)),
        )

    def test_new_foundation_is_not_solid(self):
        self.assertFalse(gating.is_solid(State()))

    def test_fresh_foundation_is_not_solid(self):
        fresh = State(stability=3.0, reps=1, last_grade=int(Grade.GOOD))
        self.assertFalse(gating.is_solid(fresh))

    def test_concept_locked_until_prereqs_solid(self):
        foundation = self._solid()
        concept = Item(id="c", deck="d", tier=Tier.CONCEPT, prompt="p", answer="a", prereqs=["a"])
        by_id = {"a": foundation, "c": concept}
        self.assertTrue(gating.is_unlocked(concept, by_id))
        shaky = Item(
            id="a",
            deck="d",
            tier=Tier.FOUNDATION,
            prompt="p",
            answer="a",
            state=State(stability=30.0, reps=1, last_grade=int(Grade.GOOD)),
        )
        by_id["a"] = shaky
        self.assertFalse(gating.is_unlocked(concept, by_id))

    def test_missing_prereq_blocks(self):
        concept = Item(id="c", deck="d", tier=Tier.CONCEPT, prompt="p", answer="a", prereqs=["ghost"])
        self.assertFalse(gating.is_unlocked(concept, {"c": concept}))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.store.conn.close()
        self.tmp.cleanup()

    def test_roundtrip_and_state_preserved(self):
        item = Item(id="d/x", deck="d", tier=Tier.FOUNDATION, prompt="p", answer="a", mode=Mode.AUTO)
        self.store.upsert(item)
        loaded = self.store.get("d/x")
        self.assertEqual(loaded.mode, Mode.AUTO)
        state = review(loaded.state, Grade.GOOD, utcnow())
        self.store.save_state(item.id, state)
        self.store.upsert(Item(id="d/x", deck="d", tier=Tier.FOUNDATION, prompt="p2", answer="a2"))
        again = self.store.get("d/x")
        self.assertEqual(again.prompt, "p2")
        self.assertEqual(again.state.reps, 1)
        self.assertAlmostEqual(again.state.stability, state.stability)

    def test_prereqs_replace_on_upsert(self):
        self.store.upsert(Item(id="d/c", deck="d", tier=Tier.CONCEPT, prompt="p", answer="a", prereqs=["d/a", "d/b"]))
        self.store.upsert(Item(id="d/c", deck="d", tier=Tier.CONCEPT, prompt="p", answer="a", prereqs=["d/a"]))
        self.assertEqual(self.store.get("d/c").prereqs, ["d/a"])


class LoaderTests(unittest.TestCase):
    def test_yaml_and_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "d.yaml"
            deck.write_text(
                yaml.safe_dump(
                    {
                        "deck": "d",
                        "items": [
                            {"id": "d/a", "tier": 1, "mode": "auto", "prompt": "p", "answer": "a"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(load_file(deck)[0].id, "d/a")

            note = Path(tmp) / "n.md"
            note.write_text("---\ndeck: d\ntier: 1\nmode: auto\nprompt: p2\n---\nbody answer\n", encoding="utf-8")
            item = load_file(note)[0]
            self.assertEqual(item.answer, "body answer")
            self.assertTrue(item.id.startswith("d/"))

    def test_foundation_with_prereq_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "bad.md"
            note.write_text("---\ndeck: d\ntier: 1\nprompt: p\nprereqs: [x]\n---\na\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_file(note)


if __name__ == "__main__":
    unittest.main()
