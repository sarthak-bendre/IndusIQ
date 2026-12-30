"""Compare a day that someone typed with today, wherever in the world they are."""

from datetime import date, timedelta

from app.db.types import utc_now


def is_past(day: date) -> bool:
    """True once the day is over in every time zone."""
    return day < (utc_now() - timedelta(hours=12)).date()


def is_future(day: date) -> bool:
    """True while the day has not begun in any time zone."""
    return day > (utc_now() + timedelta(hours=14)).date()
