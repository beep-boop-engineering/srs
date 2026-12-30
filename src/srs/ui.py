"""Console presentation helpers. Colour disables itself when stdout is not a terminal."""
from __future__ import annotations

import os
import re
import sys

_CODES = {
    "bold": "1",
    "dim": "2",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
    "grey": "90",
}
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def enabled() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


def paint(text: str, style: str = "") -> str:
    if not style or not enabled():
        return text
    return f"\x1b[{_CODES.get(style, '0')}m{text}\x1b[0m"


def visible(text: str) -> int:
    return len(_ANSI.sub("", text))


def box(title: str, lines: list[str], width: int | None = None) -> str:
    if width is None:
        width = max([40, len(title) + 8] + [visible(line) + 4 for line in lines])
    inner = width - 2
    dash = max(0, inner - len(title) - 3)
    out = [paint("┌─ " + title + " " + "─" * dash + "┐", "cyan")]
    for line in lines:
        pad = max(0, width - 3 - visible(line))
        out.append(paint("│", "cyan") + " " + line + " " * pad + paint("│", "cyan"))
    out.append(paint("└" + "─" * inner + "┘", "cyan"))
    return "\n".join(out)
