"""Prices that rose since the last order for the same material.

    increase = (new price - last price) / last price

Example: from 2,000 to 2,450 is 22.5%. It is pointed out for a person to look at, nothing more: the
market, the quality or the quantity may explain it.
"""

from collections.abc import Collection
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.core.csv_file import to_csv
from app.core.dates import start_of
from app.db.types import MONEY, utc_now
from app.models import Requisition
from app.repositories import price_changes
from app.repositories.records import fetch_rows
from app.schemas.analytics import Period
from app.schemas.common import PageRequest, to_page
from app.schemas.planning import PriceIncrease, PriceIncreaseReport
from app.schemas.requisitions import LastOrder
from app.services import app_settings


def increase_percent(new: Decimal, last: Decimal) -> Decimal:
    """Below zero if it became cheaper. Rounded like the figure in v_price_changes."""
    return (100 * (new - last) / last).quantize(Decimal("0.1"), ROUND_HALF_UP)


def last_orders(session: Session, requisition: Requisition) -> dict[int, LastOrder]:
    """By material. What was ordered after it was sent for approval is no comparison for it."""
    rows = price_changes.last_orders(
        session,
        [item.material_id for item in requisition.items],
        before=requisition.submitted_at or utc_now(),
        except_requisition_id=requisition.requisition_id,
    )
    return {
        material_id: LastOrder(
            po_id=row.po_id,
            number=_number(row.po_id),
            supplier_name=row.supplier_name,
            sent_at=row.sent_at,
            unit_price=row.unit_price,
        )
        for material_id, row in rows.items()
    }


def list_increases(session: Session, period: Period, page: PageRequest) -> PriceIncreaseReport:
    limit = app_settings.get(session).price_increase_percent
    query = _sent_in(period, limit)
    rows, total = fetch_rows(session, query, page)
    everything = query.order_by(None).subquery()
    extra_cost = session.scalar(
        select(func.coalesce(func.sum(everything.c.extra_cost), 0, type_=MONEY))
    )
    return PriceIncreaseReport(
        **dict(to_page([_to_out(row) for row in rows], total, page)),
        limit_percent=limit,
        extra_cost=extra_cost,
    )


def find_open(session: Session) -> list[PriceIncrease]:
    """On orders that have not completely arrived, so that something can still be done about them."""
    limit = app_settings.get(session).price_increase_percent
    query = price_changes.increases(limit).where(price_changes.is_open())
    return [_to_out(row) for row in session.execute(query)]


def export_increases(session: Session, period: Period) -> str:
    header = (
        "Order", "Sent", "Supplier", "Material", "Name", "Quantity", "Unit", "Price", "Last price",
        "Increase %", "Extra cost", "Last order", "Last supplier",
    )  # fmt: skip
    limit = app_settings.get(session).price_increase_percent
    return to_csv(header, _lines(_to_out(row) for row in session.execute(_sent_in(period, limit))))


def _lines(found: Collection[PriceIncrease]):
    for each in found:
        last = each.last_order
        yield (
            each.number, each.sent_at.date(), each.supplier_name, each.material_code, each.material_name,
            each.quantity, each.unit, each.unit_price, last.unit_price, each.increase_percent,
            each.extra_cost, last.number, last.supplier_name,
        )  # fmt: skip


def _sent_in(period: Period, limit: Decimal):
    days = start_of(period.from_date), start_of(period.to_date + timedelta(days=1))
    return price_changes.increases(limit).where(*price_changes.sent_between(*days))


def _to_out(row: Row) -> PriceIncrease:
    return PriceIncrease(
        **{name: getattr(row, name) for name in PriceIncrease.model_fields if name in row._mapping},
        number=_number(row.po_id),
        last_order=LastOrder(
            po_id=row.previous_po_id,
            number=_number(row.previous_po_id),
            supplier_name=row.previous_supplier_name,
            sent_at=row.previous_sent_at,
            unit_price=row.previous_price,
        ),
    )


def _number(po_id: int) -> str:
    return f"PO-{po_id:04d}"
