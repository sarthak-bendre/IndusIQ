"""Figures as people write them in India. The pages do the same in lib/format.js.

The assistant answers in sentences, so it needs its figures written out.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.common import plain_number

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def number(value: Decimal | int) -> str:
    """12,34,567.5: groups of two digits after the first three."""
    text = plain_number(Decimal(value))
    if text.startswith("-"):
        return f"-{number(-value)}"
    whole, dot, decimals = text.partition(".")
    front, last_three = whole[:-3], whole[-3:]
    pairs = [front[max(0, end - 2) : end] for end in range(len(front), 0, -2)]
    return ",".join([*reversed(pairs), last_three]) + dot + decimals


def rupees(value: Decimal) -> str:
    """For totals, where nobody needs the paise."""
    return _money(value.quantize(Decimal(1), ROUND_HALF_UP))


def price(value: Decimal) -> str:
    """With paise only if there are any."""
    text = _money(value)
    return f"{text}0" if "." in text and len(text.rpartition(".")[2]) == 1 else text


def _money(value: Decimal) -> str:
    text = number(value)
    return f"-₹{text[1:]}" if text.startswith("-") else f"₹{text}"


def quantity(value: Decimal, unit: str) -> str:
    return f"{number(value)} {unit}"


def percent(value: Decimal | None) -> str:
    return "" if value is None else f"{number(value)}%"


def day(value: date) -> str:
    return f"{value.day} {MONTHS[value.month - 1]} {value.year}"


def count(value: int, one: str, many: str | None = None) -> str:
    """1 order, 2 orders."""
    return f"{number(value)} {one if value == 1 else many or one + 's'}"
