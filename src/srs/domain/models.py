from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum, StrEnum


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class Tier(IntEnum):
    FOUNDATION = 1
    CONCEPT = 2


class Grade(IntEnum):
    AGAIN = 1
    HARD = 2
    GOOD = 3
    EASY = 4

    @classmethod
    def parse(cls, key: str) -> "Grade":
        table = {"a": cls.AGAIN, "h": cls.HARD, "g": cls.GOOD, "e": cls.EASY}
        char = key.strip().lower()[:1]
        if char not in table:
            raise ValueError(f"use a/h/g/e, got {key!r}")
        return table[char]


class Mode(StrEnum):
    SELF = "self"
    AUTO = "auto"


@dataclass
class State:
    stability: float = 0.0
    difficulty: float = 5.0
    reps: int = 0
    lapses: int = 0
    last_review: datetime | None = None
    due: datetime | None = None
    last_grade: int | None = None

    @property
    def seen(self) -> bool:
        return self.reps > 0

    def is_due(self, now: datetime) -> bool:
        return self.due is None or self.due <= now


@dataclass
class Item:
    id: str
    deck: str
    tier: Tier
    prompt: str
    answer: str
    mode: Mode = Mode.SELF
    prereqs: list[str] = field(default_factory=list)
    state: State = field(default_factory=State)


# --- answer normalisation for auto-grading -------------------------------

_PUNCT = re.compile(r"[^0-9a-z]+")


def normalize(text: str) -> str:
    """Casefold and drop every separator, so 'V = I*R' and 'v=ir' are equal."""
    return _PUNCT.sub("", text.casefold())


def alternatives(answer: str) -> list[str]:
    return [normalize(part) for part in answer.split("|") if part.strip()]


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def auto_grade(response: str, answer: str) -> Grade:
    """Exact after normalising = GOOD, within 20% edits = HARD, else AGAIN."""
    resp = normalize(response)
    best = 1.0
    for alt in alternatives(answer):
        d = _edit_distance(resp, alt)
        if d == 0:
            return Grade.GOOD
        best = min(best, d / max(len(alt), len(resp), 1))
    return Grade.HARD if best <= 0.2 else Grade.AGAIN
