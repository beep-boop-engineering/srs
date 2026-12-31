"""Session logic behind the web UI. Pure functions over Store and the domain."""
from __future__ import annotations

from ..domain import gating
from ..domain.models import Grade, Item, Mode, Tier, auto_grade, utcnow
from ..domain.scheduler import preview_interval, review
from ..storage.store import Store

VERDICTS = {Grade.GOOD: "exact match", Grade.HARD: "close", Grade.AGAIN: "differs"}


def _payload(item: Item) -> dict:
    return {
        "id": item.id,
        "deck": item.deck,
        "tier": int(item.tier),
        "mode": item.mode,
        "prompt": item.prompt,
        "seen": item.state.seen,
        "stability": round(item.state.stability, 2),
    }


def deck_rows(store: Store) -> list[dict]:
    items = store.all()
    now = utcnow()
    by_id = {i.id: i for i in items}
    out: dict[str, dict] = {}
    for item in items:
        row = out.setdefault(
            item.deck,
            {"deck": item.deck, "items": 0, "found": 0, "conc": 0, "due": 0, "solid": 0, "locked": 0},
        )
        row["items"] += 1
        if item.tier is Tier.FOUNDATION:
            row["found"] += 1
            row["solid"] += int(gating.is_solid(item.state))
        else:
            row["conc"] += 1
            row["locked"] += int(not gating.is_unlocked(item, by_id))
        row["due"] += int(item.state.is_due(now))
    return [out[k] for k in sorted(out)]


def stats(store: Store) -> dict:
    items = store.all()
    now = utcnow()
    return {
        "items": len(items),
        "due": sum(1 for i in items if i.state.is_due(now)),
        "foundations": sum(1 for i in items if i.tier is Tier.FOUNDATION),
        "concepts": sum(1 for i in items if i.tier is Tier.CONCEPT),
        "studied": sum(1 for i in items if i.state.seen),
        "reviews": store.review_count(),
    }


def build_queue(store: Store, deck: str | None = None, limit: int = 20, cram: bool = False, unlock_all: bool = False) -> tuple[list[dict], int]:
    items = store.all(deck)
    by_id = {i.id: i for i in items}
    now = utcnow()
    due = [i for i in items if cram or i.state.is_due(now)]
    order = lambda i: (i.state.due or now, i.id)
    foundations = sorted((i for i in due if i.tier is Tier.FOUNDATION), key=order)
    concepts = sorted((i for i in due if i.tier is Tier.CONCEPT), key=order)
    locked = [i for i in concepts if not gating.is_unlocked(i, by_id)]
    ready = concepts if unlock_all else [i for i in concepts if gating.is_unlocked(i, by_id)]
    queue = foundations + ready
    if limit:
        queue = queue[:limit]
    return [_payload(i) for i in queue], len(locked)


def submit(store: Store, item_id: str, response: str, grade: str | None = None) -> dict:
    item = store.get(item_id)
    if item is None:
        raise ValueError(f"no item with id {item_id!r}")
    now = utcnow()
    text = response.strip()
    if grade is None:
        suggestion = auto_grade(text, item.answer)
        if item.mode is Mode.SELF:
            return {
                "done": False,
                "answer": item.answer,
                "verdict": VERDICTS[suggestion],
                "suggestion": suggestion.name.lower(),
                "options": {g.name.lower(): preview_interval(item.state, g, now) for g in Grade},
            }
        chosen = suggestion
    else:
        chosen = Grade[grade.upper()]
    new_state = review(item.state, chosen, now)
    store.save_state(item.id, new_state)
    store.log_review(item.id, chosen, text, item.mode is Mode.AUTO, now.isoformat())
    return {
        "done": True,
        "grade": chosen.name.lower(),
        "answer": item.answer,
        "stability": round(new_state.stability, 2),
        "requeue": chosen is Grade.AGAIN,
    }
