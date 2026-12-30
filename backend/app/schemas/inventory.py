"""Requests and responses for stock."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.schemas.common import AsText, PositiveQuantity, Quantity, SearchText, optional_text, text
from app.schemas.master_data import Unit


class MovementType(StrEnum):
    RECEIPT = "receipt"
    ISSUE = "issue"
    TRANSFER_OUT = "transfer_out"
    TRANSFER_IN = "transfer_in"
    ADJUSTMENT = "adjustment"


# The limit catches slips of the finger and keeps balances far below what the column can hold.
MAX_QUANTITY = 999_999_999
MovedQuantity = Annotated[PositiveQuantity, Field(le=MAX_QUANTITY)]
CountedQuantity = Annotated[Quantity, Field(le=MAX_QUANTITY)]
BalanceSort = Literal["material_code", "-material_code", "warehouse_code", "-warehouse_code"]


class StockAction(BaseModel):
    """What every stock action needs."""

    material_id: int
    reason: text(200)
    reference: optional_text(60) = Field(None, description="A document number, such as Challan 118")


class ReceiptCreate(StockAction):
    warehouse_id: int
    quantity: MovedQuantity


class IssueCreate(StockAction):
    warehouse_id: int
    quantity: MovedQuantity


class TransferCreate(StockAction):
    from_warehouse_id: int
    to_warehouse_id: int
    quantity: MovedQuantity


class AdjustmentCreate(StockAction):
    warehouse_id: int
    counted_quantity: CountedQuantity
    expected_quantity: Quantity = Field(
        description="The balance the person saw while counting. If it has changed, count again."
    )


class MovementOut(BaseModel):
    movement_id: int
    created_at: datetime
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    warehouse_id: int
    warehouse_code: str
    movement_type: MovementType
    quantity: Annotated[Decimal, AsText] = Field(description="Negative when stock went out")
    balance_after: Quantity
    other_warehouse_code: str | None = Field(description="The other side of a transfer")
    reason: str
    reference_type: str | None
    reference_id: str | None
    user_name: str


class StockChange(BaseModel):
    """The movements one action wrote: two for a transfer, otherwise one."""

    movements: list[MovementOut]


class BalanceOut(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    warehouse_is_active: bool
    quantity_on_hand: Quantity
    quantity_reserved: Quantity
    quantity_available: Quantity


class ReservationOut(BaseModel):
    plan_id: int
    plan_number: str
    start_date: date
    warehouse_code: str
    quantity: Quantity


class MaterialStock(BaseModel):
    """One material in every warehouse that has held it."""

    quantity_on_hand: Quantity
    quantity_available: Quantity
    is_below_safety_stock: bool
    warehouses: list[BalanceOut]
    reservations: list[ReservationOut] = Field(description="Which production plans hold some of it")


class MovementFilter(BaseModel):
    search: SearchText = None
    material_id: int | None = None
    warehouse_id: int | None = None
    movement_type: MovementType | None = None
    created_from: AwareDatetime | None = None
    created_before: AwareDatetime | None = None
