"""Responses for reorder suggestions, slow and excess stock, price increases and alerts."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import Difference, Money, Page, Quantity, SearchText
from app.schemas.master_data import Unit
from app.schemas.requisitions import LastOrder


class ReorderAdvice(BaseModel):
    """The whole calculation, so that everyone can check it by hand."""

    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    on_hand_quantity: Quantity
    incoming_quantity: Quantity = Field(description="What suppliers still owe on sent orders")
    needed_quantity: Quantity = Field(description="What confirmed plans still need")
    projected_quantity: Difference = Field(description="In stock + incoming - needed")
    used_quantity: Quantity = Field(description="Issued from stock during the days counted")
    days_counted: int
    daily_use: Quantity = Field(description="Used quantity / days counted, rounded")
    lead_time_days: int | None = Field(description="Empty if no supplier sells it")
    safety_stock: Quantity
    reorder_point: Quantity = Field(description="Daily use x lead time + safety stock, or typed in")
    is_manual: bool = Field(description="The reorder point was typed in on the material")
    order_days: int = Field(description="How many days of use an order adds to the reorder point")
    target_quantity: Quantity = Field(description="Reorder point + the use of the order days")
    is_due: bool = Field(description="The projected stock is down to the reorder point")
    days_left: int | None = Field(description="How long the projected stock lasts. Empty without any use.")
    requested_quantity: Quantity = Field(description="On requisitions, but not ordered yet")
    suggested_quantity: Quantity = Field(description="In full packs, and at least the minimum order")
    supplier_id: int | None = Field(description="Got the last order for it, or else the cheapest")
    supplier_name: str | None
    min_order_quantity: Quantity | None
    pack_size: Quantity | None
    unit_price: Money | None
    value: Money | None


class IdleFilter(BaseModel):
    show: Literal["all", "slow", "excess"] = "all"
    search: SearchText = None


class IdleStock(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    category: str
    unit: Unit
    on_hand_quantity: Quantity
    oldest_on: date = Field(description="Since when the oldest of it is here, if the oldest is used first")
    last_used_on: date | None
    used_quantity: Quantity = Field(description="Issued from stock during the days counted")
    days_counted: int
    is_slow: bool
    kept_quantity: Quantity = Field(description="Safety stock + needed by plans + the use of the excess days")
    excess_quantity: Quantity
    stock_value: Money | None
    excess_value: Money | None


class AgeGroup(BaseModel):
    from_days: int
    to_days: int | None = Field(description="Empty for the oldest group")
    value: Money


class IdleStockReport(Page[IdleStock]):
    """The figures cover all of it, whatever the list is filtered by."""

    slow_count: int
    excess_count: int
    slow_days: int
    excess_days: int
    slow_value: Money | None = Field(description="What all slow stock is worth")
    excess_value: Money | None = Field(description="What all excess is worth")
    by_age: list[AgeGroup] | None = Field(description="What all stock is worth, by how long it is here")


class PriceIncrease(BaseModel):
    po_item_id: int
    po_id: int
    number: str
    sent_at: datetime
    supplier_id: int
    supplier_name: str
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    quantity: Quantity
    unit_price: Money
    increase_percent: Difference
    extra_cost: Difference = Field(description="Quantity x the difference in price")
    last_order: LastOrder


class PriceIncreaseReport(Page[PriceIncrease]):
    limit_percent: Difference = Field(description="Smaller increases are not listed")
    extra_cost: Money = Field(description="Of all listed increases together")


class AlertKind(StrEnum):
    SHORTAGE = "shortage"
    REORDER = "reorder"
    LATE_ORDER = "late_order"
    APPROVAL = "approval"
    PRICE_INCREASE = "price_increase"


class AlertOut(BaseModel):
    alert_id: int
    kind: AlertKind
    raised_at: datetime
    is_new: bool = Field(description="This person has not opened the list since it was raised")
    details: dict[str, Any] = Field(description="The figures to show. They depend on the kind.")


class AlertCount(BaseModel):
    total: int
    new: int


class AlertsSeen(BaseModel):
    alert_id: int = Field(ge=0, description="The newest alert that was on the page")
