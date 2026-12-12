"""Plain data classes for a shoot plan."""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Type, TypeVar

LIGHTS = ("any", "golden", "blue")
GEAR_CATEGORIES = ("costume", "camera", "props", "makeup", "other")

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
        data = dict(data)
        shots = [_build(Shot, d) for d in data.pop("shots", [])]
        gear = [_build(GearItem, d) for d in data.pop("gear", [])]
        expenses = [_build(Expense, d) for d in data.pop("expenses", [])]
        base = _build(cls, data)
        base.shots, base.gear, base.expenses = shots, gear, expenses
        return base


def _build(cls: Type[T], data: Dict[str, Any]) -> T:
    known = {f.name for f in fields(cls)}  # type: ignore[arg-type]
    return cls(**{k: v for k, v in data.items() if k in known})  # type: ignore[call-arg]
