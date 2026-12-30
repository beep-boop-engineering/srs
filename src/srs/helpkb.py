"""Loads and slices the bundled knowledge base (HELP.md)."""
from __future__ import annotations

import re
from importlib import resources

_HEADING = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_SEP = re.compile(r"[^0-9a-z]+")


def load_help() -> str:
    return resources.files("srs").joinpath("HELP.md").read_text(encoding="utf-8")


def slug(text: str) -> str:
    return _SEP.sub("-", text.casefold()).strip("-")


def sections(doc: str) -> list[tuple[str, str]]:
    matches = list(_HEADING.finditer(doc))
    out: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(doc)
        out.append((match.group(1), doc[match.start():end].rstrip()))
    return out


def topics(doc: str) -> list[str]:
    return [slug(heading) for heading, _ in sections(doc)]


def find_section(doc: str, topic: str) -> str | None:
    needle = slug(topic)
    if not needle:
        return None
    for heading, body in sections(doc):
        if needle in slug(heading):
            return body
    return None
