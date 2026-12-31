import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from srs.domain.models import Item, Tier
from srs.storage.store import Store
from srs.web import service
from srs.web.server import make_server


class ManageServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "m.db")
        self.store = Store(self.db)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_create_deck_and_empty_row(self):
        service.create_deck(self.store, "cdl air brakes")
        rows = service.deck_rows(self.store)
        self.assertEqual(rows[0]["deck"], "cdl air brakes")
        self.assertEqual(rows[0]["items"], 0)

    def test_save_edit_delete_item(self):
        service.create_deck(self.store, "d")
        res = service.save_item(self.store, {"deck": "d", "prompt": "Ohm's law", "answer": "V=IR", "tier": 1, "mode": "auto"})
        item_id = res["id"]
        self.assertTrue(item_id.startswith("d/"))
        res = service.save_item(self.store, {"id": item_id, "prompt": "Ohm law", "answer": "V=IR", "tier": 1, "mode": "auto"})
        self.assertEqual(res["id"], item_id)
        self.assertEqual(self.store.get(item_id).prompt, "Ohm law")
        self.assertEqual(len(service.deck_items(self.store, "d")), 1)
        service.delete_item(self.store, item_id)
        self.assertEqual(len(service.deck_items(self.store, "d")), 0)
        self.assertIsNone(self.store.get(item_id))

    def test_validation(self):
        with self.assertRaises(ValueError):
            service.create_deck(self.store, "  ")
        with self.assertRaises(ValueError):
            service.create_deck(self.store, "a/b")
        with self.assertRaises(ValueError):
            service.save_item(self.store, {"deck": "d", "prompt": "p", "answer": "a", "tier": 1, "prereqs": ["x"]})
        with self.assertRaises(ValueError):
            service.save_item(self.store, {"deck": "d", "prompt": "p", "answer": "a", "tier": 2, "prereqs": ["missing/id"]})

    def test_delete_deck_removes_prereq_edges(self):
        self.store.upsert(Item(id="a/f", deck="a", tier=Tier.FOUNDATION, prompt="p", answer="x"))
        self.store.upsert(Item(id="b/c", deck="b", tier=Tier.CONCEPT, prompt="p", answer="x", prereqs=["a/f"]))
        service.delete_deck(self.store, "a")
        self.assertIsNone(self.store.get("a/f"))
        self.assertEqual(self.store.get("b/c").prereqs, [])
        self.assertEqual(service.deck_items(self.store, "b")[0]["locked_by"], [])


class ManageHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "mh.db")
        Store(self.db).close()
        self.httpd = make_server(self.db, 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req).read())

    def test_crud_roundtrip(self):
        self.assertTrue(self.post("/api/deck/create", {"name": "deck one"})["ok"])
        res = self.post("/api/item/save", {"deck": "deck one", "prompt": "Q", "answer": "A", "tier": 1, "mode": "auto"})
        item_id = res["id"]
        items = json.loads(urllib.request.urlopen(self.base + "/api/deck/items?deck=deck%20one").read())["items"]
        self.assertEqual(items[0]["id"], item_id)
        self.assertTrue(self.post("/api/item/delete", {"id": item_id})["ok"])
        self.assertTrue(self.post("/api/deck/delete", {"deck": "deck one"})["ok"])

    def test_post_requires_json(self):
        req = urllib.request.Request(self.base + "/api/deck/create", data=b'{"name":"x"}')
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 415)
        ctx.exception.close()


if __name__ == "__main__":
    unittest.main()
