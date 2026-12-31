from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import helpkb, ui
from .domain import gating
from .domain.models import Grade, Item, Mode, Tier, auto_grade, utcnow
from .domain.scheduler import preview_interval, review
from .ingest.loader import load_path, slug
from .storage.store import Store, close_all

LIMIT_DEFAULT = 20
MAX_RESTATEMENTS = 2


# --- helpers -------------------------------------------------------------

def _ask(prompt: str) -> str | None:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def _attempt(prompt: str = "recall> ") -> str | None:
    """Active recall is mandatory: blank input is refused, '?' concedes."""
    while True:
        line = _ask(prompt)
        if line is None:
            return None
        line = line.strip()
        if line:
            return line
        print("  (type your answer, or '?' to give up)")


def _grade_input(item: Item, now: datetime, suggestion: Grade | None = None) -> Grade | None:
    options = " ".join(f"{g.name[0].lower()}:{preview_interval(item.state, g, now)}" for g in Grade)
    tail = f" Enter={suggestion.name.lower()}" if suggestion is not None else ""
    while True:
        line = _ask(f"grade [{options}]{tail} ")
        if line is None:
            return None
        text = line.strip()
        if not text and suggestion is not None:
            return suggestion
        try:
            return Grade.parse(text)
        except ValueError as exc:
            print(f"  {exc}")


def _due_order(now: datetime):
    return lambda item: (item.state.due or now, item.id)


def _status(item: Item, by_id: dict[str, Item]) -> str:
    if item.tier is Tier.FOUNDATION:
        if gating.is_solid(item.state):
            return "solid"
        return f"learning S={item.state.stability:.1f}d" if item.state.seen else "new"
    missing = gating.blockers(item, by_id)
    if missing:
        return f"locked ({len(missing)})"
    return "new" if not item.state.seen else "ready"


# --- commands -----------------------------------------------------------

def cmd_init(args: argparse.Namespace) -> int:
    store = Store(args.db)
    print(f"{ui.paint('database', 'dim')} : {ui.paint(str(store.path), 'cyan')}")
    print(f"{ui.paint('schema', 'dim')}   : v{store.version}")
    print(f"{ui.paint('items', 'dim')}    : {store.count()}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    store = Store(args.db)
    loaded: list[Item] = []
    for raw_path in args.paths:
        path = Path(raw_path)
        if not path.exists():
            print(f"missing: {raw_path}", file=sys.stderr)
            return 1
        loaded.extend(load_path(path, args.deck))
    if not loaded:
        print("nothing to import")
        return 1

    new = existing = 0
    for item in loaded:
        known = store.get(item.id) is not None
        store.upsert(item)
        new += 0 if known else 1
        existing += 1 if known else 0

    known_ids = {i.id for i in store.all()}
    dangling = sorted({p for i in loaded for p in i.prereqs if p not in known_ids})
    print(f"imported : {len(loaded)} items ({new} new, {existing} updated)")
    if dangling:
        print(f"warning  : {len(dangling)} prereq(s) not found — those concepts stay locked")
        for missing in dangling[:5]:
            print(f"           {missing}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    store = Store(args.db)
    prompt = (args.prompt or _ask("prompt: ") or "").strip()
    answer = (args.answer or _ask("answer: ") or "").strip()
    if not prompt or not answer:
        print("prompt and answer are required", file=sys.stderr)
        return 1
    deck = args.deck or "default"
    tier = Tier(args.tier)
    if tier is Tier.FOUNDATION and args.prereq:
        print("foundations cannot have prereqs", file=sys.stderr)
        return 1
    item = Item(
        id=args.id or f"{deck}/{slug(prompt)}",
        deck=deck,
        tier=tier,
        prompt=prompt,
        answer=answer,
        mode=Mode(args.mode),
        prereqs=list(args.prereq or []),
    )
    store.upsert(item)
    print(f"added    : {item.id}")
    return 0


def cmd_study(args: argparse.Namespace) -> int:
    store = Store(args.db)
    now = utcnow()
    items = store.all(args.deck)
    by_id = {i.id: i for i in items}
    due = [i for i in items if args.cram or i.state.is_due(now)]

    foundations = sorted((i for i in due if i.tier is Tier.FOUNDATION), key=_due_order(now))
    concepts = sorted((i for i in due if i.tier is Tier.CONCEPT), key=_due_order(now))
    locked = [i for i in concepts if not gating.is_unlocked(i, by_id)]
    ready = concepts if args.unlock_all else [i for i in concepts if gating.is_unlocked(i, by_id)]

    queue = foundations + ready
    if args.tier:
        queue = [i for i in queue if i.tier is Tier(args.tier)]
    limit = None if args.all else args.limit
    if limit:
        queue = queue[:limit]

    if not queue:
        lines = [ui.paint("nothing due", "green")]
        if locked:
            lines.append(ui.paint(f"{len(locked)} concept(s) locked behind foundations that are not solid yet", "yellow"))
            lines.append(ui.paint("hint: srs study --cram | --unlock-all", "dim"))
        print(ui.box("study", lines))
        return 0

    restatements: dict[str, int] = {}
    tally = {g: 0 for g in Grade}
    started = utcnow()
    total = len(queue)
    done = 0
    stopped = False

    while queue:
        item = queue.pop(0)
        done += 1
        now = utcnow()
        kind = "foundation" if item.tier is Tier.FOUNDATION else "concept"
        state_label = "new" if not item.state.seen else f"S={item.state.stability:.1f}d"
        tag = ui.paint(kind, "blue" if item.tier is Tier.FOUNDATION else "magenta")
        print()
        print(ui.paint(f"[{done}/{total}]", "dim") + f" {ui.paint(item.deck, 'cyan')} · {tag} · {ui.paint(state_label, 'dim')}")
        print(ui.paint(item.prompt, "bold"))

        line = _attempt()
        if line is None:
            stopped = True
            break

        if line == "?":
            grade = Grade.AGAIN
            print(f"  answer: {item.answer}")
        elif item.mode is Mode.AUTO:
            grade = auto_grade(line, item.answer)
            if grade is Grade.GOOD:
                print("  " + ui.paint("correct", "green"))
            elif grade is Grade.HARD:
                print("  " + ui.paint("close", "yellow") + f" — answer: {item.answer}")
            else:
                print("  " + ui.paint("miss", "red") + f"  — answer: {item.answer}")
        else:
            suggestion = auto_grade(line, item.answer)
            verdict = {Grade.GOOD: "exact match", Grade.HARD: "close", Grade.AGAIN: "differs"}[suggestion]
            tone = {Grade.GOOD: "green", Grade.HARD: "yellow", Grade.AGAIN: "red", Grade.EASY: "green"}[suggestion]
            print(f"  answer: {item.answer}")
            print(f"  compare: {ui.paint(verdict, tone)} — Enter accepts {ui.paint(suggestion.name.lower(), tone)}, or type a/h/g/e")
            grade = _grade_input(item, now, suggestion)
            if grade is None:
                stopped = True
                break

        new_state = review(item.state, grade, now)
        item.state = new_state
        store.save_state(item.id, new_state)
        store.log_review(item.id, grade, line, item.mode is Mode.AUTO, now.isoformat())
        tally[grade] += 1

        if grade is Grade.AGAIN and restatements.get(item.id, 0) < MAX_RESTATEMENTS:
            restatements[item.id] = restatements.get(item.id, 0) + 1
            queue.append(item)
            total += 1
            print("  " + ui.paint("restating later this session", "yellow"))

    elapsed = (utcnow() - started).total_seconds()
    tones = {Grade.AGAIN: "red", Grade.HARD: "yellow", Grade.GOOD: "green", Grade.EASY: "cyan"}
    parts = " · ".join(ui.paint(f"{g.name.lower()} {tally[g]}", tones[g]) for g in Grade)
    line = ui.paint(f"reviewed {sum(tally.values())}", "bold") + " · " + parts + f" · {elapsed:.0f}s"
    if stopped:
        line += ui.paint(" · stopped early", "yellow")
    print()
    print(ui.box("session", [line]))
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    store = Store(args.db)
    now = utcnow()
    items = store.all(args.deck)
    by_id = {i.id: i for i in items}
    foundations = [i for i in items if i.tier is Tier.FOUNDATION]
    concepts = [i for i in items if i.tier is Tier.CONCEPT]
    seen = [i for i in items if i.state.seen]
    solid = sum(1 for i in foundations if gating.is_solid(i.state))
    locked = sum(1 for i in concepts if not gating.is_unlocked(i, by_id))
    due = sum(1 for i in items if i.state.is_due(now))
    avg_stability = sum(i.state.stability for i in seen) / len(seen) if seen else 0.0

    def row(label: str, value: str) -> str:
        return f"{ui.paint(f'{label:<11}', 'dim')} : {value}"

    print(row("scope", args.deck or "all decks"))
    print(row("items", f"{len(items)} (foundation {len(foundations)}, concept {len(concepts)})"))
    print(row("due now", ui.paint(str(due), "yellow" if due else "green")))
    print(row("foundations", ui.paint(f"{solid}/{len(foundations)} solid", "green" if foundations and solid == len(foundations) else "yellow")))
    print(row("concepts", ui.paint(f"{locked}/{len(concepts)} locked", "red" if locked else "green")))
    print(row("stability", f"{avg_stability:.1f}d average over {len(seen)} studied"))
    rate = store.retention(args.deck)
    if rate is not None:
        print(row("recall rate", f"{rate * 100:.0f}% over {store.review_count(args.deck)} reviews"))
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    store = Store(args.db)
    items = store.all(args.deck)
    by_id = {i.id: i for i in items}
    if not items:
        print("no items")
        return 0
    print(ui.paint(f"{'t':<2} {'id':<44} status", "bold"))
    for item in sorted(items, key=lambda i: (i.tier, i.id)):
        marker = "1" if item.tier is Tier.FOUNDATION else "2"
        tone = "blue" if marker == "1" else "magenta"
        status = _status(item, by_id)
        if status in ("solid", "ready"):
            sc = "green"
        elif status.startswith("locked"):
            sc = "red"
        elif status == "new":
            sc = "cyan"
        else:
            sc = "yellow"
        print(f"{ui.paint(marker.ljust(2), tone)} {item.id:<44} {ui.paint(status, sc)}")
    return 0


def cmd_decks(args: argparse.Namespace) -> int:
    store = Store(args.db)
    items = store.all()
    if not items:
        print("no items")
        return 0
    now = utcnow()
    by_id = {i.id: i for i in items}
    decks: dict[str, list[Item]] = {}
    for item in items:
        decks.setdefault(item.deck, []).append(item)
    head = f"{'deck':<28} {'items':>5} {'found':>5} {'conc':>5} {'due':>4} {'solid':>5} {'locked':>6}"
    rule = ui.paint("-" * len(head), "dim")
    print(rule)
    print(ui.paint(head, "bold"))
    print(rule)
    for deck, members in sorted(decks.items()):
        found = [i for i in members if i.tier is Tier.FOUNDATION]
        conc = [i for i in members if i.tier is Tier.CONCEPT]
        due = sum(1 for i in members if i.state.is_due(now))
        solid = sum(1 for i in found if gating.is_solid(i.state))
        locked = sum(1 for i in conc if not gating.is_unlocked(i, by_id))
        print(f"{ui.paint(f'{deck:<28}', 'cyan')} {len(members):>5} {len(found):>5} {len(conc):>5} {due:>4} {solid:>5} {ui.paint(f'{locked:>6}', 'red' if locked else 'green')}")
    print(rule)
    return 0


def cmd_help(args: argparse.Namespace) -> int:
    doc = helpkb.load_help()
    if not args.topic:
        print(doc)
        return 0
    section = helpkb.find_section(doc, args.topic)
    if section is None:
        print(f"no help topic matches {args.topic!r}", file=sys.stderr)
        print("topics: " + ", ".join(helpkb.topics(doc)), file=sys.stderr)
        return 1
    print(section)
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    store = Store(args.db)
    item = store.get(args.item)
    if item is None:
        print(f"no item with id {args.item!r}", file=sys.stderr)
        return 1
    st = item.state
    now = utcnow()
    by_id = {i.id: i for i in store.all(item.deck)}
    print(f"{item.id}  [{item.deck}]  tier {int(item.tier)}  mode {item.mode}")
    print(f"  prompt    : {item.prompt}")
    print(f"  answer    : {item.answer}")
    print(f"  seen      : {st.reps} time(s), {st.lapses} lapse(s)")
    print(f"  stability : {st.stability:.2f} d   difficulty : {st.difficulty:.2f}")
    if st.seen and st.last_review is not None and st.last_grade is not None:
        print(f"  last      : {Grade(st.last_grade).name.lower()} at {st.last_review.isoformat(timespec='minutes')}")
    print("  due       : " + ("now" if st.is_due(now) else st.due.isoformat(timespec="minutes")))
    if item.tier is Tier.FOUNDATION:
        tail = ui.paint("solid", "green") if gating.is_solid(st) else ui.paint("not solid (needs last >= good and S >= 21d with reps >= 2, or 4 passes)", "yellow")
        print(f"  status    : {tail}")
    else:
        blockers = gating.blockers(item, by_id)
        print("  status    : " + (ui.paint("locked by " + ", ".join(blockers), "red") if blockers else ui.paint("unlocked", "green")))
    return 0


# --- entry point --------------------------------------------------------

def cmd_web(args: argparse.Namespace) -> int:
    from .web.server import serve

    return serve(args.db, port=args.port, open_browser=not args.no_browser)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="srs", description="Spaced repetition. Foundations first, concepts second.")
    parser.add_argument("--db", help="database path (default: $SRS_HOME/srs.db or ~/.srs/srs.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create the database")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("import", help="import YAML deck files or markdown notes")
    p.add_argument("paths", nargs="+")
    p.add_argument("--deck", help="override the deck name")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("add", help="add one item")
    p.add_argument("--deck")
    p.add_argument("--tier", type=int, default=1, choices=[1, 2])
    p.add_argument("--prompt")
    p.add_argument("--answer")
    p.add_argument("--mode", default="self", choices=["self", "auto"])
    p.add_argument("--prereq", action="append", default=[])
    p.add_argument("--id")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("study", help="run a recall session")
    p.add_argument("--deck")
    p.add_argument("--tier", type=int, choices=[1, 2])
    p.add_argument("--limit", type=int, default=LIMIT_DEFAULT)
    p.add_argument("--all", action="store_true", help="ignore the limit")
    p.add_argument("--cram", action="store_true", help="ignore due dates and drill everything unlocked")
    p.add_argument("--unlock-all", action="store_true", help="ignore the gate: include locked concepts too")
    p.set_defaults(func=cmd_study)

    p = sub.add_parser("stats", help="progress overview")
    p.add_argument("--deck")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("list", help="list items and their status")
    p.add_argument("--deck")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("help", aliases=["?"], help="show the knowledge base (optionally one topic)")
    p.add_argument("topic", nargs="?")
    p.set_defaults(func=cmd_help)

    p = sub.add_parser("explain", help="show one item's state in plain English")
    p.add_argument("item")
    p.set_defaults(func=cmd_explain)

    p = sub.add_parser("decks", help="list decks with item counts")
    p.set_defaults(func=cmd_decks)

    p = sub.add_parser("web", help="open the local web UI in your browser")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(func=cmd_web)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nstopped")
        return 130
    finally:
        close_all()
