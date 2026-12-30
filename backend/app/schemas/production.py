"""Requests and responses for products, BOMs, production plans and shortages."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import (
    AsText,
    Code,
    PositiveQuantity,
    Quantity,
    SearchText,
    Text120,
    Update,
    optional_text,
)
from app.schemas.inventory import MovedQuantity
from app.schemas.master_data import Record, Unit
from app.schemas.requisitions import SeenVersion


class BomStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class PlanStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


ProductSort = Literal["product_code", "-product_code", "product_name", "-product_name"]
PlanSort = Literal["-created_at", "created_at", "start_date", "-start_date"]
QuantityPerUnit = Annotated[PositiveQuantity, Field(le=100_000)]
ScrapPercent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2), AsText]
PlannedQuantity = Annotated[int, Field(ge=1, le=1_000_000)]


# Products


class ProductCreate(BaseModel):
    product_code: Code
    product_name: Text120


class ProductUpdate(Update):
    product_code: Code = None
    product_name: Text120 = None


class ProductOut(Record):
    product_id: int
    product_code: str
    product_name: str
    current_bom_id: int | None = Field(None, description="The BOM version that applies today")
    current_bom_version: int | None = None


# BOMs


class BomItemInput(BaseModel):
    material_id: int
    quantity_per_unit: QuantityPerUnit
    scrap_percent: ScrapPercent = Decimal(0)


class BomInput(BaseModel):
    effective_from: date = Field(description="The first day on which plans use this version")
    note: optional_text(500) = Field(None, description="What is different in this version")
    items: list[BomItemInput] = Field(min_length=1, max_length=200)

    @field_validator("items")
    @classmethod
    def each_material_once(cls, items: list[BomItemInput]) -> list[BomItemInput]:
        if len({item.material_id for item in items}) < len(items):
            raise ValueError("List each material once")
        return items


class BomCreate(BomInput):
    product_id: int


class SeenRevision(BaseModel):
    revision: int = Field(description="The revision the person was looking at. If it has changed, look again.")


class BomUpdate(SeenRevision, BomInput):
    """The complete new content, not only the changes."""


class BomItemOut(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    material_is_active: bool
    unit: Unit
    quantity_per_unit: Quantity
    scrap_percent: ScrapPercent


class BomSummary(BaseModel):
    bom_id: int
    product_id: int
    product_code: str
    product_name: str
    version: int
    status: BomStatus
    effective_from: date
    effective_to: date | None = Field(description="The last day. Empty until a later version takes over")
    note: str | None
    material_count: int
    created_by_name: str
    created_at: datetime


class BomOut(BomSummary):
    revision: int
    items: list[BomItemOut]
    actions: list[str] = Field(description="What the person asking may do now")


# Plans


class PlanInput(BaseModel):
    product_id: int
    planned_quantity: PlannedQuantity
    start_date: date
    due_date: date
    note: optional_text(500) = None

    @model_validator(mode="after")
    def ends_after_it_starts(self):
        if self.due_date < self.start_date:
            raise ValueError("The due date cannot be before the start date")
        return self


class PlanUpdate(SeenVersion, PlanInput):
    """The complete new content, not only the changes."""


class CancelRequest(BaseModel):
    reason: optional_text(500) = Field(None, description="Needed once the plan was confirmed")


class PlanFilter(BaseModel):
    search: SearchText = None
    status: PlanStatus | None = None
    product_id: int | None = None
    sort: PlanSort = "-created_at"


class PlanSummary(BaseModel):
    plan_id: int
    number: str
    status: PlanStatus
    product_id: int
    product_code: str
    product_name: str
    planned_quantity: int
    start_date: date
    due_date: date
    is_late: bool = Field(description="Not completed, although the due date has passed")
    short_materials: int | None = Field(
        description="How many materials are short. Empty if the plan is not confirmed, has ended, or your"
        " role may not see shortages"
    )
    created_by_name: str
    created_at: datetime


class PlanReservation(BaseModel):
    warehouse_id: int
    warehouse_code: str
    quantity: Quantity


class PlanMaterial(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    gross_quantity: Quantity
    issued_quantity: Quantity
    reserved_quantity: Quantity
    reservations: list[PlanReservation]


class PlanOut(PlanSummary):
    version: int
    note: str | None
    bom_id: int | None
    bom_version: int | None
    confirmed_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    end_reason: str | None
    materials: list[PlanMaterial] = Field(description="Empty until the plan is confirmed")
    actions: list[str] = Field(description="What the person asking may do now")


class IssuedItem(BaseModel):
    material_id: int
    warehouse_id: int
    quantity: MovedQuantity


class PlanIssue(BaseModel):
    items: list[IssuedItem] = Field(min_length=1, max_length=500)

    @field_validator("items")
    @classmethod
    def each_reservation_once(cls, items: list[IssuedItem]) -> list[IssuedItem]:
        if len({(item.material_id, item.warehouse_id) for item in items}) < len(items):
            raise ValueError("List each material once for each warehouse")
        return items


# Shortages


class IncomingOrder(BaseModel):
    po_id: int
    number: str
    expected_date: date
    is_late: bool
    quantity: Quantity


class StockCheck(BaseModel):
    """shortage = needed - usable - incoming, and never below 0."""

    needed_quantity: Quantity = Field(description="What is not issued yet")
    on_hand_quantity: Quantity
    reserved_for_others: Quantity = Field(description="Held for other plans")
    usable_quantity: Quantity = Field(description="On hand, minus what is held for other plans")
    incoming_quantity: Quantity = Field(description="On sent orders, expected before the start date")
    incoming_orders: list[IncomingOrder]
    safety_stock: Quantity
    shortage: Quantity
    shortage_with_safety_stock: Quantity
    wanted_by_others: Quantity = Field(description="What other confirmed plans need but have not reserved")
    requested_quantity: Quantity = Field(description="On requisitions, but not on a sent order yet")
    to_request_quantity: Quantity = Field(
        description="What a new requisition should ask for: shortage_with_safety_stock, minus what is requested"
    )


class RequirementOut(BaseModel):
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    gross_quantity: Quantity
    issued_quantity: Quantity
    reserved_quantity: Quantity
    stock: StockCheck | None = Field(description="Empty once it is all issued, or the plan has ended")


class PlanRequirements(BaseModel):
    plan_id: int
    bom_id: int | None
    bom_version: int | None
    problem: str | None = Field(description="Why a draft cannot be calculated yet")
    items: list[RequirementOut]


class ShortPlan(BaseModel):
    plan_id: int
    number: str
    start_date: date
    needed_quantity: Quantity


class ShortageOut(BaseModel):
    """One material, for all confirmed plans together, on the day when it is short the most."""

    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    needed_quantity: Quantity
    usable_quantity: Quantity
    incoming_quantity: Quantity
    safety_stock: Quantity
    shortage: Quantity
    shortage_with_safety_stock: Quantity
    short_from: date | None = Field(description="When the first plan runs short. Empty if only safety stock is")
    requested_quantity: Quantity = Field(description="On requisitions, but not on a sent order yet")
    to_request_quantity: Quantity = Field(
        description="What a new requisition should ask for: shortage_with_safety_stock, minus what is requested"
    )
    plans: list[ShortPlan]
