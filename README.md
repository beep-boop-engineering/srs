# srs

Spaced repetition CLI. Foundations first, concepts second.

## Commands

    uv sync
    uv run srs init
    uv run srs import decks
    uv run srs list
    uv run srs study
    uv run srs stats
    uv run srs add --tier 2 --prompt "..." --answer "..." --prereq ee/ohm

## Rules

- Foundations (tier 1) have no prerequisites. Concepts (tier 2) list `prereqs`.
- A concept is locked until every prereq is solid: stability >= 21 days, >= 2 reviews, last grade good or easy.
- Recall input is mandatory. `?` concedes.
- `mode: auto` grades normalized answers (20% edit tolerance). `mode: self` asks you to grade.
