from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from ..domain.models import Grade, Item, Mode, State, Tier, iso, parse_dt, utcnow

MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE items (
            id          TEXT PRIMARY KEY,
            deck        TEXT NOT NULL,
            tier        INTEGER NOT NULL CHECK (tier IN (1, 2)),
            prompt      TEXT NOT NULL,
            answer      TEXT NOT NULL,
            answer_mode TEXT NOT NULL DEFAULT 'self',
            stability   REAL NOT NULL DEFAULT 0,
            difficulty  REAL NOT NULL DEFAULT 5,
            reps        INTEGER NOT NULL DEFAULT 0,
            lapses      INTEGER NOT NULL DEFAULT 0,
            last_review TEXT,
            due         TEXT,
            last_grade  INTEGER
        );
        CREATE INDEX idx_items_deck ON items(deck);
        CREATE INDEX idx_items_due ON items(due);
        CREATE TABLE prereqs (
            item_id   TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            prereq_id TEXT NOT NULL,
            PRIMARY KEY (item_id, prereq_id)
        );
        CREATE TABLE reviews (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id   TEXT NOT NULL,
            ts        TEXT NOT NULL,
            grade     INTEGER NOT NULL,
            response  TEXT,
            auto      INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX idx_reviews_item ON reviews(item_id);
        """,
    ),
    (
        2,
        """
        CREATE TABLE decks (
            name    TEXT PRIMARY KEY,
            created TEXT NOT NULL
        );
        """,
    ),
]


def default_db_path() -> Path:
    home = os.environ.get("SRS_HOME")
    base = Path(home) if home else Path.home() / ".srs"
    return base / "srs.db"


class Store:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()
        _OPEN.append(self)

    # --- schema ---------------------------------------------------------

    def _migrate(self) -> None:
        self.conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        row = self.conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        current = int(row["value"]) if row else 0
        for version, script in MIGRATIONS:
            if version <= current:
                continue
            self.conn.executescript(script)
            self.conn.execute(
                "INSERT INTO meta (key, value) VALUES ('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(version),),
            )
            self.conn.commit()
            current = version

    def close(self) -> None:
        if self in _OPEN:
            _OPEN.remove(self)
        self.conn.close()

    @property
    def version(self) -> int:
        row = self.conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        return int(row["value"]) if row else 0

    # --- items ----------------------------------------------------------

    def upsert(self, item: Item) -> None:
        """Content is replaced; scheduling state is never reset by a re-import."""
        self.conn.execute(
            "INSERT INTO items (id, deck, tier, prompt, answer, answer_mode) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET deck = excluded.deck, tier = excluded.tier, "
            "prompt = excluded.prompt, answer = excluded.answer, answer_mode = excluded.answer_mode",
            (item.id, item.deck, int(item.tier), item.prompt, item.answer, str(item.mode)),
        )
        self.conn.execute("DELETE FROM prereqs WHERE item_id = ?", (item.id,))
        self.conn.executemany(
            "INSERT OR IGNORE INTO prereqs (item_id, prereq_id) VALUES (?, ?)",
            [(item.id, p) for p in item.prereqs],
        )
        self.conn.commit()

    def _to_item(self, row: sqlite3.Row, prereqs: list[str]) -> Item:
        state = State(
            stability=row["stability"],
            difficulty=row["difficulty"],
            reps=row["reps"],
            lapses=row["lapses"],
            last_review=parse_dt(row["last_review"]),
            due=parse_dt(row["due"]),
            last_grade=row["last_grade"],
        )
        return Item(
            id=row["id"],
            deck=row["deck"],
            tier=Tier(row["tier"]),
            prompt=row["prompt"],
            answer=row["answer"],
            mode=Mode(row["answer_mode"]),
            prereqs=prereqs,
            state=state,
        )

    def all(self, deck: str | None = None) -> list[Item]:
        sql = "SELECT * FROM items"
        params: tuple = ()
        if deck:
            sql += " WHERE deck = ?"
            params = (deck,)
        rows = self.conn.execute(sql + " ORDER BY id", params).fetchall()
        mapping: dict[str, list[str]] = {}
        for pr in self.conn.execute("SELECT item_id, prereq_id FROM prereqs ORDER BY prereq_id").fetchall():
            mapping.setdefault(pr["item_id"], []).append(pr["prereq_id"])
        return [self._to_item(row, mapping.get(row["id"], [])) for row in rows]

    def get(self, item_id: str) -> Item | None:
        row = self.conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return None
        prereqs = [
            r["prereq_id"]
            for r in self.conn.execute(
                "SELECT prereq_id FROM prereqs WHERE item_id = ? ORDER BY prereq_id", (item_id,)
            ).fetchall()
        ]
        return self._to_item(row, prereqs)

    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0])

    # --- decks ----------------------------------------------------------

    def create_deck(self, name: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO decks (name, created) VALUES (?, ?)", (name, iso(utcnow())))
        self.conn.commit()

    def deck_names(self) -> list[str]:
        rows = self.conn.execute("SELECT name FROM decks ORDER BY name").fetchall()
        return [r["name"] for r in rows]

    def delete_item(self, item_id: str) -> bool:
        if self.conn.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone() is None:
            return False
        self.conn.execute("DELETE FROM reviews WHERE item_id = ?", (item_id,))
        self.conn.execute("DELETE FROM prereqs WHERE item_id = ? OR prereq_id = ?", (item_id, item_id))
        self.conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        self.conn.commit()
        return True

    def delete_deck(self, deck: str) -> int:
        ids = [r["id"] for r in self.conn.execute("SELECT id FROM items WHERE deck = ?", (deck,)).fetchall()]
        for item_id in ids:
            self.conn.execute("DELETE FROM reviews WHERE item_id = ?", (item_id,))
            self.conn.execute("DELETE FROM prereqs WHERE item_id = ? OR prereq_id = ?", (item_id, item_id))
        self.conn.execute("DELETE FROM items WHERE deck = ?", (deck,))
        self.conn.execute("DELETE FROM decks WHERE name = ?", (deck,))
        self.conn.commit()
        return len(ids)

    # --- reviews --------------------------------------------------------

    def save_state(self, item_id: str, state: State) -> None:
        self.conn.execute(
            "UPDATE items SET stability = ?, difficulty = ?, reps = ?, lapses = ?, last_review = ?, due = ?, "
            "last_grade = ? WHERE id = ?",
            (
                state.stability,
                state.difficulty,
                state.reps,
                state.lapses,
                iso(state.last_review),
                iso(state.due),
                state.last_grade,
                item_id,
            ),
        )
        self.conn.commit()

    def log_review(self, item_id: str, grade: Grade, response: str, auto: bool, ts: str) -> None:
        self.conn.execute(
            "INSERT INTO reviews (item_id, ts, grade, response, auto) VALUES (?, ?, ?, ?, ?)",
            (item_id, ts, int(grade), response, int(auto)),
        )
        self.conn.commit()

    def retention(self, deck: str | None = None) -> float | None:
        sql = (
            "SELECT AVG(CASE WHEN r.grade >= 3 THEN 1.0 ELSE 0.0 END) "
            "FROM reviews r JOIN items i ON i.id = r.item_id"
        )
        params: tuple = ()
        if deck:
            sql += " WHERE i.deck = ?"
            params = (deck,)
        value = self.conn.execute(sql, params).fetchone()[0]
        return None if value is None else float(value)

    def review_count(self, deck: str | None = None) -> int:
        sql = "SELECT COUNT(*) FROM reviews r JOIN items i ON i.id = r.item_id"
        params: tuple = ()
        if deck:
            sql += " WHERE i.deck = ?"
            params = (deck,)
        return int(self.conn.execute(sql, params).fetchone()[0])


_OPEN: list["Store"] = []


def close_all() -> None:
    """Close every connection opened in this process. Windows keeps file locks otherwise."""
    while _OPEN:
        _OPEN.pop().close()
