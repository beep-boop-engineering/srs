import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from srs.domain.models import Item, Mode, Tier
from srs.storage.store import Store
from srs.web import service
from srs.web.server import make_server


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "w.db")
        self.store = Store(self.db)
        self.store.upsert(Item(id="d/f", deck="d", tier=Tier.FOUNDATION, prompt="Ohm", answer="V=IR", mode=Mode.AUTO))
        self.store.upsert(Item(id="d/c", deck="d", tier=Tier.CONCEPT, prompt="Why", answer="Because", prereqs=["d/f"]))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_queue_gate(self):
        queue, locked = service.build_queue(self.store)
        self.assertEqual([q["id"] for q in queue], ["d/f"])
        self.assertEqual(locked, 1)

    def test_submit_auto_and_requeue(self):
        res = service.submit(self.store, "d/f", "v = ir")
        self.assertTrue(res["done"])
        self.assertEqual(res["grade"], "good")
        res = service.submit(self.store, "d/f", "nope")
        self.assertEqual(res["grade"], "again")
        self.assertTrue(res["requeue"])

    def test_submit_self_two_phase(self):
        self.store.upsert(Item(id="d/s", deck="d", tier=Tier.FOUNDATION, prompt="P", answer="Alpha beta", mode=Mode.SELF))
        res = service.submit(self.store, "d/s", "alpha beta")
        self.assertFalse(res["done"])
        self.assertEqual(res["verdict"], "exact match")
        self.assertIn("options", res)
        res = service.submit(self.store, "d/s", "alpha beta", "good")
        self.assertTrue(res["done"])
        self.assertEqual(res["grade"], "good")

    def test_deck_rows(self):
        rows = service.deck_rows(self.store)
        self.assertEqual(rows[0]["items"], 2)
        self.assertEqual(rows[0]["locked"], 1)


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "h.db")
        store = Store(self.db)
        store.upsert(Item(id="d/f", deck="d", tier=Tier.FOUNDATION, prompt="Ohm", answer="V=IR", mode=Mode.AUTO))
        store.close()
        self.httpd = make_server(self.db, 0)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def test_index_and_api(self):
        html = urllib.request.urlopen(self.base + "/").read().decode("utf-8")
        self.assertIn("<!doctype html>", html.lower())
        data = json.loads(urllib.request.urlopen(self.base + "/api/queue").read())
        self.assertEqual(data["queue"][0]["id"], "d/f")
        req = urllib.request.Request(
            self.base + "/api/review",
            data=json.dumps({"id": "d/f", "response": "V=IR"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        res = json.loads(urllib.request.urlopen(req).read())
        self.assertEqual(res["grade"], "good")


if __name__ == "__main__":
    unittest.main()
