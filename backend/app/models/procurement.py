"""What people ask to buy, what suppliers quote for it, and who agrees."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Identity, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import MONEY, QUANTITY, UtcDateTime, utc_now
from app.models.access import Role, User
from app.models.master_data import Material, Supplier


def line_value(quantity: Decimal, unit_price: Decimal) -> Decimal:
    return (quantity * unit_price).quantize(Decimal("0.0001"), ROUND_HALF_UP)


class Requisition(Base):
    """A request to buy materials."""

    __tablename__ = "purchase_requisitions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'rejected', 'partly_ordered', 'ordered')",
            name="status",
        ),
        # Approval depends on the value, so nothing leaves draft without one.
        CheckConstraint(
            "status = 'draft' OR (total_value IS NOT NULL AND submitted_by IS NOT NULL"
            " AND submitted_at IS NOT NULL)",
            name="submitted",
        ),
        CheckConstraint("total_value >= 0", name="total_value"),
    )

    requisition_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    justification: Mapped[str] = mapped_column(String(500))
    needed_by: Mapped[date | None]
    # The sum of the lines. Empty while a line has no price.
    total_value: Mapped[Decimal | None] = mapped_column(MONEY)
    # Goes up with every change to what is being asked for, so nobody can approve something they
    # have not seen.
    version: Mapped[int] = mapped_column(default=1)
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), index=True)
    submitted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    requester: Mapped[User] = relationship(foreign_keys=requested_by)
    items: Mapped[list["RequisitionItem"]] = relationship(
        cascade="all, delete-orphan", order_by="RequisitionItem.req_item_id"
    )

    @property
    def number(self) -> str:
        return f"PR-{self.requisition_id:04d}"


class RequisitionItem(Base):
    __tablename__ = "requisition_items"
    __table_args__ = (
        UniqueConstraint("requisition_id", "material_id"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("estimated_unit_price > 0", name="estimated_unit_price"),
    )

    req_item_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    requisition_id: Mapped[int] = mapped_column(ForeignKey("purchase_requisitions.requisition_id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    estimated_unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    preferred_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.supplier_id"), index=True)

    material: Mapped[Material] = relationship()
    preferred_supplier: Mapped[Supplier | None] = relationship()
    quotations: Mapped[list["SupplierQuotation"]] = relationship(
        cascade="all, delete-orphan", order_by="SupplierQuotation.unit_price, SupplierQuotation.quotation_id"
    )

    def value_at(self, unit_price: Decimal | None) -> Decimal | None:
        return None if unit_price is None else line_value(self.quantity, unit_price)

    @property
    def value(self) -> Decimal | None:
        return self.value_at(self.estimated_unit_price)


class SupplierQuotation(Base):
    """What one supplier offered for one line."""

    __tablename__ = "supplier_quotations"
    __table_args__ = (
        UniqueConstraint("req_item_id", "supplier_id"),
        CheckConstraint("unit_price > 0", name="unit_price"),
        CheckConstraint("lead_time_days BETWEEN 0 AND 730", name="lead_time_days"),
        CheckConstraint("min_order_quantity > 0", name="min_order_quantity"),
    )

    quotation_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    req_item_id: Mapped[int] = mapped_column(ForeignKey("requisition_items.req_item_id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.supplier_id"), index=True)
    # The number on the supplier's own document.
    reference: Mapped[str | None] = mapped_column(String(60))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    lead_time_days: Mapped[int]
    min_order_quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    valid_until: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    supplier: Mapped[Supplier] = relationship()


class ApprovalRule(Base):
    """One approval step. The first always applies; the others only above a value."""

    __tablename__ = "approval_rules"
    __table_args__ = (
        CheckConstraint("step_number >= 1", name="step_number"),
        CheckConstraint(
            "(step_number = 1 AND above_value = 0) OR (step_number > 1 AND above_value > 0)",
            name="above_value",
        ),
    )

    step_number: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.role_id"), unique=True)
    above_value: Mapped[Decimal] = mapped_column(MONEY)

    role: Mapped[Role] = relationship()


class Approval(Base):
    """One step for one version of a document. Written when it is submitted, so a later change to the
    rules does not touch what is already waiting."""

    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint("document_type", "document_id", "document_version", "step_number"),
        CheckConstraint(
            "decision IN ('waiting', 'pending', 'approved', 'rejected', 'not_needed')", name="decision"
        ),
        CheckConstraint(
            "(decision IN ('approved', 'rejected') AND approver_id IS NOT NULL AND decided_at IS NOT NULL)"
            " OR (decision NOT IN ('approved', 'rejected') AND approver_id IS NULL AND decided_at IS NULL)",
            name="approver",
        ),
        CheckConstraint("decision <> 'rejected' OR comments IS NOT NULL", name="comments"),
    )

    approval_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    document_type: Mapped[str] = mapped_column(String(30))
    document_id: Mapped[int]
    document_version: Mapped[int]
    step_number: Mapped[int]
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.role_id"), index=True)
    # "waiting" for an earlier step, "pending" when it is this step's turn, and "not_needed" when an
    # earlier step said no.
    decision: Mapped[str] = mapped_column(String(20), index=True)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), index=True)
    comments: Mapped[str | None] = mapped_column(String(500))
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    role: Mapped[Role] = relationship()
    approver: Mapped[User | None] = relationship()
