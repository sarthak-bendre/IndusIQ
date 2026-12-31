"""Requests and responses for requisitions, quotations and approvals."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import (
    Difference,
    Money,
    PositiveQuantity,
    Quantity,
    SearchText,
    optional_text,
    text,
)
from app.schemas.inventory import MAX_QUANTITY
from app.schemas.master_data import LeadTime, Unit


class RequisitionStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    PARTLY_ORDERED = "partly_ordered"
    ORDERED = "ordered"


class Decision(StrEnum):
    WAITING = "waiting"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    NOT_NEEDED = "not_needed"


UnitPrice = Annotated[Money, Field(gt=0, le=999_999_999)]
RequestedQuantity = Annotated[PositiveQuantity, Field(le=MAX_QUANTITY)]
RequisitionSort = Literal["-created_at", "created_at"]


class ItemInput(BaseModel):
    material_id: int
    quantity: RequestedQuantity
    estimated_unit_price: UnitPrice | None = Field(
        None, description="Leave empty to use the supplier's price, or else the standard cost"
    )
    preferred_supplier_id: int | None = None


class RequisitionCreate(BaseModel):
    justification: text(500)
    needed_by: date | None = None
    items: list[ItemInput] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def each_material_once(cls, items: list[ItemInput]) -> list[ItemInput]:
        if len({item.material_id for item in items}) < len(items):
            raise ValueError("List each material once")
        return items


class SeenVersion(BaseModel):
    version: int = Field(description="The version the person was looking at. If it has changed, look again.")


class RequisitionUpdate(SeenVersion, RequisitionCreate):
    """The complete new content, not only the changes."""


class ApproveRequest(SeenVersion):
    comment: optional_text(500) = None


class RejectRequest(SeenVersion):
    comment: text(500)


class QuotationInput(BaseModel):
    unit_price: UnitPrice
    lead_time_days: LeadTime
    min_order_quantity: PositiveQuantity = Decimal(1)
    reference: optional_text(60) = Field(None, description="The number on the supplier's document")
    valid_until: date | None = None


class QuotationCreate(QuotationInput):
    supplier_id: int


class QuotationOut(BaseModel):
    quotation_id: int
    supplier_id: int
    supplier_name: str
    reference: str | None
    unit_price: Money | None
    value: Money | None
    lead_time_days: int
    min_order_quantity: Quantity
    valid_until: date | None
    is_chosen: bool


class LastOrder(BaseModel):
    """The last order for the same material, from whichever supplier."""

    po_id: int
    number: str
    supplier_name: str
    sent_at: datetime
    unit_price: Money


class ItemOut(BaseModel):
    req_item_id: int
    material_id: int
    material_code: str
    material_name: str
    unit: Unit
    quantity: Quantity
    remaining_quantity: Quantity = Field(description="Not on any order yet, not even on a draft")
    estimated_unit_price: Money | None
    value: Money | None
    preferred_supplier_id: int | None
    preferred_supplier_name: str | None
    quotations: list[QuotationOut]
    last_order: LastOrder | None = Field(None, description="For the same material, from any supplier")
    price_increase_percent: Difference | None = Field(None, description="Since the last order")
    is_price_increase: bool = Field(False, description="It rose by as much as the settings point out")


class ApprovalOut(BaseModel):
    document_version: int
    step_number: int
    role_name: str
    decision: Decision
    approver_name: str | None = None
    comment: str | None = None
    decided_at: datetime | None = None


class RequisitionSummary(BaseModel):
    requisition_id: int
    number: str
    status: RequisitionStatus
    justification: str
    needed_by: date | None
    total_value: Money | None = Field(description="Empty without permission to see prices")
    materials: list[str] = Field(description="Material codes")
    requested_by: int
    requested_by_name: str
    created_at: datetime
    submitted_at: datetime | None
    waiting_for: str | None = Field(description="The role whose approval is needed next")


class RequisitionOut(RequisitionSummary):
    version: int
    items: list[ItemOut]
    approvals: list[ApprovalOut] = Field(
        description="Every step of every time it was submitted, newest first"
    )
    steps_if_submitted: list[str] = Field(description="For a draft: the roles that would have to approve")
    actions: list[Literal["edit", "decide", "revise", "order"]] = Field(description="What this person may do now")
    blocked_reason: str | None = Field(
        description="Why this person may not decide, although it is their role's turn"
    )


class RequisitionFilter(BaseModel):
    search: SearchText = None
    status: RequisitionStatus | None = None
    mine: bool = False
    waiting_for_me: bool = False
    sort: RequisitionSort = "-created_at"


class ApprovalStep(BaseModel):
    role_id: int
    above_value: Annotated[Money, Field(le=99_999_999_999)] = Field(
        description="The step applies to requisitions worth more than this. 0 for the first step."
    )


class ApprovalRulesUpdate(BaseModel):
    """The complete new list, in order."""

    steps: list[ApprovalStep] = Field(min_length=1, max_length=5)


class ApprovalStepOut(ApprovalStep):
    step_number: int
    role_name: str
