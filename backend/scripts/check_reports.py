"""Check every figure of the dashboard and the reports against its own SQL query.

Changes nothing. The queries below read the original tables, not the views that the reports use, so a
mistake in one of the two shows up as a difference. Each can also be run by hand in any SQL program.

Without dates it checks the usual six months. For a period of your own, give its first and last day:
backend\\.venv\\Scripts\\python backend\\scripts\\check_reports.py 2026-10-01 2026-12-31
"""

import sys
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import Settings
from app.core.dates import first_of_month, start_of
from app.core.errors import first_line
from app.core.permissions import PermissionCode
from app.db.session import create_db_engine
from app.db.types import UtcDateTime
from app.schemas.analytics import Period, usual_period
from app.schemas.auth import CurrentUser
from app.services import analytics, supplier_scores

EVERYTHING = CurrentUser(
    user_id=0, name="Check", email="", role_name="", permissions=[code.value for code in PermissionCode]
)

# Orders that had to arrive in the period, and how many of their lines were not complete.
DUE_ORDERS = """
    SELECT o.po_id, o.supplier_id, o.expected_date,
           (SELECT COUNT(*) FROM po_items l
            WHERE l.po_id = o.po_id AND l.quantity >
                (SELECT COALESCE(SUM(i.quantity), 0) FROM goods_receipt_items i
                 JOIN goods_receipts r ON r.receipt_id = i.receipt_id
                 WHERE i.po_item_id = l.po_item_id AND r.received_on <= o.expected_date)) AS missing_in_time,
           (SELECT COUNT(*) FROM po_items l
            WHERE l.po_id = o.po_id AND l.quantity >
                (SELECT COALESCE(SUM(i.quantity), 0) FROM goods_receipt_items i
                 WHERE i.po_item_id = l.po_item_id)) AS missing_now
    FROM purchase_orders o
    WHERE o.status IN ('sent', 'partially_received', 'received', 'closed')
      AND o.expected_date BETWEEN :first_day AND :last_day
"""
# An order can be judged once its day is over, or everything arrived before that.
JUDGED = "(missing_now = 0 OR expected_date < TRUNC(SYS_EXTRACT_UTC(SYSTIMESTAMP)))"
GOODS = """
    FROM quality_inspections q
    JOIN goods_receipt_items i ON i.receipt_item_id = q.receipt_item_id
    JOIN goods_receipts r ON r.receipt_id = i.receipt_id
    JOIN po_items l ON l.po_item_id = i.po_item_id
    JOIN materials m ON m.material_id = l.material_id
    WHERE r.received_on BETWEEN :first_day AND :last_day
"""
STOCK_AT = """
    SELECT SUM(ROUND(s.quantity * m.standard_cost, 4)) FROM (
        SELECT material_id, warehouse_id, SUM(quantity) AS quantity FROM stock_movements
        WHERE created_at < {moment} GROUP BY material_id, warehouse_id
    ) s JOIN materials m ON m.material_id = s.material_id
"""

DASHBOARD = {
    "Stock value now": """
        SELECT SUM(ROUND(i.quantity_on_hand * m.standard_cost, 4))
        FROM inventory i JOIN materials m ON m.material_id = i.material_id""",
    "Materials low in stock": """
        SELECT COUNT(*) FROM materials m
        WHERE m.is_active AND COALESCE(m.reorder_level, m.safety_stock) > 0
          AND COALESCE(m.reorder_level, m.safety_stock) >=
              (SELECT COALESCE(SUM(i.quantity_on_hand - i.quantity_reserved), 0)
               FROM inventory i WHERE i.material_id = m.material_id)""",
    "Open orders": """
        SELECT COUNT(*) FROM purchase_orders WHERE status IN ('sent', 'partially_received')""",
    "Late orders": """
        SELECT COUNT(*) FROM purchase_orders WHERE status IN ('sent', 'partially_received')
        AND expected_date < TRUNC(SYS_EXTRACT_UTC(SYSTIMESTAMP))""",
    "Deliveries to inspect": """
        SELECT COUNT(*) FROM goods_receipts WHERE status = 'pending_inspection'""",
}
REPORTS = {
    "Stock value at the start": STOCK_AT.format(moment=":first_moment"),
    "Stock value at the end": STOCK_AT.format(moment=":last_moment"),
    "Used from stock": """
        SELECT SUM(ROUND(-s.quantity * m.standard_cost, 4))
        FROM stock_movements s JOIN materials m ON m.material_id = s.material_id
        WHERE s.movement_type = 'issue' AND s.created_at >= :first_moment AND s.created_at < :last_moment""",
    "Spending": f"SELECT SUM(ROUND(q.accepted_quantity * l.unit_price, 4)) {GOODS}",
    "Orders with accepted goods": f"SELECT COUNT(DISTINCT l.po_id) {GOODS} AND q.accepted_quantity > 0",
    "Paid above standard cost": f"""
        SELECT SUM(ROUND(q.accepted_quantity * l.unit_price, 4)
                   - ROUND(q.accepted_quantity * m.standard_cost, 4)) {GOODS} AND m.standard_cost > 0""",
    "Orders due": f"SELECT COUNT(*) FROM ({DUE_ORDERS}) d WHERE {JUDGED}",
    "Orders on time": f"SELECT COUNT(*) FROM ({DUE_ORDERS}) d WHERE {JUDGED} AND missing_in_time = 0",
}
# For one supplier each.
SCORES = {
    "delivery": f"""
        SELECT ROUND(100 * SUM(CASE WHEN missing_in_time = 0 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1)
        FROM ({DUE_ORDERS}) d WHERE {JUDGED} AND d.supplier_id = :supplier_id""",
    "quality": f"""
        SELECT ROUND(100 * SUM(ROUND(q.accepted_quantity * l.unit_price, 4))
                     / SUM(ROUND(i.quantity * l.unit_price, 4)), 1)
        {GOODS} AND l.po_id IN (SELECT po_id FROM purchase_orders WHERE supplier_id = :supplier_id)""",
    "cost": f"""
        SELECT LEAST(100, ROUND(100 * SUM(ROUND(q.accepted_quantity * m.standard_cost, 4))
                     / NULLIF(SUM(ROUND(q.accepted_quantity * l.unit_price, 4)), 0), 1))
        {GOODS} AND m.standard_cost > 0
          AND l.po_id IN (SELECT po_id FROM purchase_orders WHERE supplier_id = :supplier_id)""",
    "reliability": f"""
        SELECT ROUND(100 * SUM(ROUND(LEAST(l.quantity,
                   (SELECT COALESCE(SUM(i.quantity), 0) FROM goods_receipt_items i
                    WHERE i.po_item_id = l.po_item_id)) * l.unit_price, 4))
               / SUM(ROUND(l.quantity * l.unit_price, 4)), 1)
        FROM po_items l WHERE l.po_id IN
            (SELECT d.po_id FROM ({DUE_ORDERS}) d WHERE {JUDGED} AND d.supplier_id = :supplier_id)""",
}
WEIGHTS = "SELECT TO_NUMBER(setting_value) FROM app_settings WHERE setting_name = 'score_weight_{part}'"


class Result(NamedTuple):
    figure: str
    app: Decimal | None
    sql: Decimal | None

    @property
    def is_equal(self) -> bool:
        return self.app == self.sql


def compare(session: Session, period: Period) -> Iterator[Result]:
    dashboard = analytics.get_dashboard(session, EVERYTHING)
    stock = analytics.get_inventory_report(session, period)
    spending = analytics.get_procurement_report(session, period)
    scores = supplier_scores.list_scores(session, period)
    days = {"first_day": period.from_date, "last_day": period.to_date}
    moments = {
        "first_moment": start_of(period.from_date),
        "last_moment": start_of(period.to_date + timedelta(days=1)),
    }
    app = {
        "Stock value now": dashboard.stock_value,
        "Materials low in stock": dashboard.low_stock,
        "Open orders": dashboard.open_orders,
        "Late orders": dashboard.late_orders,
        "Deliveries to inspect": dashboard.to_inspect,
        "Stock value at the start": stock.opening_value,
        "Stock value at the end": stock.stock_value,
        "Used from stock": stock.used_value,
        "Spending": spending.spend,
        "Orders with accepted goods": spending.order_count,
        "Paid above standard cost": spending.price_variance,
        "Orders due": sum(supplier.orders_due for supplier in scores.suppliers),
        "Orders on time": sum(supplier.orders_on_time for supplier in scores.suppliers),
    }
    for figure, query in (DASHBOARD | REPORTS).items():
        yield Result(figure, _number(app[figure]), _run(session, query, **days, **moments) or Decimal(0))
    month = {"first_day": first_of_month(dashboard.to_date), "last_day": dashboard.to_date}
    spent = _run(session, REPORTS["Spending"], **month) or Decimal(0)
    yield Result("Spending this month", _number(dashboard.month_spend), spent)

    weights = {part: _run(session, WEIGHTS.format(part=part)) for part in SCORES}
    for supplier in scores.suppliers:
        parts = {}
        for part, query in SCORES.items():
            parts[part] = _run(session, query, **days, supplier_id=supplier.supplier_id)
            yield Result(f"{supplier.supplier_name}: {part}", getattr(supplier, part), parts[part])
        known = {part: value for part, value in parts.items() if value is not None}
        used = sum(weights[part] for part in known)
        score = None
        if supplier.orders_due >= supplier_scores.ORDERS_NEEDED and used:
            total = sum(weights[part] * value for part, value in known.items())
            score = _run(session, "SELECT ROUND(:total / :used, 1) FROM dual", total=total, used=used)
        yield Result(f"{supplier.supplier_name}: score", supplier.score, score)


def _run(session: Session, query: str, **values) -> Decimal | None:
    """Only the values that the query mentions, and each moment in UTC, as the database stores it."""
    used = {
        name: UtcDateTime().process_bind_param(value, None) if name.endswith("moment") else value
        for name, value in values.items()
        if f":{name}" in query
    }
    return _number(session.scalar(text(query), used))


def _number(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def main() -> int:
    try:
        days = [date.fromisoformat(argument) for argument in sys.argv[1:]]
        period = Period(from_date=days[0], to_date=days[1]) if days else usual_period()
    except (ValueError, IndexError):
        print("Give two days, such as 2026-10-01 2026-12-31.", file=sys.stderr)
        return 1
    try:
        with Session(create_db_engine(Settings())) as session:
            results = list(compare(session, period))
    except SQLAlchemyError as error:
        print(f"Database error: {first_line(error)}", file=sys.stderr)
        return 1
    print(f"From {period.from_date} to {period.to_date}\n")
    print(f"{'Figure':<54}{'App':>16}{'SQL':>16}")
    for result in results:
        mark = "" if result.is_equal else "   DIFFERENT"
        print(f"{result.figure:<54}{_shown(result.app):>16}{_shown(result.sql):>16}{mark}")
    wrong = sum(not result.is_equal for result in results)
    print(f"\n{wrong} of {len(results)} differ." if wrong else f"\nOK: all {len(results)} figures match.")
    return 1 if wrong else 0


def _shown(value: Decimal | None) -> str:
    return "none" if value is None else f"{value.normalize():,f}"


if __name__ == "__main__":
    sys.exit(main())
