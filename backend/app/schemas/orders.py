"""Requests and responses for purchase orders, deliveries and inspections."""

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import Money, Quantity, SearchText, optional_text
from app.schemas.inventory import MovedQuantity
from app.schemas.master_data import Unit
from app.schemas.requisitions import SeenVersion, UnitPrice


class OrderStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    PARTIALLY_RECEIVED = "partially_received"
    RECEIVED = "received"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class GoodsReceiptStatus(StrEnum):
    PENDING_INSPECTION = "pending_inspection"
    COMPLETED = "completed"


OrderSort = Literal["-created_at", "created_at", "expected_date", "-expected_date"]


class OrderItemInput(BaseModel):
    req_item_id: int = Field(description="The approved line this quantity comes from")
    quantity: MovedQuantity
    unit_price: UnitPrice = Field(description="At most the approved price")


class OrderInput(BaseModel):
    supplier_id: int
    warehouse_id: int = Field(description="Where the supplier should deliver")
    expected_date: date
    note: optional_text(500) = Field(None, description="Printed on the order")
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def each_line_once(cls, items: list[OrderItemInput]) -> list[OrderItemInput]:
        if len({item.req_item_id for item in items}) < len(items):
            raise ValueError("List each line once")
        return items


class OrderCreate(OrderInput):
    requisition_id: int


class OrderUpdate(SeenVersion, OrderInput):
    """The complete new content, not only the changes."""


class EndRequest(BaseModel):
    reason: optional_text(500) = Field(
        None, description="Needed once the order was sent, unless everything arrived"
    )


class OrderFilter(BaseModel):
    search: SearchText = None
    status: OrderStatus | Literal["open"] | None = Field(
        None, description="open: the supplier has it, and something is still to come"
    )
    late: bool = Field(False, description="Only orders whose expected date has passed")
    requisition_id: int | None = None
    sort: OrderSort = "-created_at"


class OrderSummary(BaseModel):
    po_id: int
    number: str
    status: OrderStatus
    requisition_id: int
    requisition_number: str
    supplier_id: int
    supplier_name: str
    expected_date: date
    is_late: bool
    total_value: Money | None = Field(description="Empty without permission to see prices")
    materials: list[str] = Field(description="Material codes")
    created_at: datetime
    sent_at: datetime | None


class OrderItemOut(BaseModel):
    po_item_id: int
    req_item_id: int
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    quantity: Quantity
    unit_price: Money | None
    value: Money | None
    accepted_quantity: Quantity
    rejected_quantity: Quantity
    waiting_quantity: Quantity = Field(description="Arrived, but not inspected yet")
    due_quantity: Quantity = Field(description="Still to come. Rejected goods are still due.")
    receivable_quantity: Quantity = Field(
        description="The most that can be received now: what is due, plus the over-delivery that is allowed"
    )


class GoodsReceiptItemOut(BaseModel):
    receipt_item_id: int
    po_item_id: int
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    quantity: Quantity = Field(description="What arrived")
    accepted_quantity: Quantity | None = Field(description="Empty until it is inspected")
    rejected_quantity: Quantity | None
    reason: str | None = Field(description="What is wrong with the rejected goods")


class GoodsReceiptOut(BaseModel):
    receipt_id: int
    number: str
    status: GoodsReceiptStatus
    po_id: int
    po_number: str
    supplier_name: str
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    received_on: date
    delivery_note: str | None
    received_by_name: str
    created_at: datetime
    inspected_by_name: str | None
    inspected_at: datetime | None
    items: list[GoodsReceiptItemOut]


class OrderOut(OrderSummary):
    version: int
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    note: str | None
    created_by_name: str
    ended_at: datetime | None
    end_reason: str | None
    items: list[OrderItemOut]
    receipts: list[GoodsReceiptOut]
    actions: list[Literal["edit", "send", "receive", "cancel", "close"]] = Field(
        description="What this person may do now"
    )


class PartyOut(BaseModel):
    """One side of a printed order."""

    name: str | None
    address: str | None
    contact_person: str | None = None
    email: str | None = None
    phone: str | None = None


class OrderDocument(BaseModel):
    """Everything on a printed order that the order itself does not hold."""

    order: OrderOut
    buyer: PartyOut
    supplier: PartyOut
    deliver_to: PartyOut
    payment_terms: str | None


class ReceivedItem(BaseModel):
    po_item_id: int
    quantity: MovedQuantity


class GoodsReceiptCreate(BaseModel):
    warehouse_id: int
    received_on: date = Field(description="The day the goods arrived")
    delivery_note: optional_text(60) = Field(None, description="The number on the supplier's paper")
    items: list[ReceivedItem] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def each_line_once(cls, items: list[ReceivedItem]) -> list[ReceivedItem]:
        if len({item.po_item_id for item in items}) < len(items):
            raise ValueError("List each line once")
        return items


class InspectedItem(BaseModel):
    receipt_item_id: int
    accepted_quantity: Quantity = Field(description="The rest of what arrived is rejected")
    reason: optional_text(200) = Field(None, description="What is wrong. Needed if anything is rejected.")


class InspectionCreate(BaseModel):
    items: list[InspectedItem] = Field(min_length=1, max_length=100)


class GoodsReceiptFilter(BaseModel):
    search: SearchText = None
    status: GoodsReceiptStatus | None = None
    sort: Literal["-created_at", "created_at"] = "-created_at"
