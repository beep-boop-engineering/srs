"""The invariant that makes this app different: no concept until its base is solid."""
from __future__ import annotations

from .models import Grade, Item, State

SOLID_STABILITY_DAYS = 21.0
SOLID_MIN_REPS = 2
FAST_TRACK_REPS = 4


def is_solid(state: State, min_stability: float = SOLID_STABILITY_DAYS, min_reps: int = SOLID_MIN_REPS) -> bool:
    if state.last_grade is None or state.last_grade < Grade.GOOD:
        return False
    if state.stability >= min_stability and state.reps >= min_reps:
        return True
    return state.reps >= FAST_TRACK_REPS


def blockers(item: Item, by_id: dict[str, Item]) -> list[str]:
    """Prereq ids that are missing or not yet solid. Empty means unlocked."""
    return [p for p in item.prereqs if p not in by_id or not is_solid(by_id[p].state)]


def is_unlocked(item: Item, by_id: dict[str, Item]) -> bool:
    return not blockers(item, by_id)
