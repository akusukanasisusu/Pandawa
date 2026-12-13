"""Plain data classes for a shoot plan."""

from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Type, TypeVar

LIGHTS = ("any", "golden", "blue")
GEAR_CATEGORIES = ("costume", "camera", "props", "makeup", "other")

MAX_MINUTES = 24 * 60
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")

T = TypeVar("T")


@dataclass
class Shot:
    id: int
    title: str
    pose: str = ""
    angle: str = ""
    lens: str = ""
    minutes: int = 15
    light: str = "any"  # any | golden | blue
    ref: str = ""
    done: bool = False


@dataclass
class GearItem:
    id: int
    name: str
    category: str = "other"
    qty: int = 1
    packed: bool = False


@dataclass
class Expense:
    id: int
    label: str
    amount: int
    paid: bool = False


@dataclass
class Plan:
    name: str
    date: str  # ISO yyyy-mm-dd
    location: str
    lat: float
    lon: float
    tz: str
    character: str = ""
    budget: int = 0
    currency: str = "IDR"
    shots: List[Shot] = field(default_factory=list)
    gear: List[GearItem] = field(default_factory=list)
    expenses: List[Expense] = field(default_factory=list)

    @property
    def day(self) -> dt.date:
        return dt.date.fromisoformat(self.date)

    def next_id(self, items: List[Any]) -> int:
        return max((item.id for item in items), default=0) + 1

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Plan":
        if not isinstance(data, dict):
            raise ValueError("the plan must be a JSON object")
        data = dict(data)
        lists = [data.pop(key, []) for key in ("shots", "gear", "expenses")]
        if not all(isinstance(items, list) for items in lists):
            raise ValueError("shots, gear and expenses must be lists")
        base = _build(cls, data)
        base.shots = [_build(Shot, d) for d in lists[0]]
        base.gear = [_build(GearItem, d) for d in lists[1]]
        base.expenses = [_build(Expense, d) for d in lists[2]]
        dt.date.fromisoformat(base.date)
        if not (-90 <= base.lat <= 90 and -180 <= base.lon <= 180):
            raise ValueError("latitude must be -90..90 and longitude -180..180")
        for shot in base.shots:
            if shot.light not in LIGHTS:
                raise ValueError(f"shot light must be one of {', '.join(LIGHTS)}, not {shot.light!r}")
            if not 0 < shot.minutes <= MAX_MINUTES:
                raise ValueError(f"shot minutes must be 1..{MAX_MINUTES}")
        return base


def _check(name: str, kind: str, value: Any) -> Any:
    """Check a loaded value against its field type, and strip control characters from text."""
    if kind == "str" and isinstance(value, str):
        return _CONTROL.sub(" ", value)
    if kind == "bool" and isinstance(value, bool):
        return value
    if kind == "int" and type(value) is int:
        return value
    if kind == "float" and type(value) in (int, float) and math.isfinite(value):
        return value
    raise ValueError(f"{name!r} must be of type {kind}")


def _build(cls: Type[T], data: Any) -> T:
    if not isinstance(data, dict):
        raise ValueError(f"each {cls.__name__} must be a JSON object")
    kinds = {f.name: str(f.type) for f in fields(cls)}  # type: ignore[arg-type]
    clean = {k: _check(k, kinds[k], v) for k, v in data.items() if k in kinds}
    return cls(**clean)  # type: ignore[call-arg]
