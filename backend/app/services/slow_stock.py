"""Stock that lies still, and stock that is more than anyone needs.

    slow: in stock for 90 days, and nothing was used in that time
    kept on purpose = safety stock + needed by confirmed plans + the use of 180 days
    excess = in stock - kept on purpose, and never below 0

The two are not the same. A spare part that is hardly ever used is slow, but as long as there is no more
of it than its safety stock, it is there on purpose. The settings hold the number of days.
"""

from collections import defaultdict
from collections.abc import Collection
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.csv_file import to_csv
from app.core.dates import company_today
from app.core.permissions import SEES_STANDARD_COST
from app.repositories import stock_facts as ages
from app.schemas.app_settings import AppSettings
from app.schemas.auth import CurrentUser
from app.schemas.common import PageRequest, to_page
from app.schemas.planning import AgeGroup, IdleFilter, IdleStock, IdleStockReport
from app.services import app_settings, stock_facts
from app.services.stock_facts import NEW_DAYS, NOTHING, StockFacts, company_day, round_up

# The last day of each age group. What is older belongs to the last one.
AGE_LIMITS = (30, 90, 180)

# The calculations


def kept_quantity(facts: StockFacts, excess_days: int) -> Decimal:
    material = facts.material
    # Someone who typed in a reorder level wants at least that much in stock.
    level = max(material.safety_stock, material.reorder_level or NOTHING)
    # Nobody buys a deactivated material again, so nothing of it is kept for later.
    if not material.is_active:
        return facts.needed
    return level + facts.needed + round_up(facts.use_in(excess_days), material.unit)


def is_new(facts: StockFacts, today: date) -> bool:
    return facts.first_moved_on is None or (today - facts.first_moved_on).days < NEW_DAYS


def excess_quantity(facts: StockFacts, excess_days: int, today: date) -> Decimal:
    if is_new(facts, today):
        return NOTHING
    return max(NOTHING, facts.on_hand - kept_quantity(facts, excess_days))


def is_slow(last_used_on: date | None, oldest_on: date, slow_days: int, today: date) -> bool:
    """oldest_on: when the oldest goods in stock arrived. What came yesterday has not been lying there
    for long, even if nobody has used the material for years."""
    return (today - max(oldest_on, last_used_on or oldest_on)).days >= slow_days


# Reading


def get_report(
    session: Session, user: CurrentUser, filters: IdleFilter, page: PageRequest
) -> IdleStockReport:
    settings = app_settings.get(session)
    today = company_today()
    all_facts = [facts for facts in stock_facts.load(session, settings.usage_days) if facts.on_hand > 0]
    arrivals = _arrivals(session, all_facts)
    found = _idle(all_facts, settings, today, arrivals)
    listed = [each for each in found if _matches(each, filters)]
    shown = listed[page.offset : page.offset + page.page_size]
    sees_value = user.can(*SEES_STANDARD_COST)
    return IdleStockReport(
        **dict(to_page([each if sees_value else _without_value(each) for each in shown], len(listed), page)),
        slow_count=sum(each.is_slow for each in found),
        excess_count=sum(each.excess_quantity > 0 for each in found),
        slow_days=settings.slow_days,
        excess_days=settings.excess_days,
        slow_value=_sum(each.stock_value for each in found if each.is_slow) if sees_value else None,
        excess_value=_sum(each.excess_value for each in found) if sees_value else None,
        by_age=_by_age(all_facts, arrivals, today) if sees_value else None,
    )


def excess_value(session: Session) -> Decimal:
    """What all stock beyond need is worth. The dashboard shows it."""
    settings = app_settings.get(session)
    today = company_today()
    return _sum(
        _value(excess_quantity(facts, settings.excess_days, today), facts)
        for facts in stock_facts.load(session, settings.usage_days)
    )


def export(session: Session, user: CurrentUser, filters: IdleFilter) -> str:
    settings = app_settings.get(session)
    all_facts = [facts for facts in stock_facts.load(session, settings.usage_days) if facts.on_hand > 0]
    found = _idle(all_facts, settings, company_today(), _arrivals(session, all_facts))
    sees_value = user.can(*SEES_STANDARD_COST)
    header = (
        "Material", "Name", "Category", "Unit", "In stock", "Oldest since", "Last used", "Slow",
        "Kept on purpose", "Excess", "Stock value", "Excess value",
    )  # fmt: skip
    return to_csv(
        header,
        (
            (
                e.material_code, e.material_name, e.category, e.unit, e.on_hand_quantity, e.oldest_on,
                e.last_used_on, "yes" if e.is_slow else "no", e.kept_quantity, e.excess_quantity,
                e.stock_value, e.excess_value,
            )
            for e in (each if sees_value else _without_value(each) for each in found)
            if _matches(e, filters)
        ),
    )  # fmt: skip


def _idle(
    all_facts: Collection[StockFacts], settings: AppSettings, today: date, arrivals: dict[int, list]
) -> list[IdleStock]:
    """What is slow or in excess. The most expensive excess first, then the most expensive stock."""
    found = []
    for facts in all_facts:
        material = facts.material
        oldest_on = company_day(arrivals[material.material_id][0].arrived_at)
        excess = excess_quantity(facts, settings.excess_days, today)
        slow = is_slow(facts.last_used_on, oldest_on, settings.slow_days, today)
        if not excess and not slow:
            continue
        found.append(
            IdleStock(
                material_id=material.material_id,
                material_code=material.material_code,
                material_name=material.material_name,
                category=material.category,
                unit=material.unit,
                on_hand_quantity=facts.on_hand,
                oldest_on=oldest_on,
                last_used_on=facts.last_used_on,
                used_quantity=facts.used,
                days_counted=facts.days_counted,
                is_slow=slow,
                kept_quantity=kept_quantity(facts, settings.excess_days),
                excess_quantity=excess,
                stock_value=_value(facts.on_hand, facts),
                excess_value=_value(excess, facts),
            )
        )
    found.sort(key=lambda each: (-each.excess_value, -each.stock_value, each.material_code))
    return found


def _arrivals(session: Session, all_facts: Collection[StockFacts]) -> dict[int, list]:
    arrivals = defaultdict(list)
    for arrival in ages.arrivals_in_stock(session, [facts.material.material_id for facts in all_facts]):
        arrivals[arrival.material_id].append(arrival)
    return arrivals


def _by_age(all_facts: Collection[StockFacts], arrivals: dict[int, list], today: date) -> list[AgeGroup]:
    values = [NOTHING] * (len(AGE_LIMITS) + 1)
    for facts in all_facts:
        for arrival in arrivals[facts.material.material_id]:
            age = (today - company_day(arrival.arrived_at)).days
            values[sum(age > limit for limit in AGE_LIMITS)] += _value(arrival.quantity, facts)
    starts = (0, *(limit + 1 for limit in AGE_LIMITS))
    return [
        AgeGroup(from_days=start, to_days=end, value=value)
        for start, end, value in zip(starts, (*AGE_LIMITS, None), values, strict=True)
    ]


def _matches(each: IdleStock, filters: IdleFilter) -> bool:
    if filters.search:
        wanted = filters.search.lower()
        if wanted not in each.material_code.lower() and wanted not in each.material_name.lower():
            return False
    return {"slow": each.is_slow, "excess": each.excess_quantity > 0}.get(filters.show, True)


def _without_value(each: IdleStock) -> IdleStock:
    return each.model_copy(update={"stock_value": None, "excess_value": None})


def _value(quantity: Decimal, facts: StockFacts) -> Decimal:
    return (quantity * facts.material.standard_cost).quantize(Decimal("0.0001"))


def _sum(values) -> Decimal:
    return sum(values, NOTHING)
