"""The dashboard and the reports.

Money in stock is quantity times standard cost. Spending is what was accepted times the price on the
order, on the day it arrived. A card on the dashboard counts exactly what the page behind it lists.
"""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Row, Select
from sqlalchemy.orm import Session

from app.core.csv_file import to_csv
from app.core.dates import first_of_month, months_between, start_of
from app.core.permissions import SEES_SUPPLIER_PRICE, PermissionCode
from app.repositories import analytics, goods_receipts, purchase_orders, requisitions
from app.repositories.records import fetch_rows
from app.schemas.analytics import (
    Dashboard,
    InspectedGoods,
    InventoryReport,
    LowStock,
    MonthAmount,
    NamedAmount,
    Period,
    ProcurementReport,
    PurchaseFilter,
    StockedMaterial,
    SupplierAmount,
    ValueAt,
    usual_period,
)
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.orders import GoodsReceiptFilter, GoodsReceiptStatus, OrderFilter
from app.schemas.requisitions import RequisitionFilter
from app.services import records, shortages, supplier_scores
from app.services.supplier_scores import percent
from app.services.suppliers import SUPPLIER

NOTHING = Decimal(0)
ONE_DAY = timedelta(days=1)
APPROVES = (PermissionCode.REQUISITION_APPROVE, PermissionCode.REQUISITION_APPROVE_HIGH_VALUE)
# The same people who may open the list of orders.
FOLLOWS_ORDERS = (
    PermissionCode.REQUISITION_CREATE,
    *APPROVES,
    PermissionCode.PURCHASE_ORDER_MANAGE,
    PermissionCode.STOCK_MOVE,
)
ONE_ROW = PageRequest(page=1, page_size=1)


def get_dashboard(session: Session, user: CurrentUser) -> Dashboard:
    period = usual_period()
    month = Period(from_date=first_of_month(period.to_date), to_date=period.to_date)
    figures = {}
    # Counted by the same query that fills the list, so the two cannot differ.
    if user.can(*APPROVES):
        mine = RequisitionFilter(waiting_for_me=True)
        _, figures["to_approve"] = requisitions.search(session, ONE_ROW, mine, user.user_id)
    if user.can(PermissionCode.STOCK_MOVE):
        waiting = GoodsReceiptFilter(status=GoodsReceiptStatus.PENDING_INSPECTION)
        _, figures["to_inspect"] = goods_receipts.search(session, ONE_ROW, waiting)
    if user.can(PermissionCode.SHORTAGE_VIEW):
        figures["shortages"] = shortages.list_shortages(session, ONE_ROW).total
    if user.can(PermissionCode.STOCK_VIEW):
        _, figures["low_stock"] = analytics.low_stock(session, ONE_ROW)
    if user.can(*FOLLOWS_ORDERS):
        _, figures["late_orders"] = purchase_orders.search(session, ONE_ROW, OrderFilter(late=True))
        _, figures["open_orders"] = purchase_orders.search(session, ONE_ROW, OrderFilter(status="open"))
    if user.can(PermissionCode.SPEND_VIEW):
        figures["stock_value"] = analytics.stock_value_now(session)
        figures["month_spend"] = analytics.spend_totals(session, month).spend
        figures["spend_by_month"] = _spend_by_month(session, period)
    if user.can(PermissionCode.SUPPLIER_VIEW_SCORES):
        suppliers = analytics.orders_by_supplier(session, period)
        due = sum(row.orders_due for row in suppliers)
        on_time = sum(row.orders_on_time for row in suppliers)
        figures |= {"orders_due": due, "orders_on_time": on_time, "on_time_percent": percent(on_time, due)}
    return Dashboard(**dict(period), month_from=month.from_date, **figures)


# Stock


def list_low_stock(session: Session, page: PageRequest) -> Page[LowStock]:
    rows, total = analytics.low_stock(session, page)
    return to_page([LowStock(**row._mapping) for row in rows], total, page)


def get_inventory_report(session: Session, period: Period) -> InventoryReport:
    # The value at the end of a day is the value when the next one begins.
    month_ends = [first_of_month(month, 1) for month in months_between(period.from_date, period.to_date)]
    last_days = [day - ONE_DAY for day in month_ends[:-1]] + [period.to_date]
    start, *ends = [start_of(period.from_date), *(start_of(day + ONE_DAY) for day in last_days)]
    opening, *values = analytics.stock_values(session, [start, *ends])
    average = _rounded(sum([opening, *values], NOTHING) / (len(values) + 1), "0.01")
    used = analytics.used_value(session, start, ends[-1])
    return InventoryReport(
        **dict(period),
        stock_value=values[-1],
        opening_value=opening,
        average_value=average,
        used_value=used,
        turnover=_rounded(used / average, "0.01") if average else None,
        days_of_stock=_rounded(average * period.days / used, "0.1") if used else None,
        value_by_month=[
            ValueAt(day=day, value=value) for day, value in zip(last_days, values, strict=True)
        ],
        by_category=_named(analytics.stock_value_by_category(session, ends[-1])),
        by_warehouse=_named(analytics.stock_value_by_warehouse(session, ends[-1])),
    )


def list_stocked_materials(
    session: Session, period: Period, category: str | None, page: PageRequest
) -> Page[StockedMaterial]:
    rows, total = fetch_rows(session, _stocked_materials(period, category), page)
    return to_page([StockedMaterial(**row._mapping) for row in rows], total, page)


def export_stocked_materials(session: Session, period: Period, category: str | None) -> str:
    header = ("Material", "Name", "Category", "Quantity", "Unit", "Standard cost", "Value")
    rows = session.execute(_stocked_materials(period, category))
    return to_csv(
        header,
        (
            (r.material_code, r.material_name, r.category, r.quantity, r.unit, r.standard_cost, r.value)
            for r in rows
        ),
    )


def _stocked_materials(period: Period, category: str | None) -> Select:
    return analytics.stocked_materials(start_of(period.to_date + ONE_DAY), category)


# Spending


def get_procurement_report(session: Session, period: Period) -> ProcurementReport:
    totals = analytics.spend_totals(session, period)
    return ProcurementReport(
        **dict(period),
        **totals._mapping,
        by_month=_spend_by_month(session, period),
        by_supplier=[
            SupplierAmount(**row._mapping) for row in analytics.spend_by_supplier(session, period)
        ],
        by_category=_named(analytics.spend_by_category(session, period)),
    )


def list_purchases(
    session: Session, user: CurrentUser, period: Period, filters: PurchaseFilter, page: PageRequest
) -> Page[InspectedGoods]:
    """The accepted goods that the spending is made of."""
    rows, total = fetch_rows(session, analytics.inspected_goods(period, filters), page)
    return to_page([_goods_out(row, user) for row in rows], total, page)


def list_goods_of_supplier(
    session: Session, user: CurrentUser, supplier_id: int, period: Period, page: PageRequest
) -> Page[InspectedGoods]:
    """What the quality and cost scores are made of."""
    records.find(session, SUPPLIER, supplier_id)
    query = analytics.inspected_goods(period, PurchaseFilter(supplier_id=supplier_id), with_rejected=True)
    rows, total = fetch_rows(session, query, page)
    return to_page([_goods_out(row, user) for row in rows], total, page)


def export_purchases(session: Session, user: CurrentUser, period: Period, filters: PurchaseFilter) -> str:
    header = (
        "Arrived", "Delivery", "Order", "Supplier", "Material", "Name", "Category",
        "Accepted", "Rejected", "Unit", "Price", "Above standard cost", "Value",
    )  # fmt: skip
    goods = (_goods_out(row, user) for row in session.execute(analytics.inspected_goods(period, filters)))
    return to_csv(
        header,
        (
            (
                g.received_on, g.receipt_number, g.po_number, g.supplier_name, g.material_code,
                g.material_name, g.category, g.accepted_quantity, g.rejected_quantity, g.unit,
                g.unit_price, g.price_variance, g.spend,
            )
            for g in goods
        ),
    )  # fmt: skip


def export_scores(session: Session, period: Period) -> str:
    header = (
        "Supplier", "Score", "Delivery", "Quality", "Cost", "Reliability",
        "Orders due", "Orders on time", "Delivered lines inspected", "From", "To",
    )  # fmt: skip
    report = supplier_scores.list_scores(session, period)
    return to_csv(
        header,
        (
            (
                s.supplier_name, s.score, s.delivery, s.quality, s.cost, s.reliability,
                s.orders_due, s.orders_on_time, s.lines_inspected, report.from_date, report.to_date,
            )
            for s in report.suppliers
        ),
    )  # fmt: skip


def _spend_by_month(session: Session, period: Period) -> list[MonthAmount]:
    """A month without spending is 0, not a gap."""
    amounts = analytics.spend_by_month(session, period)
    return [
        MonthAmount(month=month, amount=amounts.get(month, NOTHING))
        for month in months_between(period.from_date, period.to_date)
    ]


def _goods_out(row: Row, user: CurrentUser) -> InspectedGoods:
    sees_price = user.can(*SEES_SUPPLIER_PRICE)
    has_standard = row.standard_value is not None
    return InspectedGoods(
        receipt_item_id=row.receipt_item_id,
        receipt_id=row.receipt_id,
        receipt_number=f"GR-{row.receipt_id:04d}",
        received_on=row.received_on,
        po_id=row.po_id,
        po_number=f"PO-{row.po_id:04d}",
        supplier_id=row.supplier_id,
        supplier_name=row.supplier_name,
        material_id=row.material_id,
        material_code=row.material_code,
        material_name=row.material_name,
        category=row.category,
        unit=row.unit,
        accepted_percent=percent(row.accepted_quantity, row.quantity),
        accepted_quantity=row.accepted_quantity if sees_price else None,
        rejected_quantity=row.rejected_quantity if sees_price else None,
        reason=row.reason,
        unit_price=row.unit_price if sees_price else None,
        price_variance=row.spend - row.standard_value if sees_price and has_standard else None,
        spend=row.spend if sees_price or user.can(PermissionCode.SPEND_VIEW) else None,
    )


def _named(rows: list[Row]) -> list[NamedAmount]:
    return [NamedAmount(**row._mapping) for row in rows]


def _rounded(value: Decimal, step: str) -> Decimal:
    return value.quantize(Decimal(step), ROUND_HALF_UP)
