"""The `pandawa` command-line interface (standard library only)."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__, starter
from .export import render_markdown
from .fmt import box, budget_summary, hhmm, money, table, window
from .models import GEAR_CATEGORIES, LIGHTS, MAX_MINUTES, Expense, GearItem, Plan, Shot
from .money import parse_amount
from .places import lookup
from .schedule import SESSIONS, build_schedule
from .storage import PlanError, load, resolve_path, save
from .sun import compute, get_tz

DEFAULT_PLACE = "jakarta"


# ----------------------------------------------------------------- helpers

def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"bad date {text!r}, use YYYY-MM-DD") from None


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def _non_negative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return value


def _minutes(text: str) -> int:
    value = _non_negative_int(text)
    if value > MAX_MINUTES:
        raise argparse.ArgumentTypeError(f"must be {MAX_MINUTES} minutes or less")
    return value


def _shot_minutes(text: str) -> int:
    value = _minutes(text)
    if value == 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def _find(items: Sequence, item_id: int, noun: str):
    for item in items:
        if item.id == item_id:
            return item
    raise ValueError(f"no {noun} with id {item_id}")


def _remove(items: List, ids: Sequence[int], noun: str) -> None:
    for item_id in dict.fromkeys(ids):  # ignore repeated ids
        items.remove(_find(items, item_id, noun))


# ---------------------------------------------------------------- commands

def cmd_init(args: argparse.Namespace, path: Path) -> None:
    if path.exists() and not args.force:
        raise PlanError(f"{path} already exists (use --force to overwrite it)")
    lat, lon, tz = args.lat, args.lon, args.tz
    if (lat is None) != (lon is None):
        raise ValueError("pass both --lat and --lon, or neither")
    if lat is None or lon is None:
        city = lookup(args.location)
        if not city:
            raise ValueError(f"don't know {args.location!r}. Pass --lat and --lon (and --tz), or use a known city")
        lat, lon = city[0], city[1]
        tz = tz or city[2]
    tz = tz or "Asia/Jakarta"
    day = _date(args.date) if args.date else date.today()
    compute(day, lat, lon, get_tz(tz))  # fail early on a bad timezone, date or coordinates
    plan = Plan(
        name=args.name,
        date=day.isoformat(),
        location=args.location,
        lat=lat,
        lon=lon,
        tz=tz,
        character=args.character or "",
        budget=parse_amount(args.budget) if args.budget else 0,
        currency=args.currency,
    )
    if args.starter:
        for title, pose, angle, lens, minutes, light in starter.SHOTS:
            plan.shots.append(Shot(plan.next_id(plan.shots), title, pose, angle, lens, minutes, light))
        for name, category, qty in starter.GEAR:
            plan.gear.append(GearItem(plan.next_id(plan.gear), name, category, qty))
    save(plan, path)
    print(f"Created {path}: {plan.name} on {day.isoformat()} in {plan.location}.")
    if args.starter:
        print(f"Added {len(plan.shots)} starter shots and {len(plan.gear)} gear items. See them with: pandawa shot list")
    else:
        print('Next: pandawa shot add "Full-body hero pose" --light golden')


def cmd_status(args: argparse.Namespace, path: Path) -> None:
    plan = load(path)
    days_left = (plan.day - date.today()).days
    when = "today" if days_left == 0 else f"in {days_left} days" if days_left > 0 else f"{-days_left} days ago"
    print(f"{plan.name}: {plan.day.strftime('%a %d %b %Y')} ({when}) at {plan.location}")
    print(f"Shots:  {sum(s.done for s in plan.shots)}/{len(plan.shots)} done")
    print(f"Gear:   {sum(g.packed for g in plan.gear)}/{len(plan.gear)} packed")
    planned, paid, to_pay, remaining = budget_summary(plan)
    line = f"Budget: {money(plan, planned)} planned, {money(plan, paid)} paid"
    if plan.budget:
        line += f", {money(plan, remaining)} left of {money(plan, plan.budget)}"
        if remaining < 0:
            line += "  (OVER BUDGET)"
    print(line)


def cmd_shot(args: argparse.Namespace, path: Path) -> None:
    plan = load(path)
    if args.action == "add":
        shot = Shot(plan.next_id(plan.shots), args.title, args.pose, args.angle, args.lens, args.minutes, args.light, args.ref)
        plan.shots.append(shot)
        print(f"Added shot #{shot.id}: {shot.title} ({shot.light} light, {shot.minutes} min)")
    elif args.action == "list":
        if not plan.shots:
            print('No shots yet. Add one with: pandawa shot add "Title" --light golden')
            return
        rows = [(s.id, box(s.done), s.title, s.light, s.minutes, s.pose, s.angle, s.lens) for s in plan.shots]
        print(table(["ID", "", "Shot", "Light", "Min", "Pose", "Angle", "Lens"], rows))
        print(f"\n{sum(s.minutes for s in plan.shots if not s.done)} min of shooting still to do.")
        return
    elif args.action == "done":
        for shot_id in dict.fromkeys(args.ids):
            _find(plan.shots, shot_id, "shot").done = not args.undo
        print(f"Marked {len(set(args.ids))} shot(s) {'not done' if args.undo else 'done'}.")
    elif args.action == "rm":
        _remove(plan.shots, args.ids, "shot")
        print(f"Removed {len(set(args.ids))} shot(s).")
    save(plan, path)


def cmd_gear(args: argparse.Namespace, path: Path) -> None:
    plan = load(path)
    if args.action == "add":
        item = GearItem(plan.next_id(plan.gear), args.name, args.category, args.qty)
        plan.gear.append(item)
        print(f"Added gear #{item.id}: {item.name}")
    elif args.action == "list":
        if not plan.gear:
            print('No gear yet. Add some with: pandawa gear add "Wig" --category costume')
            return
        rows = [(g.id, box(g.packed), g.name, g.qty, g.category) for g in plan.gear]
        print(table(["ID", "", "Item", "Qty", "Category"], rows))
        missing = [g.name for g in plan.gear if not g.packed]
        print(f"\nStill to pack: {len(missing)}")
        return
    elif args.action == "pack":
        for gear_id in dict.fromkeys(args.ids):
            _find(plan.gear, gear_id, "gear item").packed = not args.undo
        print(f"Marked {len(set(args.ids))} item(s) {'unpacked' if args.undo else 'packed'}.")
    elif args.action == "rm":
        _remove(plan.gear, args.ids, "gear item")
        print(f"Removed {len(set(args.ids))} item(s).")
    save(plan, path)


def cmd_budget(args: argparse.Namespace, path: Path) -> None:
    plan = load(path)
    if args.action == "add":
        expense = Expense(plan.next_id(plan.expenses), args.label, parse_amount(args.amount), args.paid)
        plan.expenses.append(expense)
        print(f"Added #{expense.id}: {expense.label} {money(plan, expense.amount)}")
    elif args.action == "list":
        if not plan.expenses:
            print('No expenses yet. Add one with: pandawa budget add "Costume rental" 300k')
            return
        rows = [(e.id, box(e.paid), e.label, money(plan, e.amount)) for e in plan.expenses]
        print(table(["ID", "Paid", "Item", "Amount"], rows))
        planned, paid, to_pay, remaining = budget_summary(plan)
        print(f"\nPlanned {money(plan, planned)} | paid {money(plan, paid)} | still to pay {money(plan, to_pay)}")
        if plan.budget:
            note = "  (OVER BUDGET)" if remaining < 0 else ""
            print(f"Budget {money(plan, plan.budget)} | left {money(plan, remaining)}{note}")
        return
    elif args.action == "pay":
        for expense_id in dict.fromkeys(args.ids):
            _find(plan.expenses, expense_id, "expense").paid = not args.undo
        print(f"Marked {len(set(args.ids))} expense(s) {'unpaid' if args.undo else 'paid'}.")
    elif args.action == "rm":
        _remove(plan.expenses, args.ids, "expense")
        print(f"Removed {len(set(args.ids))} expense(s).")
    save(plan, path)


def cmd_sun(args: argparse.Namespace, path: Path) -> None:
    plan = load(path) if path.exists() else None
    fallback = lookup(DEFAULT_PLACE)
    assert fallback is not None
    lat = args.lat if args.lat is not None else plan.lat if plan else fallback[0]
    lon = args.lon if args.lon is not None else plan.lon if plan else fallback[1]
    tz_name = args.tz or (plan.tz if plan else fallback[2])
    day = _date(args.date) if args.date else plan.day if plan else date.today()
    times = compute(day, lat, lon, get_tz(tz_name))
    print(f"Light on {day.isoformat()} at {lat:.4f}, {lon:.4f} ({tz_name})\n")
    rows = [
        ("Blue hour (morning)", window(times.blue_morning)),
        ("Golden hour (morning)", window(times.golden_morning)),
        ("Sunrise", hhmm(times.sunrise)),
        ("Solar noon", hhmm(times.solar_noon)),
        ("Sunset", hhmm(times.sunset)),
        ("Golden hour (evening)", window(times.golden_evening)),
        ("Blue hour (evening)", window(times.blue_evening)),
    ]
    print(table(["", "Time"], rows))


def _timeline(args: argparse.Namespace, plan: Plan):
    times = compute(plan.day, plan.lat, plan.lon, get_tz(plan.tz))
    slots, warnings = build_schedule(plan, times, args.session, args.prep, args.travel, args.wrap)
    return times, slots, warnings


def cmd_schedule(args: argparse.Namespace, path: Path) -> None:
    plan = load(path)
    _, slots, warnings = _timeline(args, plan)
    print(f"{plan.name}: {plan.day.strftime('%a %d %b %Y')}, {args.session} session at {plan.location}\n")
    rows = []
    for slot in slots:
        when = hhmm(slot.start) if slot.kind == "light" else f"{hhmm(slot.start)}-{hhmm(slot.end)}"
        label = f"~ {slot.label}" if slot.kind == "light" else slot.label
        rows.append((when, "" if slot.kind == "light" else slot.minutes, label))
    print(table(["Time", "Min", "What"], rows))
    for warning in warnings:
        print(f"\n! {warning}")


def cmd_export(args: argparse.Namespace, path: Path) -> None:
    plan = load(path)
    times, slots, warnings = _timeline(args, plan)
    text = render_markdown(plan, times, slots, warnings, args.session)
    if args.out:
        if Path(args.out).resolve() == path.resolve():
            raise ValueError("--out is the plan file itself; choose a different file")
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        sys.stdout.write(text)


def cmd_serve(args: argparse.Namespace, path: Path) -> None:
    from .server import serve

    serve(path, args.host, args.port, not args.no_browser)


# ------------------------------------------------------------------ parser

def _add_session_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--session", choices=SESSIONS, default="evening", help="shoot at sunset (evening) or sunrise (morning)")
    p.add_argument("--prep", type=_minutes, default=90, help="minutes for makeup and costume before the first shot")
    p.add_argument("--travel", type=_minutes, default=0, help="minutes of travel before prep")
    p.add_argument("--wrap", type=_minutes, default=30, help="minutes to pack up after the last shot")


def _add_ids(p: argparse.ArgumentParser, undo: Optional[str] = None) -> None:
    p.add_argument("ids", nargs="+", type=int, metavar="ID")
    if undo:
        p.add_argument("--undo", action="store_true", help=undo)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pandawa",
        description="Plan a photoshoot: shot list, gear, budget, and a schedule built around golden hour.",
    )
    parser.add_argument("-f", "--file", help="plan file (default: ./pandawa.json, or $PANDAWA_FILE)")
    parser.add_argument("--version", action="version", version=f"pandawa {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="command")

    p = sub.add_parser("init", help="create a new shoot plan")
    p.add_argument("name", help='e.g. "Debut cosplay shoot"')
    p.add_argument("--date", help="shoot date, YYYY-MM-DD (default: today)")
    p.add_argument("--location", default="Jakarta", help="a known city, or any name if you pass --lat/--lon")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--tz", help="Asia/Jakarta, WIB, WITA, WIT or an offset like +07:00")
    p.add_argument("--character", help="who or what you're cosplaying")
    p.add_argument("--budget", help="total budget, e.g. 1.5jt or 800k")
    p.add_argument("--currency", default="IDR")
    p.add_argument("--starter", action="store_true", help="start with a beginner shot list and gear checklist")
    p.add_argument("--force", action="store_true", help="overwrite an existing plan file")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("status", help="one-screen progress summary")
    p.set_defaults(func=cmd_status)

    shot = sub.add_parser("shot", help="manage the shot list").add_subparsers(dest="action", required=True, metavar="action")
    p = shot.add_parser("add", help="add a shot")
    p.add_argument("title")
    p.add_argument("--pose", default="")
    p.add_argument("--angle", default="")
    p.add_argument("--lens", default="")
    p.add_argument("--minutes", type=_shot_minutes, default=15)
    p.add_argument("--light", choices=LIGHTS, default="any", help="which light this shot needs")
    p.add_argument("--ref", default="", help="reference image link or note")
    shot.add_parser("list", help="show all shots")
    p = shot.add_parser("done", help="mark shots done")
    _add_ids(p, "mark as not done instead")
    p = shot.add_parser("rm", help="remove shots")
    _add_ids(p)
    sub.choices["shot"].set_defaults(func=cmd_shot)

    gear = sub.add_parser("gear", help="manage the gear and costume checklist").add_subparsers(dest="action", required=True, metavar="action")
    p = gear.add_parser("add", help="add an item")
    p.add_argument("name")
    p.add_argument("--category", choices=GEAR_CATEGORIES, default="other")
    p.add_argument("--qty", type=_positive_int, default=1)
    gear.add_parser("list", help="show the checklist")
    p = gear.add_parser("pack", help="tick items as packed")
    _add_ids(p, "mark as not packed instead")
    p = gear.add_parser("rm", help="remove items")
    _add_ids(p)
    sub.choices["gear"].set_defaults(func=cmd_gear)

    budget = sub.add_parser("budget", help="track costs").add_subparsers(dest="action", required=True, metavar="action")
    p = budget.add_parser("add", help="add an expense")
    p.add_argument("label")
    p.add_argument("amount", help="e.g. 300k, 1.5jt, 2500000")
    p.add_argument("--paid", action="store_true", help="already paid")
    budget.add_parser("list", help="show expenses and totals")
    p = budget.add_parser("pay", help="mark expenses paid")
    _add_ids(p, "mark as unpaid instead")
    p = budget.add_parser("rm", help="remove expenses")
    _add_ids(p)
    sub.choices["budget"].set_defaults(func=cmd_budget)

    p = sub.add_parser("sun", help="golden hour, blue hour, sunrise and sunset")
    p.add_argument("--date", help="YYYY-MM-DD (default: the plan's date)")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--tz")
    p.set_defaults(func=cmd_sun)

    p = sub.add_parser("schedule", help="build a shoot-day timeline around the light")
    _add_session_options(p)
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("export", help="write a Markdown call sheet")
    p.add_argument("--out", help="file to write (default: print to the screen)")
    _add_session_options(p)
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("serve", help="open the web dashboard in your browser")
    p.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this computer only)")
    p.add_argument("--port", type=int, default=8765, help="port to listen on (default: 8765)")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    p.set_defaults(func=cmd_serve)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args, resolve_path(args.file))
    except (PlanError, ValueError, OverflowError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
