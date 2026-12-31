"""Figures for the dashboard, the reports and the supplier scores."""

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, Row, Select, case, func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.db.types import MONEY, QUANTITY, utc_now
from app.models import Material, StockMovement, Supplier, Warehouse
from app.models.reporting import INSPECTED_GOODS, MATERIAL_STOCK, ORDER_DELIVERIES
from app.repositories.records import contains_text, fetch_rows
from app.schemas.analytics import Period, PurchaseFilter
from app.schemas.common import PageRequest
from app.schemas.inventory import MovementType

GOODS = INSPECTED_GOODS.c
ORDERS = ORDER_DELIVERIES.c
STOCK = MATERIAL_STOCK.c


def _total(amount, type_=MONEY):
    return func.coalesce(func.sum(amount), 0, type_=type_)


# Stock


def stock_value_now(session: Session) -> Decimal:
    return session.scalar(select(_total(STOCK.stock_value)))


def _balances(*moments: datetime):
    """The balance of each material in each warehouse at each moment, as columns q0, q1 and so on."""
    quantities = [
        func.sum(
            case((StockMovement.created_at < moment, StockMovement.quantity), else_=0), type_=QUANTITY
        ).label(f"q{index}")
        for index, moment in enumerate(moments)
    ]
    return (
        select(StockMovement.material_id, StockMovement.warehouse_id, *quantities)
        .where(StockMovement.created_at < max(moments))
        .group_by(StockMovement.material_id, StockMovement.warehouse_id)
        .subquery()
    )


def _value(quantity):
    return func.round(quantity * Material.standard_cost, 4)


def stock_values(session: Session, moments: Sequence[datetime]) -> list[Decimal]:
    """What all stock was worth at each moment."""
    balances = _balances(*moments)
    totals = [_total(_value(balances.c[f"q{index}"])) for index in range(len(moments))]
    query = select(*totals).join_from(balances, Material, Material.material_id == balances.c.material_id)
    return list(session.execute(query).one())


def stock_value_by_category(session: Session, moment: datetime) -> list[Row]:
    return _stock_value_by(session, moment, Material.category)


def stock_value_by_warehouse(session: Session, moment: datetime) -> list[Row]:
    return _stock_value_by(session, moment, Warehouse.warehouse_name)


def _stock_value_by(session: Session, moment: datetime, name) -> list[Row]:
    balances = _balances(moment)
    amount = _total(_value(balances.c.q0)).label("amount")
    query = (
        select(name.label("name"), amount)
        .select_from(balances)
        .join(Material, Material.material_id == balances.c.material_id)
        .join(Warehouse, Warehouse.warehouse_id == balances.c.warehouse_id)
        .group_by(name)
        .having(amount != 0)
        .order_by(amount.desc(), name)
    )
    return list(session.execute(query))


def stocked_materials(moment: datetime, category: str | None = None) -> Select:
    """What was in stock, the most valuable first."""
    balances = _balances(moment)
    value = _total(_value(balances.c.q0)).label("value")
    quantity = func.sum(balances.c.q0, type_=QUANTITY).label("quantity")
    columns = (
        Material.material_id,
        Material.material_code,
        Material.material_name,
        Material.category,
        Material.unit,
        Material.standard_cost,
    )
    query = (
        select(*columns, quantity, value)
        .join(balances, balances.c.material_id == Material.material_id)
        .group_by(*columns)
        .having(quantity != 0)
        .order_by(value.desc(), Material.material_code)
    )
    return query.where(Material.category == category) if category else query


def used_value(session: Session, start: datetime, end: datetime) -> Decimal:
    """What was issued from stock. Transfers and corrected counts are no use."""
    return session.scalar(
        select(_total(_value(-StockMovement.quantity)))
        .join(StockMovement.material)
        .where(
            StockMovement.movement_type == MovementType.ISSUE,
            StockMovement.created_at >= start,
            StockMovement.created_at < end,
        )
    )


# Spending


def _arrived_in(period: Period):
    return GOODS.received_on.between(period.from_date, period.to_date)


def spend_totals(session: Session, period: Period) -> Row:
    """spend, order_count and price_variance. Goods without a standard cost have no variance."""
    query = select(
        _total(GOODS.spend).label("spend"),
        func.count(case((GOODS.accepted_quantity > 0, GOODS.po_id)).distinct()).label("order_count"),
        _total(GOODS.spend - GOODS.standard_value).label("price_variance"),
    )
    return session.execute(query.where(_arrived_in(period))).one()


def spend_by_month(session: Session, period: Period) -> dict[date, Decimal]:
    """By the first day of the month. A month without spending is missing."""
    # Not a bind parameter: Oracle would not see that both places say the same.
    month = func.trunc(GOODS.received_on, literal_column("'MM'"), type_=Date)
    query = select(month, _total(GOODS.spend)).where(_arrived_in(period)).group_by(month)
    return {day: amount for day, amount in session.execute(query)}


def spend_by_supplier(session: Session, period: Period) -> list[Row]:
    amount = _total(GOODS.spend).label("amount")
    query = (
        select(Supplier.supplier_id, Supplier.name, amount)
        .join(INSPECTED_GOODS, GOODS.supplier_id == Supplier.supplier_id)
        .where(_arrived_in(period))
        .group_by(Supplier.supplier_id, Supplier.name)
        .having(amount != 0)
        .order_by(amount.desc(), Supplier.name)
    )
    return list(session.execute(query))


def spend_by_category(session: Session, period: Period) -> list[Row]:
    amount = _total(GOODS.spend).label("amount")
    query = (
        select(Material.category.label("name"), amount)
        .join(INSPECTED_GOODS, GOODS.material_id == Material.material_id)
        .where(_arrived_in(period))
        .group_by(Material.category)
        .having(amount != 0)
        .order_by(amount.desc(), Material.category)
    )
    return list(session.execute(query))


def spend_by_goods(
    session: Session, period: Period, supplier_ids: Sequence[int] | None, material_ids: Sequence[int] | None
) -> list[Row]:
    """What was spent on each material at each supplier. None means all of them."""
    query = (
        select(
            Supplier.name.label("supplier_name"),
            Material.material_code,
            Material.material_name,
            _total(GOODS.spend).label("amount"),
        )
        .join(Supplier, Supplier.supplier_id == GOODS.supplier_id)
        .join(Material, Material.material_id == GOODS.material_id)
        .where(_arrived_in(period), GOODS.accepted_quantity > 0)
        .group_by(Supplier.name, Material.material_code, Material.material_name)
    )
    if supplier_ids is not None:
        query = query.where(GOODS.supplier_id.in_(supplier_ids))
    if material_ids is not None:
        query = query.where(GOODS.material_id.in_(material_ids))
    return list(session.execute(query))


def inspected_goods(period: Period, filters: PurchaseFilter, *, with_rejected: bool = False) -> Select:
    """One row for each delivered line, the latest first. Lines without anything accepted cost nothing."""
    query = (
        select(
            *(GOODS[name] for name in ("receipt_item_id", "receipt_id", "received_on", "po_id", "reason")),
            *(GOODS[name] for name in ("quantity", "accepted_quantity", "rejected_quantity")),
            *(GOODS[name] for name in ("unit_price", "spend", "standard_value")),
            Supplier.supplier_id,
            Supplier.name.label("supplier_name"),
            Material.material_id,
            Material.material_code,
            Material.material_name,
            Material.category,
            Material.unit,
            Material.standard_cost,
        )
        .join(Supplier, Supplier.supplier_id == GOODS.supplier_id)
        .join(Material, Material.material_id == GOODS.material_id)
        .where(_arrived_in(period))
        .order_by(GOODS.received_on.desc(), GOODS.receipt_item_id.desc())
    )
    if not with_rejected:
        query = query.where(GOODS.accepted_quantity > 0)
    if filters.supplier_id is not None:
        query = query.where(GOODS.supplier_id == filters.supplier_id)
    if filters.category:
        query = query.where(Material.category == filters.category)
    if filters.search:
        columns = (Supplier.name, Material.material_code, Material.material_name)
        query = query.where(contains_text(filters.search, *columns))
    return query


# Suppliers


def _due_in(period: Period):
    """An order can be judged once its day is over, or everything arrived before that."""
    return (
        ORDERS.expected_date.between(period.from_date, period.to_date),
        or_(ORDERS.expected_date < utc_now().date(), ORDERS.is_complete == 1),
    )


def orders_by_supplier(session: Session, period: Period, supplier_id: int | None = None) -> list[Row]:
    query = (
        select(
            ORDERS.supplier_id,
            func.count().label("orders_due"),
            func.sum(ORDERS.is_on_time).label("orders_on_time"),
            _total(ORDERS.ordered_value).label("ordered_value"),
            _total(ORDERS.arrived_value).label("arrived_value"),
        )
        .where(*_due_in(period))
        .group_by(ORDERS.supplier_id)
    )
    if supplier_id is not None:
        query = query.where(ORDERS.supplier_id == supplier_id)
    return list(session.execute(query))


def goods_by_supplier(session: Session, period: Period, supplier_id: int | None = None) -> list[Row]:
    """compared_spend is what was paid for the goods that have a standard cost."""
    query = (
        select(
            GOODS.supplier_id,
            func.count().label("lines_inspected"),
            _total(GOODS.inspected_value).label("inspected_value"),
            _total(GOODS.spend).label("accepted_value"),
            _total(GOODS.standard_value).label("standard_value"),
            _total(case((GOODS.standard_value.is_not(None), GOODS.spend))).label("compared_spend"),
        )
        .where(_arrived_in(period))
        .group_by(GOODS.supplier_id)
    )
    if supplier_id is not None:
        query = query.where(GOODS.supplier_id == supplier_id)
    return list(session.execute(query))


def due_orders(session: Session, period: Period, supplier_id: int, page: PageRequest) -> tuple[list[Row], int]:
    """The orders behind the delivery and reliability scores, the latest first."""
    query = (
        select(ORDER_DELIVERIES)
        .where(ORDERS.supplier_id == supplier_id, *_due_in(period))
        .order_by(ORDERS.expected_date.desc(), ORDERS.po_id.desc())
    )
    return fetch_rows(session, query, page)


def suppliers(session: Session, supplier_ids: Sequence[int]) -> list[Supplier]:
    return list(session.scalars(select(Supplier).where(Supplier.supplier_id.in_(supplier_ids))))
