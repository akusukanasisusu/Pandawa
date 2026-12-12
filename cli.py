"""The `pandawa` command-line interface (standard library only)."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Callable, List, Optional, Sequence

from . import __version__, starter
from .export import render_markdown
from .fmt import box, budget_summary, hhmm, money, table, window
from .models import GEAR_CATEGORIES, LIGHTS, Expense, GearItem, Plan, Shot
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


def _find(items: Sequence, item_id: int, noun: str):
    for item in items:
        if item.id == item_id:
            return item
    raise ValueError(f"no {noun} with id {item_id}")


def _remove(items: List, ids: Sequence[int], noun: str) -> None:
    for item_id in ids:
        items.remove(_find(items, item_id, noun))


# ---------------------------------------------------------------- commands

def cmd_init(args: argparse.Namespace, path: Path) -> None:
    if path.exists() and not args.force:
        raise PlanError(f"{path} already exists (use --force to overwrite it)")
    lat, lon, tz = args.lat, args.lon, args.tz
    if lat is None or lon is None:
        city = lookup(args.location)
        if not city:
            raise ValueError(f"don't know {args.location!r}. Pass --lat and --lon (and --tz), or use a known city")
        lat, lon = city[0], city[1]
        tz = tz or city[2]
    tz = tz or "Asia/Jakarta"
    get_tz(tz)  # fail early on a bad timezone
    day = _date(args.date) if args.date else date.today()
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
