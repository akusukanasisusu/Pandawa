"""Render the plan as a Markdown call sheet you can share with your photographer."""

from __future__ import annotations

from typing import List

from .fmt import box, budget_summary, hhmm, money, window
from .models import Plan
from .schedule import Slot
from .sun import SunTimes


def render_markdown(plan: Plan, sun: SunTimes, slots: List[Slot], warnings: List[str], session: str) -> str:
    lines: List[str] = [f"# {plan.name}", ""]
    lines.append(f"- **Date:** {plan.day.strftime('%A, %d %B %Y')}")
    lines.append(f"- **Location:** {plan.location} ({plan.lat:.4f}, {plan.lon:.4f}), timezone {plan.tz}")
    if plan.character:
        lines.append(f"- **Character / concept:** {plan.character}")
    if plan.budget:
        lines.append(f"- **Budget:** {money(plan, plan.budget)}")
    lines += ["", "## Light", ""]
    lines.append(f"- Sunrise {hhmm(sun.sunrise)}, sunset {hhmm(sun.sunset)}")
    lines.append(f"- Morning golden hour: {window(sun.golden_morning)}")
    lines.append(f"- Evening golden hour: {window(sun.golden_evening)}")
    lines.append(f"- Evening blue hour: {window(sun.blue_evening)}")

    lines += ["", f"## Timeline ({session} session)", ""]
    lines += ["| Time | Duration | What |", "|---|---|---|"]
    for slot in slots:
        duration = f"{slot.minutes} min" if slot.minutes else ""
        label = f"*{slot.label}*" if slot.kind == "light" else slot.label
        lines.append(f"| {hhmm(slot.start)} | {duration} | {label} |")
    for warning in warnings:
        lines += ["", f"> **Heads up:** {warning}"]

    lines += ["", "## Shot list", ""]
    if plan.shots:
        lines += ["| | # | Shot | Light | Min | Pose | Angle | Lens |", "|---|---|---|---|---|---|---|---|"]
        for s in plan.shots:
            lines.append(
                f"| {box(s.done)} | {s.id} | {s.title} | {s.light} | {s.minutes} | {s.pose} | {s.angle} | {s.lens} |"
            )
    else:
        lines.append("_No shots yet._")

    lines += ["", "## Gear and costume checklist", ""]
    if plan.gear:
        for item in plan.gear:
            qty = f" x{item.qty}" if item.qty != 1 else ""
            lines.append(f"- {box(item.packed)} {item.name}{qty} ({item.category})")
    else:
        lines.append("_No gear yet._")

    lines += ["", "## Budget", ""]
    if plan.expenses:
        lines += ["| | Item | Amount |", "|---|---|---|"]
        for e in plan.expenses:
            lines.append(f"| {box(e.paid)} | {e.label} | {money(plan, e.amount)} |")
        planned, paid, to_pay, remaining = budget_summary(plan)
        lines += ["", f"Planned {money(plan, planned)}, paid {money(plan, paid)}, still to pay {money(plan, to_pay)}."]
        if plan.budget:
            lines.append(f"Budget left: {money(plan, remaining)}.")
    else:
        lines.append("_No expenses yet._")
    return "\n".join(lines) + "\n"
