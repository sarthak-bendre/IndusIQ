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
from app.core.dates import company_today, first_of_month, start_of
from app.core.errors import first_line
from app.core.permissions import PermissionCode
from app.db.session import create_db_engine
from app.db.types import UtcDateTime
from app.schemas.analytics import Period, usual_period
from app.schemas.auth import CurrentUser
from app.schemas.common import PageRequest
from app.schemas.planning import IdleFilter
from app.services import analytics, app_settings, price_changes, slow_stock, supplier_scores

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

SETTING = "(SELECT TO_NUMBER(setting_value) FROM app_settings WHERE setting_name = '{name}')"
# Each material as it is today: its stock, its use, and what suppliers and plans will change. The lead time
# is that of the supplier who got the last order for it or, without one, of the cheapest.
MATERIALS = f"""
    SELECT m.*, LEAST({SETTING.format(name="usage_days")}, GREATEST(30, :today - first_day)) AS days,
           CASE WHEN m.unit IN ('pcs', 'set') THEN 0 ELSE 3 END AS places,
           on_hand + incoming - needed AS projected
    FROM (
        SELECT m.*,
            (SELECT COALESCE(SUM(i.quantity_on_hand), 0) FROM inventory i
             WHERE i.material_id = m.material_id) AS on_hand,
            (SELECT COALESCE(SUM(-s.quantity), 0) FROM stock_movements s
             WHERE s.material_id = m.material_id AND s.movement_type = 'issue'
               AND s.created_at >= :usage_moment) AS used,
            (SELECT COALESCE(TRUNC(CAST(MIN(s.created_at) AS DATE) + 5.5 / 24), DATE '1900-01-01')
             FROM stock_movements s WHERE s.material_id = m.material_id) AS first_day,
            (SELECT TRUNC(CAST(MAX(s.created_at) AS DATE) + 5.5 / 24)
             FROM stock_movements s
             WHERE s.material_id = m.material_id AND s.movement_type = 'issue') AS last_day,
            -- The oldest arrival that later ones do not fully account for. The oldest goods leave first.
            (SELECT TRUNC(CAST(MIN(a.created_at) AS DATE) + 5.5 / 24) FROM stock_movements a
             WHERE a.material_id = m.material_id AND a.movement_type IN ('receipt', 'adjustment')
               AND a.quantity > 0
               AND (SELECT SUM(i.quantity_on_hand) FROM inventory i WHERE i.material_id = m.material_id) >
                   (SELECT COALESCE(SUM(b.quantity), 0) FROM stock_movements b
                    WHERE b.material_id = m.material_id AND b.movement_type IN ('receipt', 'adjustment')
                      AND b.quantity > 0 AND (b.created_at > a.created_at
                          OR (b.created_at = a.created_at AND b.movement_id > a.movement_id)))) AS oldest_day,
            (SELECT COALESCE(SUM(GREATEST(0, l.quantity -
                 (SELECT COALESCE(SUM(q.accepted_quantity), 0) FROM quality_inspections q
                  JOIN goods_receipt_items i ON i.receipt_item_id = q.receipt_item_id
                  WHERE i.po_item_id = l.po_item_id))), 0)
             FROM po_items l JOIN purchase_orders o ON o.po_id = l.po_id
             WHERE l.material_id = m.material_id AND o.status IN ('sent', 'partially_received')) AS incoming,
            (SELECT COALESCE(SUM(r.gross_quantity - r.issued_quantity), 0) FROM material_requirements r
             JOIN production_plans p ON p.plan_id = r.plan_id
             WHERE r.material_id = m.material_id AND p.status IN ('confirmed', 'in_progress')
               AND r.gross_quantity > r.issued_quantity) AS needed,
            (SELECT COALESCE(MIN(lead_time_days) KEEP (DENSE_RANK FIRST ORDER BY
                 (SELECT MAX(o.sent_at) FROM purchase_orders o JOIN po_items l ON l.po_id = o.po_id
                  WHERE o.supplier_id = f.supplier_id AND l.material_id = f.material_id
                    AND o.status NOT IN ('draft', 'cancelled')) DESC NULLS LAST, f.unit_price, s.name), 0)
             FROM supplier_materials f JOIN suppliers s ON s.supplier_id = f.supplier_id
             WHERE f.material_id = m.material_id AND f.is_active AND s.is_active) AS lead_time
        FROM materials m
    ) m
"""
ROUNDED_UP = "CEIL(({}) * POWER(10, places)) / POWER(10, places)"
USED_IN = "used * " + SETTING + " / days"
REORDER_POINTS = f"""
    SELECT m.*, {ROUNDED_UP.format(USED_IN.format(name="order_days"))} AS one_order,
           COALESCE(reorder_level,
                    {ROUNDED_UP.format("used * lead_time / days + safety_stock")}) AS reorder_point
    FROM ({MATERIALS}) m
"""
EXCESS = f"""
    SELECT m.*, CASE WHEN :today - first_day < 30 THEN 0 ELSE GREATEST(0, on_hand - needed -
           CASE WHEN is_active THEN GREATEST(safety_stock, COALESCE(reorder_level, 0))
               + {ROUNDED_UP.format(USED_IN.format(name="excess_days"))} ELSE 0 END) END AS excess
    FROM ({MATERIALS}) m WHERE on_hand > 0
"""
# Each line of a sent order with the last order for the same material before it.
PRICES = """
    SELECT l.quantity, l.unit_price, o.sent_at, o.status,
           (SELECT MAX(e.unit_price) KEEP (DENSE_RANK LAST ORDER BY p.sent_at, p.po_id)
            FROM po_items e JOIN purchase_orders p ON p.po_id = e.po_id
            WHERE e.material_id = l.material_id AND p.status NOT IN ('draft', 'cancelled')
              AND (p.sent_at < o.sent_at OR (p.sent_at = o.sent_at AND p.po_id < o.po_id))) AS last_price
    FROM po_items l JOIN purchase_orders o ON o.po_id = l.po_id
    WHERE o.status NOT IN ('draft', 'cancelled')
"""
INCREASES = f"""
    FROM ({PRICES}) d WHERE sent_at >= :first_moment AND sent_at < :last_moment
      AND ROUND(100 * (unit_price - last_price) / last_price, 1)
          >= {SETTING.format(name="price_increase_percent")}
"""

DASHBOARD = {
    "Stock value now": """
        SELECT SUM(ROUND(i.quantity_on_hand * m.standard_cost, 4))
        FROM inventory i JOIN materials m ON m.material_id = i.material_id""",
    "Materials to reorder": f"""
        SELECT COUNT(*) FROM ({REORDER_POINTS}) d
        WHERE is_active AND projected <= reorder_point AND projected < reorder_point + one_order""",
    "Value of excess stock": f"""
        SELECT SUM(ROUND(excess * standard_cost, 4)) FROM ({EXCESS}) d""",
    "Materials with excess stock": f"SELECT COUNT(*) FROM ({EXCESS}) d WHERE excess > 0",
    "Materials with slow stock": f"""
        SELECT COUNT(*) FROM ({EXCESS}) d
        WHERE :today - GREATEST(oldest_day, COALESCE(last_day, oldest_day)) >= {SETTING.format(name="slow_days")}""",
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
    "Price increases": f"SELECT COUNT(*) {INCREASES}",
    "Extra cost of price increases": f"SELECT SUM(ROUND(quantity * (unit_price - last_price), 4)) {INCREASES}",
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
    one_row = PageRequest(page=1, page_size=1)
    idle = slow_stock.get_report(session, EVERYTHING, IdleFilter(), one_row)
    increases = price_changes.list_increases(session, period, one_row)
    days = {"first_day": period.from_date, "last_day": period.to_date, "today": company_today()}
    moments = {
        "first_moment": start_of(period.from_date),
        "last_moment": start_of(period.to_date + timedelta(days=1)),
        "usage_moment": start_of(company_today() - timedelta(days=app_settings.get(session).usage_days)),
    }
    app = {
        "Stock value now": dashboard.stock_value,
        "Materials to reorder": dashboard.to_reorder,
        "Value of excess stock": dashboard.excess_value,
        "Materials with excess stock": idle.excess_count,
        "Materials with slow stock": idle.slow_count,
        "Open orders": dashboard.open_orders,
        "Late orders": dashboard.late_orders,
        "Deliveries to inspect": dashboard.to_inspect,
        "Stock value at the start": stock.opening_value,
        "Stock value at the end": stock.stock_value,
        "Used from stock": stock.used_value,
        "Spending": spending.spend,
        "Orders with accepted goods": spending.order_count,
        "Paid above standard cost": spending.price_variance,
        "Price increases": increases.total,
        "Extra cost of price increases": increases.extra_cost,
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
