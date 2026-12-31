"""How well a supplier has done, from 0 to 100.

    delivery     orders that had arrived completely by the agreed day / orders due
    quality      accepted / inspected
    cost         standard cost / price paid, at most 100
    reliability  arrived / ordered

    score = each part times its weight, added up and divided by the weights that were used

All but the first are worked out by value, because pieces and kilograms cannot be added up. A part that
nothing is known about is left out, and the others count for more. With few orders, one late lorry would
decide everything, so there is no score at all.

A score supports a decision. It does not make one, so the parts, the number of orders and the dates are
always shown with it.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.models import Supplier
from app.repositories import analytics
from app.schemas.analytics import (
    DueOrder,
    Period,
    ScoreReport,
    ScoreWeights,
    SupplierPerformance,
    SupplierScore,
)
from app.schemas.common import Page, PageRequest, to_page
from app.services import app_settings, records
from app.services.suppliers import SUPPLIER

ORDERS_NEEDED = 3
PARTS = tuple(ScoreWeights.model_fields)
NOTHING = Decimal(0)


# The calculations


def percent(part: Decimal | int, whole: Decimal | int) -> Decimal | None:
    """With one decimal, and never above 100. None if there is nothing to compare with."""
    if not whole:
        return None
    exact = Decimal(100) * part / whole
    return min(Decimal(100), exact).quantize(Decimal("0.1"), ROUND_HALF_UP)


@dataclass(frozen=True)
class Facts:
    """What is on record about one supplier in one period."""

    orders_due: int = 0
    orders_on_time: int = 0
    ordered_value: Decimal = NOTHING
    arrived_value: Decimal = NOTHING
    lines_inspected: int = 0
    inspected_value: Decimal = NOTHING
    accepted_value: Decimal = NOTHING
    standard_value: Decimal = NOTHING
    compared_spend: Decimal = NOTHING

    def parts(self) -> dict[str, Decimal | None]:
        return {
            "delivery": percent(self.orders_on_time, self.orders_due),
            "quality": percent(self.accepted_value, self.inspected_value),
            "cost": percent(self.standard_value, self.compared_spend),
            "reliability": percent(self.arrived_value, self.ordered_value),
        }


def score_of(facts: Facts, weights: ScoreWeights) -> Decimal | None:
    """Uses the rounded parts, so that people can check the score with what they see."""
    if facts.orders_due < ORDERS_NEEDED:
        return None
    known = {name: part for name, part in facts.parts().items() if part is not None}
    used = sum(getattr(weights, name) for name in known)
    if not used:
        return None
    total = sum(getattr(weights, name) * part for name, part in known.items())
    return (total / used).quantize(Decimal("0.1"), ROUND_HALF_UP)


# Reading


def list_scores(session: Session, period: Period) -> ScoreReport:
    weights = get_weights(session)
    facts = _facts(session, period)
    scores = [
        _score_out(supplier, facts[supplier.supplier_id], weights)
        for supplier in analytics.suppliers(session, list(facts))
    ]
    scores.sort(key=lambda each: (each.score is None, -(each.score or 0), each.supplier_name.lower()))
    return ScoreReport(**dict(period), weights=weights, orders_needed=ORDERS_NEEDED, suppliers=scores)


def get_performance(session: Session, supplier_id: int, period: Period) -> SupplierPerformance:
    supplier = records.find(session, SUPPLIER, supplier_id)
    weights = get_weights(session)
    facts = _facts(session, period, supplier_id).get(supplier_id, Facts())
    score = _score_out(supplier, facts, weights)
    return SupplierPerformance(**dict(period), **dict(score), weights=weights, orders_needed=ORDERS_NEEDED)


def list_due_orders(
    session: Session, supplier_id: int, period: Period, page: PageRequest
) -> Page[DueOrder]:
    records.find(session, SUPPLIER, supplier_id)
    rows, total = analytics.due_orders(session, period, supplier_id, page)
    orders = [
        DueOrder(
            po_id=row.po_id,
            number=f"PO-{row.po_id:04d}",
            status=row.status,
            expected_date=row.expected_date,
            last_received_on=row.last_received_on,
            is_complete=row.is_complete,
            is_on_time=row.is_on_time,
            arrived_percent=percent(row.arrived_value, row.ordered_value) or 0,
        )
        for row in rows
    ]
    return to_page(orders, total, page)


def get_weights(session: Session) -> ScoreWeights:
    settings = app_settings.get(session)
    return ScoreWeights(**{part: getattr(settings, f"score_weight_{part}") for part in PARTS})


def _facts(session: Session, period: Period, supplier_id: int | None = None) -> dict[int, Facts]:
    found: dict[int, dict] = {}
    for query in (analytics.orders_by_supplier, analytics.goods_by_supplier):
        for row in query(session, period, supplier_id):
            values = dict(row._mapping)
            found.setdefault(values.pop("supplier_id"), {}).update(values)
    return {key: Facts(**values) for key, values in found.items()}


def _score_out(supplier: Supplier, facts: Facts, weights: ScoreWeights) -> SupplierScore:
    return SupplierScore(
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.name,
        supplier_is_active=supplier.is_active,
        score=score_of(facts, weights),
        **facts.parts(),
        orders_due=facts.orders_due,
        orders_on_time=facts.orders_on_time,
        lines_inspected=facts.lines_inspected,
    )
