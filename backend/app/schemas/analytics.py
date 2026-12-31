"""Requests and responses for the dashboard, the reports and the supplier scores."""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import Depends, Query
from pydantic import BaseModel, Field

from app.core.dates import company_today, first_of_month, is_future
from app.core.errors import invalid_field
from app.schemas.common import AsText, Money, Quantity, SearchText
from app.schemas.master_data import Unit
from app.schemas.orders import OrderStatus

# May be below zero, unlike Money.
Difference = Annotated[Decimal, AsText]
Percent = Annotated[Decimal, Field(ge=0, le=100), AsText]
Number = Annotated[Decimal, AsText]

MOST_DAYS = 3 * 366


class Period(BaseModel):
    """Both days belong to it."""

    from_date: date
    to_date: date

    @property
    def days(self) -> int:
        return (self.to_date - self.from_date).days + 1


def usual_period(to_date: date | None = None) -> Period:
    """This month so far, and the five months before it."""
    to_date = to_date or company_today()
    return Period(from_date=first_of_month(to_date, -5), to_date=to_date)


def read_period(
    from_date: Annotated[date | None, Query(alias="from", description="The first day")] = None,
    to_date: Annotated[date | None, Query(alias="to", description="The last day. Normally today.")] = None,
) -> Period:
    usual = usual_period(to_date)
    period = Period(from_date=from_date or usual.from_date, to_date=usual.to_date)
    if is_future(period.to_date):
        raise invalid_field("to", "This date is in the future.")
    if period.days < 1:
        raise invalid_field("from", "The first day must be before the last day.")
    if period.days > MOST_DAYS:
        raise invalid_field("from", "Choose at most three years.")
    return period


PeriodDep = Annotated[Period, Depends(read_period)]


# Stock


class LowStock(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    quantity_on_hand: Quantity
    quantity_reserved: Quantity
    quantity_available: Quantity
    low_stock_level: Quantity = Field(description="The reorder level or, without one, the safety stock")


class ValueAt(BaseModel):
    day: date = Field(description="The value is that of the end of this day")
    value: Money


class NamedAmount(BaseModel):
    name: str
    amount: Money


class InventoryReport(Period):
    """Quantities at today's standard cost, so a change in value is always a change in stock."""

    stock_value: Money = Field(description="At the end of the last day")
    opening_value: Money = Field(description="When the first day began")
    average_value: Money = Field(description="Of the opening value and the values by month")
    used_value: Money = Field(description="What was issued from stock in the period")
    turnover: Number | None = Field(description="How often the average stock was used up in the period")
    days_of_stock: Number | None = Field(description="How long the average stock lasts at this use")
    value_by_month: list[ValueAt] = Field(description="At the end of each month and of the last day")
    by_category: list[NamedAmount]
    by_warehouse: list[NamedAmount]


class StockedMaterial(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    category: str
    unit: Unit
    quantity: Quantity
    standard_cost: Money
    value: Money


# Spending


class MonthAmount(BaseModel):
    month: date = Field(description="Its first day")
    amount: Money


class SupplierAmount(NamedAmount):
    supplier_id: int


class ProcurementReport(Period):
    """Goods count on the day they arrived, once they were accepted."""

    spend: Money
    order_count: int = Field(description="Orders that accepted goods came from")
    price_variance: Difference = Field(description="Paid above the standard cost. Below zero, it was saved.")
    by_month: list[MonthAmount]
    by_supplier: list[SupplierAmount]
    by_category: list[NamedAmount]


class PurchaseFilter(BaseModel):
    supplier_id: int | None = None
    category: str | None = Field(None, max_length=60)
    search: SearchText = None


class InspectedGoods(BaseModel):
    """One inspected line of a delivery.

    The value divided by the quantity is the price, so whoever may not see prices gets no quantity.
    """

    receipt_item_id: int
    receipt_id: int
    receipt_number: str
    received_on: date
    po_id: int
    po_number: str
    supplier_id: int
    supplier_name: str
    material_id: int
    material_code: str
    material_name: str
    category: str
    unit: Unit
    accepted_percent: Percent
    accepted_quantity: Quantity | None
    rejected_quantity: Quantity | None
    reason: str | None = Field(description="Why something was rejected")
    unit_price: Money | None
    price_variance: Difference | None
    spend: Money | None


# Supplier scores


class ScoreWeights(BaseModel):
    delivery: Percent
    quality: Percent
    cost: Percent
    reliability: Percent


class SupplierScore(BaseModel):
    """Each part is from 0 to 100, and empty if there is nothing to judge it by."""

    supplier_id: int
    supplier_name: str
    supplier_is_active: bool
    score: Percent | None = Field(description="Empty with too few orders to judge")
    delivery: Percent | None = Field(description="Orders that had arrived completely by the agreed day")
    quality: Percent | None = Field(description="Accepted goods, out of all that were inspected, by value")
    cost: Percent | None = Field(description="Standard cost, out of the price paid. At most 100.")
    reliability: Percent | None = Field(description="What arrived, out of what was ordered, by value")
    orders_due: int = Field(description="Orders whose agreed day is in the period and has come")
    orders_on_time: int
    lines_inspected: int = Field(description="Delivered lines that quality and cost are worked out from")


class ScoreReport(Period):
    weights: ScoreWeights
    orders_needed: int = Field(description="With fewer orders due, a supplier gets no score")
    suppliers: list[SupplierScore] = Field(description="Those with orders or deliveries, best first")


class SupplierPerformance(Period, SupplierScore):
    weights: ScoreWeights
    orders_needed: int


class DueOrder(BaseModel):
    po_id: int
    number: str
    status: OrderStatus
    expected_date: date
    last_received_on: date | None = Field(description="When goods last arrived")
    is_complete: bool
    is_on_time: bool
    arrived_percent: Percent = Field(description="What arrived, out of what was ordered, by value")


# The dashboard


class Dashboard(Period):
    """What the role may not look into is empty. The dates are those of the on-time deliveries."""

    to_approve: int | None = None
    to_inspect: int | None = None
    shortages: int | None = None
    low_stock: int | None = None
    late_orders: int | None = None
    open_orders: int | None = None
    stock_value: Money | None = None
    month_from: date = Field(description="The first day of this month")
    month_spend: Money | None = None
    spend_by_month: list[MonthAmount] | None = None
    orders_due: int | None = None
    orders_on_time: int | None = None
    on_time_percent: Percent | None = None
