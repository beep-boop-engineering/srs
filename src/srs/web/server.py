"""Local web UI server. Stdlib only, binds to 127.0.0.1."""
from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..storage.store import Store, close_all
from . import service

_INDEX = Path(__file__).with_name("index.html")


class Handler(BaseHTTPRequestHandler):
    server_version = "srs-web"

    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path in ("/", "/index.html"):
            self._send(200, _INDEX.read_bytes(), "text/html; charset=utf-8")
            return
        try:
            store = Store(self.server.db)
            if url.path == "/api/overview":
                self._json({"decks": service.deck_rows(store), "stats": service.stats(store)})
            elif url.path == "/api/queue":
                queue, locked = service.build_queue(
                    store,
                    deck=q.get("deck") or None,
                    limit=int(q.get("limit", "20")),
                    cram=q.get("cram") == "1",
                    unlock_all=q.get("unlock") == "1",
                )
                self._json({"queue": queue, "locked": locked})
            elif url.path == "/api/deck/items":
                self._json({"items": service.deck_items(store, q.get("deck") or "")})
            else:
                self._json({"error": "not found"}, 404)
        except Exception as exc:
            self._json({"error": str(exc)}, 400)
        finally:
            close_all()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        known = ("/api/review", "/api/deck/create", "/api/deck/delete", "/api/item/save", "/api/item/delete")
        if path not in known:
            self._json({"error": "not found"}, 404)
            return
        ctype = self.headers.get("Content-Type", "").lower()
        if not ctype.startswith("application/json"):
            self._json({"error": "unsupported content type"}, 415)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(size) or b"{}")
            store = Store(self.server.db)
            if path == "/api/review":
                self._json(service.submit(store, str(body.get("id") or ""), str(body.get("response") or ""), body.get("grade")))
            elif path == "/api/deck/create":
                self._json(service.create_deck(store, str(body.get("name") or "")))
            elif path == "/api/deck/delete":
                self._json(service.delete_deck(store, str(body.get("deck") or "")))
            elif path == "/api/item/save":
                self._json(service.save_item(store, body))
            elif path == "/api/item/delete":
                self._json(service.delete_item(store, str(body.get("id") or "")))
        except Exception as exc:
            self._json({"error": str(exc)}, 400)
        finally:
            close_all()


def make_server(db: str | None, port: int = 8765) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.db = db
    return httpd


def serve(db: str | None, port: int = 8765, open_browser: bool = True) -> int:
    httpd = make_server(db, port)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"srs web listening on {url} — Ctrl+C to stop")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
        close_all()
    return 0
