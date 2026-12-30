"""FSRS-shaped scheduler. Published default weights, one state per item."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from .models import Grade, State

FACTOR = 19 / 81
DECAY = -0.5
TARGET = 0.9

# FSRS v4 defaults. Phase 3 fits these to your own review log.
W4, W5 = 7.2102, 0.5316
W8, W9, W10 = 1.616, 0.1544, 1.9813

INITIAL_STABILITY = {Grade.AGAIN: 0.4, Grade.HARD: 1.2, Grade.GOOD: 3.1, Grade.EASY: 8.3}
GRADE_GROWTH = {Grade.HARD: 0.55, Grade.GOOD: 1.0, Grade.EASY: 1.35}
RELAPSE = timedelta(minutes=10)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def retrievability(stability: float, elapsed_days: float) -> float:
    if stability <= 0:
        return 0.0
    return (1 + FACTOR * max(elapsed_days, 0.0) / stability) ** DECAY


def interval_days(stability: float, target: float = TARGET) -> int:
    return max(1, round((1 / FACTOR) * stability * (target ** (1 / DECAY) - 1)))


def review(state: State, grade: Grade, now: datetime, target: float = TARGET) -> State:
    if not state.seen:
        stability = INITIAL_STABILITY[grade]
        difficulty = _clamp(W4 - (grade - 3) * W5, 1.0, 10.0)
        reps, lapses = 1, 0
    elif grade == Grade.AGAIN:
        stability = max(0.2, state.stability * 0.35)
        difficulty = _clamp(state.difficulty + 0.8, 1.0, 10.0)
        reps, lapses = state.reps + 1, state.lapses + 1
    else:
        elapsed = (now - state.last_review).total_seconds() / 86400 if state.last_review else 0.0
        r = retrievability(state.stability, elapsed)
        growth = (
            math.exp(W8)
            * (11 - state.difficulty)
            * state.stability ** -W9
            * (math.exp(W10 * (1 - r)) - 1)
        )
        stability = state.stability * (1 + growth * GRADE_GROWTH[grade])
        difficulty = _clamp(state.difficulty + 0.5 * (3 - grade), 1.0, 10.0)
        reps, lapses = state.reps + 1, state.lapses

    due = now + RELAPSE if grade == Grade.AGAIN else now + timedelta(days=interval_days(stability, target))
    return State(
        stability=round(stability, 4),
        difficulty=round(difficulty, 3),
        reps=reps,
        lapses=lapses,
        last_review=now,
        due=due,
        last_grade=int(grade),
    )


def preview_interval(state: State, grade: Grade, now: datetime) -> str:
    due = review(state, grade, now).due
    delta = due - now
    if delta.total_seconds() < 3600:
        return f"{max(1, int(delta.total_seconds() // 60))}m"
    days = delta.days
    if days < 30:
        return f"{days}d"
    if days < 365:
        return f"{round(days / 30)}mo"
    return f"{days / 365:.1f}y"
