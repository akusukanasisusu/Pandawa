"""Parse and format money the way people actually type it ("300k", "1.5jt", "Rp 2.500.000")."""

from __future__ import annotations

import re

_AMOUNT = re.compile(r"^(?:rp\.?\s*)?([0-9][0-9.,]*)\s*(k|rb|ribu|m|jt|juta)?$", re.IGNORECASE)
_GROUPED = re.compile(r"^\d{1,3}([.,]\d{3})+$")
MAX_AMOUNT = 10**15
_MULTIPLIER = {"k": 1_000, "rb": 1_000, "ribu": 1_000, "m": 1_000_000, "jt": 1_000_000, "juta": 1_000_000}


def parse_amount(text: str) -> int:
    """Parse an amount, rejecting absurdly large ones. See `_parse` for the formats."""
    if len(str(text)) > 40:
        raise ValueError("amount is too long")
    value = _parse(text)
    if value > MAX_AMOUNT:
        raise ValueError(f"amount {text!r} is too large")
    return value


def _parse(text: str) -> int:
    """Return whole currency units.

    Suffixes: k/rb/ribu = thousand, m/jt/juta = million. With a suffix, "." or ","
    is a decimal point ("1.5jt"). Without one, they are thousands separators
    ("1.500.000").
    """
    raw = str(text).strip()
    match = _AMOUNT.match(raw)
    if not match:
        raise ValueError(f"can't read amount {text!r} (try 300k, 1.5jt or 2500000)")
    number, suffix = match.group(1), match.group(2)
    if suffix:
        try:
            value = float(number.replace(",", ".")) * _MULTIPLIER[suffix.lower()]
        except ValueError:
            raise ValueError(f"can't read amount {text!r}") from None
        return int(round(value))
    if _GROUPED.match(number):
        return int(number.replace(".", "").replace(",", ""))
    if number.isdigit():
        return int(number)
    raise ValueError(f"can't read amount {text!r} (try 300k, 1.5jt or 2500000)")


def format_amount(value: int, currency: str = "IDR") -> str:
    sign = "-" if value < 0 else ""
    digits = f"{abs(value):,}"
    if currency.upper() == "IDR":
        return f"{sign}Rp {digits.replace(',', '.')}"
    return f"{sign}{currency} {digits}"
