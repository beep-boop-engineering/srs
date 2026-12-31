# srs — knowledge base

One rule: memorize foundations before the concepts that depend on them. Every prompt demands an attempt.

- `srs help` (this document) · `srs help <topic>` · `srs ?`
- `srs explain <item-id>` — one item's full state
- VS Code: Ctrl+Alt+H runs `srs help`; Ctrl+P then HELP opens this file

## Overview

| tier | name | what it is | prereqs |
|---|---|---|---|
| 1 | foundation | one atomic fact: definition, formula, unit | never any |
| 2 | concept | explanation that rests on foundations | ids of tier-1 items |

| state | meaning |
|---|---|
| stability S | days until recall probability is 90% |
| difficulty D | 1..10; high D slows growth |
| reps / lapses | graded exposures / times graded again |
| due | next eligible moment |

Status: new (never seen, due now) · learning · solid (foundation passed the gate) · ready (unlocked concept) · locked (concept with unsatisfied prereq).

## Commands

| command | what it does |
|---|---|
| `srs init` | create the database; show path, schema version, item count |
| `srs import <paths...> [--deck D]` | load YAML decks or md notes; re-import keeps scheduling state |
| `srs add --prompt P --answer A [--tier T] [--mode M] [--prereq ID]...` | add one item (M = self or auto) |
| `srs study [--deck D] [--tier T] [--limit N] [--all] [--cram] [--unlock-all]` | run a recall session; `--cram` ignores due dates; `--unlock-all` includes locked concepts |
| `srs decks` | decks with item, foundation, concept, due, solid, locked counts |
| `srs web [--port 8765] [--no-browser]` | local web UI at http://127.0.0.1:8765 (Ctrl+C stops it) |
| `srs list` / `srs stats` / `srs explain <id>` / `srs help [topic]` | inspect |

`--db <path>` comes before the subcommand.

Queue order: due foundations first (oldest due), then unlocked due concepts. `--tier` filters, `--limit` caps the initial queue (default 20; `--all` uncaps). `--cram` ignores due dates; grades still update state (an `again` during cram still shrinks stability).

Summary line `reviewed 11 · again 10 hard 0 good 0 easy 1 · 135s`: reviewed counts graded exposures, not items; misses re-enter the queue.

## Grades and modes

| grade | stability | difficulty | next due |
|---|---|---|---|
| again | S x 0.35 (floor 0.2) | D + 0.8 | 10 minutes |
| hard | growth x 0.55 | D + 0.5 | interval(S') |
| good | growth x 1.0 | unchanged | interval(S') |
| easy | growth x 1.35 | D - 0.5 | interval(S') |

First exposure: S = 0.4 / 1.2 / 3.1 / 8.3 days for again / hard / good / easy; D = 7.21 - 0.53 x (grade - 3).

auto: normalise both sides (casefold, drop non-alphanumerics) and match any | alternative: identical = good, edit distance <= 20% = hard, else again.
self: type an attempt, see the answer, grade yourself; the prompt shows what each choice buys, e.g. a:10m h:1d g:3d e:8d. Enter accepts the suggested grade (exact match = good, close = hard, differs = again). Enter accepts the suggested grade (exact match = good, close = hard, differs = again). easy comes only from self-grading.

## Scheduling

    R(t) = (1 + (19/81) * t / S) ^ -0.5

At R = 0.9 the interval equals S days: stability is the interval. Reviewing early buys little; again is the only grade that shrinks S.

    S' = S * (1 + e^1.616 * (11 - D) * S^-0.1544 * (e^1.9813 * (1 - R) - 1)) * grade factor

Weights are FSRS v4 defaults, fixed for now. The reviews table keeps the history for fitting later.

## The gate: foundations first

solid <=> last grade >= good and (S >= 21 days with reps >= 2, or 4 passes). FAST_TRACK_REPS in gating.py tunes the pass count.

A concept is unlocked when every prereq exists and is solid; otherwise locked and never queued. Solid is computed, never stored: the lock opens by itself. Due foundations always outrank concepts.

## Answering a prompt

Empty input is refused. ? concedes (graded again). A miss requeues the item at the end of the session, at most 2 restatements. Ctrl+C stops cleanly; every grade is saved. "nothing due" right after a session is the 10-minute relapse of missed items. Self mode still compares your text with the answer and labels it exact match / close / differs. Self mode still compares your text with the answer and labels it exact match / close / differs.

## Authoring items

~~~yaml
deck: ee.foundations
items:
  - id: ee/ohm
    tier: 1
    mode: auto
    prompt: "Ohm's law — state it."
    answer: "V = I*R | V = IR | V=IR"
  - id: ee/divider
    tier: 2
    mode: self
    prompt: "Why is Vout = Vin * R2 / (R1 + R2)?"
    answer: "Series current Vin/(R1+R2), then Vout = I*R2."
    prereqs: [ee/ohm, ee/kvl]
~~~

A markdown note is one item: front matter (deck, tier, mode, prompt, optional id, prereqs) and the body is the answer.

Required: prompt, answer. Defaults: tier 1, mode self, id = deck/slug(prompt). prereqs forbidden on tier 1. A missing prereq id imports with a warning and keeps the concept locked.

## Data and files

Database: %USERPROFILE%\.srs\srs.db (override with $env:SRS_HOME or --db). Tables: items, prereqs, reviews (append-only history), meta (schema version 1, migrations auto-run). Re-import never resets scheduling state. Deleting the database resets everything.

## Glossary

item, deck, foundation, concept, stability, difficulty, retrievability R(t), due, reps, lapse, solid, locked, restatement, auto/self.
