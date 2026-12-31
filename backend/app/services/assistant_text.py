"""Reads a question without the language model.

The model may pick a wrong word or make one up. So a name only counts if the question contains it, and
dates are worked out here.
"""

import re
from datetime import date, timedelta

from app.core.dates import first_of_month
from app.schemas.analytics import Period

# Requests to do something

POLITE = r"(?:(?:please|kindly|now|just|can you|could you|will you|would you|i want you to)\s+)*"
ACTIONS = (
    "accept|activate|add|adjust|approve|buy|cancel|confirm|create|deactivate|delete|edit|email|insert|modify|"
    "pay|receive|reject|remove|rename|reserve|reset|send|submit|transfer|update"
)
# Also the first word of some questions: "Order value last month?"
MAYBE_ACTIONS = "book|change|close|increase|issue|make|move|order|place|raise|reduce|set"
SOMETHING = r"(?:\d|(?:a|an|the|all|another|it|more|my|our|some|that|this)\b|p[orp]-)"
REQUEST = re.compile(
    rf"{POLITE}(?:(?:{ACTIONS})\s|(?:{MAYBE_ACTIONS})\s+{SOMETHING})(?!up\b)", re.IGNORECASE
)


def asks_to_act(question: str) -> bool:
    """ "Approve PR-0003" and "Can you cancel PO-0002?", but not "Order value last month?" """
    return bool(REQUEST.match(tidy(question)))


# Names

# These say what kind of thing is meant, not which one. The factory makes pumps, so "pump" is no material.
GENERAL = frozenset(
    "a above all an any below best critical dead deliveries delivery excess for good goods in inventory "
    "is item items late level low material materials my new no none of old on open order orders our part "
    "parts plan plans po point price prices product production products pump pumps purchase quality "
    "reorder requisition requisitions safety score scores slow spend spending spent stock store supplier "
    "suppliers the thing things under unused vendor vendors warehouse warehouses which worst".split()
)


# Letters, a hyphen, and a digit somewhere behind it.
CODE = re.compile(r"(?<![\w-])[a-z]{2,}-(?=[\w.-]*\d)[\w-]+(?:\.\d+)?", re.IGNORECASE)
DOCUMENT = re.compile(r"\b(?:PR|PO|PP|GR|GRN)-\d+\b", re.IGNORECASE)


def tidy(text: str) -> str:
    return " ".join(text.split())


def name_in(question: str, name: str | None) -> str | None:
    """The name, if the question really contains it and it names something."""
    name = tidy(name or "").strip(" .,?!'\"")
    if not name or not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", tidy(question), re.IGNORECASE):
        return None
    words = [word for word in name.split() if word.lower() not in GENERAL]
    return " ".join(words) or None


def code_in(question: str) -> str | None:
    """A material code, such as BRG-6205. The model sometimes overlooks one."""
    codes = [found[0] for found in CODE.finditer(question) if not DOCUMENT.fullmatch(found[0])]
    return codes[0] if codes else None


def document_in(question: str) -> str | None:
    """The number of a requisition, an order, a delivery or a plan."""
    found = DOCUMENT.search(question)
    return found[0].upper() if found else None


def search_words(name: str) -> list[str]:
    """ "ball bearings" finds what contains "ball" and "bearing"."""
    words = re.findall(r"[\w./]+", name.lower())
    return [word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words]


def has_words(text: str, words: list[str]) -> bool:
    """Each at the beginning of a word, so that "o ring" does not find "bore" and "bearing"."""
    return all(re.search(rf"(?<!\w){re.escape(word)}", text, re.IGNORECASE) for word in words)


# Times

MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "january jan", "february feb", "march mar", "april apr", "may", "june jun", "july jul",
            "august aug", "september sep sept", "october oct", "november nov", "december dec",
        ),
        start=1,
    )
    for name in names.split()
}  # fmt: skip
SPAN = re.compile(r"\b(this|current|last|previous)\s+(week|month|quarter|(?:financial |fiscal )?year)\b")
RECENT = re.compile(r"\b(?:last|past|previous)\s+0*([1-9]\d*)\s+(day|week|month|year)s?\b")
# With a word in front, so that neither "may" nor a part number is taken for a time.
MONTH = re.compile(rf"\b(in|during|for|of|since|from)\s+({'|'.join(MONTHS)})(?:\s+(20\d\d))?\b")
AHEAD = re.compile(
    r"\b(?:tomorrow|forecast\w*|predict\w*|"
    r"(?:next|coming|upcoming)\s+(?:\w+\s+)?(?:day|week|month|quarter|year)s?)\b",
    re.IGNORECASE,
)
YEAR = re.compile(r"\b(in|during|for|of|since|from)\s+(20\d\d)\b")


def looks_ahead(question: str) -> bool:
    return bool(AHEAD.search(tidy(question)))


def period_in(question: str, today: date) -> Period | None:
    """The days that the question names, up to today. None if it names none."""
    text = tidy(question).lower()
    if found := SPAN.search(text):
        first, last = _span(found[2], today)
        if found[1] in ("last", "previous"):
            last = first - timedelta(days=1)
            first, _ = _span(found[2], last)
    elif found := RECENT.search(text):
        first, last = _days_back(min(int(found[1]), 999), found[2], today), today
    elif found := MONTH.search(text):
        month = MONTHS[found[2]]
        # Without a year, the latest one that has begun.
        year = int(found[3]) if found[3] else today.year - (month > today.month)
        first = date(year, month, 1)
        last = today if found[1] in ("since", "from") else first_of_month(first, 1) - timedelta(days=1)
    elif found := YEAR.search(text):
        first = date(int(found[2]), 1, 1)
        last = today if found[1] in ("since", "from") else date(int(found[2]), 12, 31)
    elif re.search(r"\byesterday\b", text):
        first = last = today - timedelta(days=1)
    elif re.search(r"\btoday\b", text):
        first = last = today
    else:
        return None
    # A time that has not begun yet keeps its days. The caller says that nothing is known about it.
    return Period(from_date=first, to_date=min(last, today) if first <= today else last)


def _span(name: str, day: date) -> tuple[date, date]:
    """The week, month, quarter or year that the day is in."""
    if name == "week":
        monday = day - timedelta(days=day.weekday())
        return monday, monday + timedelta(days=6)
    if name == "month":
        first, months = first_of_month(day), 1
    elif name == "quarter":
        first, months = first_of_month(day, -((day.month - 1) % 3)), 3
    elif name == "year":
        first, months = date(day.year, 1, 1), 12
    else:  # The financial year begins in April.
        first, months = date(day.year - (day.month < 4), 4, 1), 12
    return first, first_of_month(first, months) - timedelta(days=1)


def _days_back(count: int, unit: str, today: date) -> date:
    """So that the last 7 days are 7 days, with today."""
    if unit in ("day", "week"):
        return today - timedelta(days=count * (7 if unit == "week" else 1) - 1)
    months = count * (12 if unit == "year" else 1)
    first = first_of_month(today, -months)
    end_of_month = (first_of_month(first, 1) - timedelta(days=1)).day
    return first.replace(day=min(today.day, end_of_month)) + timedelta(days=1)
