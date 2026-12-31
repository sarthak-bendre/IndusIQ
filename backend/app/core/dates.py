"""Days. What someone typed is compared with today wherever they are; reports use the company's day."""

from datetime import date, datetime, time, timedelta, timezone

from app.db.types import utc_now

# India has one time zone and no summer time.
COMPANY_TIME = timezone(timedelta(hours=5, minutes=30))


def is_past(day: date) -> bool:
    """True once the day is over in every time zone."""
    return day < (utc_now() - timedelta(hours=12)).date()


def is_future(day: date) -> bool:
    """True while the day has not begun in any time zone."""
    return day > (utc_now() + timedelta(hours=14)).date()


def company_today() -> date:
    return utc_now().astimezone(COMPANY_TIME).date()


def start_of(day: date) -> datetime:
    """The moment the day begins for the company."""
    return datetime.combine(day, time(), COMPANY_TIME)


def first_of_month(day: date, months: int = 0) -> date:
    """The first day of that month, or of the month so many months later or earlier."""
    years, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(years, month + 1, 1)


def months_between(first: date, last: date) -> list[date]:
    """The first day of every month that the days touch."""
    count = (last.year - first.year) * 12 + last.month - first.month
    return [first_of_month(first, months) for months in range(count + 1)]
