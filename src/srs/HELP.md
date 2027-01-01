# srs — knowledge base

srs is a spaced-repetition trainer built around one rule: **memorize the foundations before the concepts that depend on them.** Every prompt asks you to recall before anything is revealed.

This file is the single source of truth behind `srs help`. Its "## " headings are the help topics: `helpkb.py` turns each heading into a slug and `srs help <topic>` prints the first section whose slug contains the topic. `tests/test_help.py` depends on the topics overview, commands, grades-and-modes, scheduling and glossary — keep those headings.

    srs help                 print this whole document
    srs help <topic>         print one section

Topics: overview · commands · grades · scheduling · gate · answering · authoring · data · web · architecture · principles · glossary

## Overview

srs is a command-line trainer (with an optional local web UI) for active recall.

Cards come in two tiers:

| tier | name | what it is | prerequisites |
|------|------|------------|---------------|
| 1 | foundation | one atomic fact: a definition, a number, a formula | never any |
| 2 | concept | an explanation that rests on foundations | zero or more card ids (optional) |

You do not manage a schedule. Each card carries a small state and everything else is derived from it:

| field | meaning |
|-------|---------|
| stability S | days until the chance of recall falls to 90% |
| difficulty D | 1..10; higher means slower growth |
| reps | graded exposures so far |
| lapses | times graded "again" |
| last review | when the card was last graded |
| due | when the card becomes eligible again |

Status words used by `srs list` and `srs explain`:

    new       never reviewed; due immediately
    learning  a foundation seen at least once, not yet solid
    solid     a foundation that passes the gate
    ready     a concept whose prerequisites are all solid (or none)
    locked    a concept with a missing or not-yet-solid prerequisite

Quick start (from the project folder):

    uv sync
    uv run srs init
    uv run srs import decks
    uv run srs decks
    uv run srs study
    uv run srs web

Optional: define the PowerShell function
    function srs { & "$HOME\Downloads\srs\.venv\Scripts\srs.exe" @args }
in $PROFILE to run `srs` from any folder without uv.

## Commands

    srs [--db PATH] <command> [options]

--db PATH must come BEFORE the command. Default database:
    $env:SRS_HOME\srs.db if the SRS_HOME environment variable is set, else
    %USERPROFILE%\.srs\srs.db

Exit codes: 0 success, 1 handled error (message goes to stderr), 130 interrupted.

init
    Create the database if missing; print its path, schema version and card count.

import PATHS... [--deck D]
    Load cards from YAML deck files (.yaml/.yml) or markdown notes (.md/.markdown).
    Directories are walked recursively, sorted. Prints a summary, for example:
        imported : 5 items (5 new, 0 updated)
    Re-importing refreshes wording and prerequisites but never resets scheduling state.
    Unknown prerequisite ids produce a warning; the concept stays locked until they exist.

add --prompt P --answer A [--deck D] [--tier 1|2] [--mode self|auto] [--prereq ID]... [--id ID]
    Add or replace one card. Missing --prompt/--answer are asked interactively.
    Defaults: deck "default", tier 1, mode self, id <deck>/<slug(prompt)>.

study [--deck D] [--tier 1|2] [--limit N] [--all] [--cram] [--unlock-all]
    Run an interactive recall session (see "Answering a prompt").

    Queue order:
      1. eligible cards: due now; new cards count as due. --cram makes every card eligible.
      2. foundations first, oldest due first, ties broken by id.
      3. then concepts that are unlocked. --unlock-all includes locked concepts too.
      4. --tier keeps only that tier.
      5. cap at --limit (default 20). --all (or --limit 0) removes the cap.

stats [--deck D]
    scope, cards, due now, foundations solid/total, concepts locked/total,
    average stability, recall rate (share of grades good or easy) over all reviews.

list [--deck D]
    Every card with its status word. Column t is the tier (1 or 2).

decks
    One row per deck that has cards: items, found, conc, due, solid, locked.

explain ID
    One card in plain words: deck, tier, mode, prompt, answer, seen, stability,
    difficulty, last grade, due, status (and the blocking prerequisites for a concept).

help [TOPIC]      (alias: srs ?)
    Print this document, or one section (topics are listed at the top).

web [--port 8765] [--no-browser]
    Local web UI on 127.0.0.1; Ctrl+C stops it. See "Web UI and API".

## Grades and modes

| grade | you knew it | stability S | difficulty D | next due |
|-------|-------------|-------------|--------------|----------|
| again | no | max(0.2, 0.35 x S) | D + 0.8 | now + 10 minutes |
| hard | barely | S x (1 + growth x 0.55) | D + 0.5 | interval from new S |
| good | yes | S x (1 + growth x 1.00) | unchanged | interval from new S |
| easy | instantly | S x (1 + growth x 1.35) | D - 0.5 | interval from new S |

D is clamped to 1..10. "growth" is defined in "Scheduling".

First exposure of a new card:

    S = 0.4 (again) / 1.2 (hard) / 3.1 (good) / 8.3 (easy) days
    D = 7.2102 - 0.5316 x (grade - 3)

mode: auto — srs grades the text you type:

    1. normalise both sides: lower-case, then delete every character that is not
       a letter or a digit.    "V = I*R"  ->  "vir"
    2. the card's answer may list alternatives separated by |   (V=IR | V = I*R)
    3. identical after normalising                 -> good
       edit distance <= 20% of the longer string  -> hard
       otherwise                                  -> again

    Edit distance is Levenshtein: the number of single-character insertions,
    deletions or substitutions needed to turn one string into the other.

mode: self — you grade yourself:

    After you type an attempt, srs shows the answer, then a compare label of
    your text against it (exact match / close / differs), then asks:
        grade [a:10m h:1d g:3d e:8d] Enter=<suggestion>
    Enter accepts the suggestion; a/h/g/e (or a word starting with that letter)
    chooses explicitly. The preview numbers show what each choice would schedule.
    "easy" can only come from self grading.

## Scheduling

Everything rests on one curve. For a card with stability S days, the chance you
can still recall it t days after the last review is

    R(t) = (1 + (19/81) x t / S) ^ (-1/2)

R(0) = 1.  R(S) = 0.90 exactly.  The decay is a power law, not an exponential:
that is the shape measured forgetting follows.

The next interval is solved from the curve, not chosen by hand:

    target R = 0.9  ->  t = (81/19) x S x (0.9^-2 - 1) = S   (rounded, minimum 1 day)

The constants cancel: interval in days = round(S).

Growth on a successful review (hard / good / easy) of a seen card:

    R      = R(days since last review)          from the curve above
    growth = e^1.616 x (11 - D) x S^-0.1544 x (e^(1.9813 x (1 - R)) - 1)
    S'     = S x (1 + growth x grade factor)      factor: hard 0.55, good 1.00, easy 1.35
    D'     = clamp(D + 0.5 x (3 - grade), 1, 10)

Reading the growth term left to right:
  - (e^(w x (1-R)) - 1) is 0 when R = 1. Reviewing too early adds almost nothing;
    growth is largest when recall has actually decayed.
  - (11 - D): hard cards (high D) grow more slowly.
  - S^-0.1544: big stabilities grow by smaller fractions, so intervals never explode.

On "again":  S -> max(0.2, 0.35 x S),  D -> D + 0.8,  lapses + 1,  due = now + 10 min.

Constants live at the top of src/srs/domain/scheduler.py:
    FACTOR = 19/81, DECAY = -0.5, TARGET = 0.9
    W4 = 7.2102, W5 = 0.5316, W8 = 1.616, W9 = 0.1544, W10 = 1.9813   (FSRS v4 defaults)
    INITIAL_STABILITY, GRADE_GROWTH, RELAPSE (10 minutes)

They are fixed for now. Every review is logged in the "reviews" table so the
weights can be fitted to real history later.

## The gate: foundations first

    solid  <=>  last grade is good or easy  AND
                ( (stability >= 21 days AND reps >= 2)  OR  reps >= 4 )

The "reps >= 4" branch is the fast track: four clean passes make a foundation
solid without waiting out the intervals. Constants in src/srs/domain/gating.py:
SOLID_STABILITY_DAYS = 21.0, SOLID_MIN_REPS = 2, FAST_TRACK_REPS = 4.

A concept is unlocked when every id in its prereqs list exists and is solid;
otherwise it is locked, and `study` skips it unless --unlock-all is given.
(A concept with no prerequisites is always open.)
blockers(item) returns the ids standing in the way; `srs explain ID` shows them.

The gate is computed from state every time it is asked — nothing is stored as
"unlocked". When the last prerequisite crosses the threshold the concept opens
by itself. The queue also puts due foundations before any concept, so a concept
can never crowd out the foundation it depends on.

Deleting a card or a deck also removes it from every concept's prerequisite list,
so cards that depended on it become open (they no longer depend on anything).

## Answering a prompt

    [3/12] deck · foundation · S=3.1d
    the prompt
    recall>

Type an answer and press Enter.
  - empty input is refused
  - ? concedes: the answer is shown and the card is graded again

mode auto:  srs grades it -> "correct" / "close" / "miss" (answer shown on close/miss)
mode self:  answer shown, then a compare label, then the grade prompt (see "Grades")

A grade of "again" puts the card back at the end of the session queue, at most
MAX_RESTATEMENTS = 2 times (so at most 3 exposures per card per session) and
sets due to now + 10 minutes for later sessions.

Ctrl+C or Ctrl+D stops cleanly. Every grade is saved the moment it happens.
The session ends with a boxed summary:

    reviewed 11 · again 10 hard 0 good 0 easy 1 · 135s
    (· stopped early) is appended if you interrupted

"reviewed" counts graded exposures, not distinct cards.

An empty queue prints "nothing due", plus the number of locked concepts and the
hints:   srs study --cram   |   srs study --unlock-all

--cram        ignore due dates (everything the gate allows)
--unlock-all  ignore the gate for this session (locked concepts included)

## Authoring items

A YAML deck file holds many cards:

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
    answer: "Series current first, then Ohm's law on R2."
    prereqs: [ee/ohm, ee/kvl]
~~~

A markdown note is one card: YAML front matter between --- lines; the body is
the answer unless front matter has an "answer" key.

~~~
---
deck: ee.foundations
tier: 1
mode: auto
prompt: "SI unit of conductance."
---
siemens (S) | S | mho
~~~

Fields:

    prompt    required — the question
    answer    required — expected answer
    tier      1 = foundation (default), 2 = concept
    mode      "self" (default) or "auto"
    id        optional; default <deck>/<slug(prompt)> where slug = lower-case,
              runs of non-alphanumerics replaced by "-", max 48 characters
    prereqs   list of card ids (optional on tier 2); forbidden on tier 1
    deck      file level in YAML; front matter or parent folder name for markdown

Rules and validation:
  - prompt and answer are required; otherwise the import fails naming the file
  - a foundation with prereqs is rejected
  - unknown prereq ids are allowed (warning) and keep the concept locked
  - ids are the identity: re-importing updates prompt/answer/tier/mode/prereqs
    and keeps all scheduling state
  - extensions: .yaml/.yml (deck), .md/.markdown (one card per file)

## Data and files

Database file:

    $env:SRS_HOME\srs.db            if the SRS_HOME environment variable is set
    %USERPROFILE%\.srs\srs.db       otherwise
    --db PATH                       overrides both (before the command)

SQLite. The schema version is stored in table "meta" (key schema_version = 2)
and migrations are applied automatically when the database is opened.

Current schema:

  v1  items      id TEXT PK, deck, tier (1|2 CHECK), prompt, answer, answer_mode,
                 stability, difficulty, reps, lapses, last_review, due, last_grade
      prereqs    (item_id, prereq_id), item_id REFERENCES items(id) ON DELETE CASCADE
      reviews    id autoincrement, item_id, ts, grade (1..4), response, auto (0|1)
  v2  decks      name TEXT PK, created

  Indexes on items(deck), items(due), reviews(item_id).  PRAGMA foreign_keys = ON.

Behaviour:
  - upsert (import / add / web save) refreshes content columns only; scheduling
    columns (stability, difficulty, reps, lapses, last_review, due, last_grade)
    are never reset
  - reviews is an append-only history: every graded exposure, the text typed
    ("response") and whether grading was automatic (auto 0/1)
  - deleting a card removes the card, its reviews, and prerequisite edges in
    both directions (rows where it is item_id or prereq_id)
  - deleting a deck does the same for all its cards and removes the deck row
    from v2 decks; `removed` reports how many cards went with it
  - a deck created in the web UI exists at once in the v2 registry (shows with
    0 cards in the web lists); `srs decks` lists decks that have cards
  - deleting the database resets everything; deleting "reviews" rows loses history
  - every connection is closed before a CLI command exits (close_all in store.py);
    on Windows this matters because open files cannot be deleted
  - backup: copy the .db file while srs is not running

## Web UI and API

    srs web [--port 8765] [--no-browser]

Starts a local HTTP server on 127.0.0.1 (Python stdlib http.server, no extra
dependencies) and opens the browser. Ctrl+C stops it. It uses the same database
and the same rules as the CLI: same queue order, same gate, same grading.

Views:

  Study    the same session flow as the CLI. Self-mode cards show four buttons:
           Missed / Close / Got it / Too easy, each with the next interval.
           Enter checks the answer; keys a h g e pick a grade button.
  Manage   choose a deck, add / edit / delete cards, delete a deck, study it.
           The card editor holds prompt, answer, type (Foundation / Concept),
           checking (self / auto) and, for concepts, a checklist of that deck's
           foundations as prerequisites.

On load a welcome dialog asks what to study: an existing deck, all decks, or
"New deck" — which creates the deck and opens the card editor for its first card.

HTTP API — JSON in and out, UTF-8:

  GET  /                        this UI (index.html)
  GET  /api/overview            {"decks":[{deck,items,found,conc,due,solid,locked}],
                                 "stats":{items,due,foundations,concepts,studied,reviews}}
  GET  /api/queue?deck=&limit=20&cram=1&unlock=1
                                {"queue":[{id,deck,tier,mode,prompt,seen,stability}],"locked":n}
  GET  /api/deck/items?deck=X   {"items":[{id,deck,tier,mode,prompt,answer,prereqs,
                                            seen,stability,locked_by}]}
  POST /api/review              {id,response} or {id,response,grade}
                                auto card, or self card with grade ->
                                    {done:true,grade,answer,stability,requeue}
                                self card without grade ->
                                    {done:false,answer,verdict,suggestion,
                                     options:{again,hard,good,easy}}
  POST /api/deck/create         {name}                  -> {ok:true,deck}
  POST /api/deck/delete         {deck}                  -> {ok:true,removed}
  POST /api/item/save           {id?,deck,prompt,answer,tier,mode,prereqs}
                                                        -> {ok:true,id,deck}
  POST /api/item/delete         {id}                    -> {ok:true}

  verdict is "exact match", "close" or "differs".
  Every POST needs Content-Type: application/json (415 otherwise); an unknown
  POST path is 404; any handled error is 400 with {"error": "..."}.

Code (src/srs/web):
  service.py  pure functions over Store: deck_rows, stats, build_queue, submit,
              create_deck, deck_items, save_item, delete_item, delete_deck
  server.py   Handler routes; make_server(db, port) is used by tests with port 0
  index.html  one file, vanilla JS. Generation counters ignore stale responses;
              busy flags block double submits; all card text is escaped.

## Architecture and invariants

Layers, one direction only:

    domain (pure)      models.py  scheduler.py  gating.py
        |
    storage / ingest   store.py    loader.py
        |
    adapters           cli.py (terminal)      web/ (HTTP + page)

| file | role |
|------|------|
| src/srs/domain/models.py | Item, State, Tier, Grade, Mode; normalise; auto_grade |
| src/srs/domain/scheduler.py | retrievability, interval_days, review, preview_interval |
| src/srs/domain/gating.py | is_solid, blockers, is_unlocked; 21d / 2 reps / 4 fast-track |
| src/srs/storage/store.py | Store (SQLite), MIGRATIONS, close_all registry |
| src/srs/ingest/loader.py | YAML decks and markdown notes -> list of Item |
| src/srs/helpkb.py | loads HELP.md; topics are slugs of "## " headings |
| src/srs/ui.py | terminal colour and boxes; off when stdout is not a terminal |
| src/srs/cli.py | argparse commands: init import add study stats list decks explain help web |
| src/srs/web/service.py | session and CRUD logic for the web API |
| src/srs/web/server.py | ThreadingHTTPServer with JSON routes |
| src/srs/web/index.html | the single-page UI |
| src/srs/HELP.md | this document |

Invariants — never break these:

  1. The gate: a locked concept never enters a queue unless --unlock-all is given.
  2. Tier 1 cards have no prerequisites. A card cannot depend on itself.
  3. A card's scheduling state is exactly the scheduling columns stored in the
     items table (stability, difficulty, reps, lapses, last_review, due,
     last_grade). Whether a card is due right now (is_due), solid and unlocked
     are always derived from that state and the clock — never stored.
  4. domain/ has no I/O and no randomness: same inputs give the same outputs.
     Time is passed in as "now", so tests control it.
  5. Schema changes are append-only migrations: append (3, "SQL") to MIGRATIONS,
     never edit an older entry.
  6. Every graded exposure is written to reviews.
  7. CLI and web share logic: queue order, gating and grading live in
     domain/ and web/service.py, never in cli.py or index.html.

How to extend:

    new CLI command   write cmd_x(args) -> int in cli.py; sub.add_parser("x");
                      p.set_defaults(func=cmd_x); return 0 on success, 1 on error
    new column/table  append a migration; update Store and the loader
    new web endpoint  function in web/service.py; route in server.py do_GET or
                      do_POST (add POST paths to the "known" tuple)
    new tunable       constant at the top of scheduler.py or gating.py
    always            uv run python -m unittest discover -s tests -t .

Tests — 45, standard-library unittest:

    test_core.py        16  scheduler formulas, auto-grade, gate, store, loader
    test_cli.py          5  argparse wiring and study flow through main()
    test_help.py         4  HELP.md topics and `srs help` output
    test_cram_decks.py   2  --cram and `srs decks`
    test_self_mode.py    2  self-mode compare and Enter accepts suggestion
    test_unlock.py       2  fast track and --unlock-all
    test_ui.py           3  colour off without a terminal, box width
    test_web.py          5  web service and HTTP round trip
    test_manage.py       6  deck/card CRUD, validation, 415 guard

## First principles: why this works

The ideas the design is built from, in plain words.

1. Memory fades measurably. Measure "can I still recall this?" at different
   delays and the chance of recall follows a slow power-law decay — not a
   straight line, not a clock ticking to zero. One number describes a card's
   curve: its stability S, the delay at which the chance of recall is 90%.
   A formula you use often and a random phone number differ exactly in S.

2. Ask at the right moment. The curve says recall probability is 90% at t = S.
   Asking then is the most efficient question: earlier costs time for little
   gain, later risks forgetting. So the interval is solved from the curve, not
   picked by hand.

3. Success counts only when memory has decayed. The growth term contains
   (e^(w x (1-R)) - 1), which is 0 when R = 1. Repeating a card immediately
   moves S almost not at all. This is the mathematics of the testing effect:
   easy reviews teach nothing.

4. Failure is information. A miss lowers S (x 0.35) and raises D (+0.8), so the
   card returns quickly and grows more slowly afterwards. D is a brake on
   growth: (11 - D).

5. Dependencies are a rule, not a hint. You cannot understand a concept while
   its foundations are shaky. The gate turns that sentence into a predicate —
   solid, unlocked — recomputed from state whenever it is needed: one source
   of truth, nothing to drift. It is enforced in the queue, so the system
   cannot be talked into teaching a concept before its base.

6. Feedback loop. Every review is a measurement; the state is corrected from
   it. The code is built the same way: read the real state, compare, change,
   verify with tests. Nothing is trusted from memory.

7. Determinism. Pure functions (same input, same output), an injected clock,
   rounded saved numbers, exact comparison rules for auto grading, ordered
   migrations, stable heading slugs for topics. The same database and the same
   answers always produce the same result.

8. Deliberate omissions. No random numbers, no stored "unlocked" flags, no
   background process, no hidden cache. "Due now" is a function of stored state
   and the clock — which is why the whole thing can be tested and reasoned
   about.

## Glossary

    card / item      one prompt and answer pair
    deck             a named group of cards
    foundation       tier 1 card: an atomic fact, no prerequisites, can become solid
    concept          tier 2 card: builds on foundations; may have prerequisites
    state            the numbers stored per card (see "Data and files")
    stability S      days until recall probability falls to 90%
    difficulty D     1..10; slows stability growth
    retrievability   R(t): probability of recall t days after the last review
    due              the moment a card becomes eligible again (stored; whether it
                     is due now is derived from it and the clock)
    reps             graded exposures so far
    lapse            a review graded "again"
    solid            a foundation that passes the gate
    locked           a concept with a missing or not-yet-solid prerequisite
    unlocked         a concept whose prerequisites are all solid (or none)
    restatement      re-queue of a missed card inside one session (max 2)
    session          one study run: a queue of eligible cards and their grades
    queue            the ordered list of cards a session shows
    cram             --cram: ignore due dates for one session
    unlock-all       --unlock-all: ignore the gate for one session
    auto / self      who grades: srs grades the text, or you grade yourself
    slug             lower-case text, runs of non-alphanumerics replaced by "-"
    migration        a numbered, append-only SQL step that upgrades the database
    KB               this document (src/srs/HELP.md)
