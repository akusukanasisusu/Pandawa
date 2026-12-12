"""Build a shoot-day timeline that puts each shot in the light it asked for."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Tuple

from .models import Plan, Shot
from .sun import SunTimes

SESSIONS = ("evening", "morning")


@dataclass
class Slot:
    start: datetime
    end: datetime
    label: str
    kind: str  # travel | prep | shoot | wrap | light

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


def _minutes(value: int) -> timedelta:
    return timedelta(minutes=value)


def _lay_out(shots: List[Shot], start: datetime) -> Tuple[List[Slot], datetime]:
    slots: List[Slot] = []
    cursor = start
    for shot in shots:
        end = cursor + _minutes(shot.minutes)
        slots.append(Slot(cursor, end, f"#{shot.id} {shot.title}", "shoot"))
        cursor = end
    return slots, cursor


def build_schedule(
    plan: Plan,
    sun: SunTimes,
    session: str = "evening",
    prep: int = 90,
    travel: int = 0,
    wrap: int = 30,
    buffer: int = 10,
) -> Tuple[List[Slot], List[str]]:
    """Return (timeline, warnings) for the shots that aren't done yet."""
    if session not in SESSIONS:
        raise ValueError(f"session must be one of {', '.join(SESSIONS)}")
    pending = [s for s in plan.shots if not s.done]
    if not pending:
        raise ValueError("no pending shots to schedule. Add some with: pandawa shot add \"Title\"")

    golden = sun.golden_evening if session == "evening" else sun.golden_morning
    blue = sun.blue_evening if session == "evening" else sun.blue_morning
    if golden is None or blue is None:
        raise ValueError("the sun doesn't cross golden hour on this date and place; try a different date")

    by_light = {light: [s for s in pending if s.light == light] for light in ("any", "golden", "blue")}
    warnings: List[str] = []
    slots: List[Slot] = []

    if session == "evening":
        # Any-light shots first, ending just before golden hour; golden hour, then blue hour.
        any_total = sum(s.minutes for s in by_light["any"])
        if by_light["golden"]:
            any_start = golden[0] - _minutes(buffer + any_total) if by_light["any"] else golden[0]
        else:
            any_start = golden[0]
        any_slots, any_end = _lay_out(by_light["any"], any_start)
        golden_slots, golden_end = _lay_out(by_light["golden"], max(golden[0], any_end))
        blue_slots, blue_end = _lay_out(by_light["blue"], max(blue[0], golden_end))
        slots += any_slots + golden_slots + blue_slots
    else:
        blue_slots, blue_end = _lay_out(by_light["blue"], blue[0])
        golden_slots, golden_end = _lay_out(by_light["golden"], max(golden[0], blue_end))
        if by_light["blue"] or by_light["golden"]:
            any_start = max(blue_end, golden_end) + _minutes(buffer)
        else:
            any_start = golden[0]
        any_slots, any_end = _lay_out(by_light["any"], any_start)
        slots += blue_slots + golden_slots + any_slots

    last_end = max(s.end for s in slots)
    if by_light["golden"] and golden_end > golden[1]:
        over = int((golden_end - golden[1]).total_seconds() // 60)
        warnings.append(f"golden-hour shots run {over} min past the golden hour window. Trim shots or move some to 'any' light.")
    if by_light["blue"] and blue_end > blue[1]:
        over = int((blue_end - blue[1]).total_seconds() // 60)
        warnings.append(f"blue-hour shots run {over} min past the blue hour window. Trim shots or move some to 'any' light.")
    if session == "evening" and last_end > blue[1]:
        warnings.append("you'd still be shooting after it's fully dark. Bring a light, or cut shots.")
    first_start = min(s.start for s in slots)
    prep_start = first_start - _minutes(prep)
    if travel:
        slots.append(Slot(prep_start - _minutes(travel), prep_start, "Travel to location", "travel"))
    slots.append(Slot(prep_start, first_start, "Makeup, wig and costume check", "prep"))
    slots.append(Slot(last_end, last_end + _minutes(wrap), "Wrap up, pack gear, thank the team", "wrap"))

    if session == "evening":
        markers = [
            (golden[0], "Golden hour starts"),
            (sun.sunset, "Sunset"),
            (golden[1], "Golden hour ends, blue hour starts"),
            (blue[1], "Blue hour ends (dark)"),
        ]
    else:
        markers = [
            (blue[0], "Blue hour starts"),
            (blue[1], "Blue hour ends, golden hour starts"),
            (sun.sunrise, "Sunrise"),
            (golden[1], "Golden hour ends"),
        ]
    window_start = min(s.start for s in slots)
    window_end = max(s.end for s in slots)
    for moment, label in markers:
        if moment is not None and window_start <= moment <= window_end:
            slots.append(Slot(moment, moment, label, "light"))

    order = {"travel": 0, "prep": 1, "light": 2, "shoot": 3, "wrap": 4}
    slots.sort(key=lambda s: (s.start, order[s.kind]))
    return slots, warnings
