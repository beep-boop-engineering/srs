"""Authoring formats: one YAML deck per file, or one markdown note per item."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from ..domain.models import Item, Mode, Tier

NOTES = {".md", ".markdown"}
DECKS = {".yaml", ".yml"}


def slug(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", "-", text.casefold()).strip("-")[:48] or "item"


def _split_front_matter(text: str) -> tuple[dict, str]:
    if text.lstrip().startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return (yaml.safe_load(parts[1]) or {}), parts[2].strip()
    return {}, text.strip()


def _build(deck: str, raw: dict, source: Path) -> Item:
    prompt = str(raw.get("prompt") or "").strip()
    answer = str(raw.get("answer") or "").strip()
    if not prompt or not answer:
        raise ValueError(f"{source}: every item needs 'prompt' and 'answer'")
    tier = Tier(int(raw.get("tier", 1)))
    mode = Mode(str(raw.get("mode", "self")).lower())
    prereqs = [str(p) for p in (raw.get("prereqs") or [])]
    if tier is Tier.FOUNDATION and prereqs:
        raise ValueError(f"{source}: foundation items cannot have prereqs ({prompt[:40]!r})")
    item_id = str(raw.get("id") or f"{deck}/{slug(prompt)}")
    return Item(id=item_id, deck=deck, tier=tier, prompt=prompt, answer=answer, mode=mode, prereqs=prereqs)


def load_file(path: Path, default_deck: str | None = None) -> list[Item]:
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix in DECKS:
        data = yaml.safe_load(text) or {}
        deck = str(data.get("deck") or default_deck or path.stem)
        raws = data.get("items") or []
    elif suffix in NOTES:
        meta, body = _split_front_matter(text)
        deck = str(meta.get("deck") or default_deck or path.parent.name)
        meta = {**meta, "answer": meta.get("answer") or body}
        raws = [meta]
    else:
        return []
    return [_build(deck, raw, path) for raw in raws]


def load_path(path: Path, default_deck: str | None = None) -> list[Item]:
    if path.is_file():
        return load_file(path, default_deck)
    items: list[Item] = []
    for file in sorted(path.rglob("*")):
        if file.suffix.lower() in DECKS | NOTES:
            items.extend(load_file(file, default_deck))
    return items
