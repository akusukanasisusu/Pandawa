"""Small text-formatting helpers shared by the CLI and the exporter."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from .models import Plan
from .money import format_amount


def hhmm(moment: Optional[datetime]) -> str:
    return moment.strftime("%H:%M") if moment else "--:--"


def window(win: Optional[Tuple[datetime, datetime]]) -> str:
    return f"{hhmm(win[0])} - {hhmm(win[1])}" if win else "n/a"


def table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    cells = [[str(c) for c in row] for row in rows]
    widths = [max([len(h)] + [len(r[i]) for r in cells]) for i, h in enumerate(headers)]
    line = lambda parts: "  ".join(p.ljust(w) for p, w in zip(parts, widths)).rstrip()  # noqa: E731
    out: List[str] = [line(list(headers)), line(["-" * w for w in widths])]
    out += [line(r) for r in cells]
    return "\n".join(out)


def md(text: str) -> str:
    """Escape user text so it can't break a Markdown table or inject HTML."""
    for char, safe in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "\\|")):
        text = text.replace(char, safe)
    return text


def box(done: bool) -> str:
    return "[x]" if done else "[ ]"


def money(plan: Plan, value: int) -> str:
    return format_amount(value, plan.currency)


def budget_summary(plan: Plan) -> Tuple[int, int, int, int]:
    """(planned, paid, still_to_pay, remaining_of_budget)."""
    planned = sum(e.amount for e in plan.expenses)
    paid = sum(e.amount for e in plan.expenses if e.paid)
    remaining = plan.budget - planned if plan.budget else 0
    return planned, paid, planned - paid, remaining
