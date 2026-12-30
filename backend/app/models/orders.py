"""What was ordered from suppliers, what arrived, and what passed inspection."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Identity, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import MONEY, QUANTITY, UtcDateTime, utc_now
from app.models.access import User
from app.models.master_data import Material, Supplier, Warehouse
from app.models.procurement import Requisition, RequisitionItem, line_value


class PurchaseOrder(Base):
    """An order to one supplier, for lines of one approved requisition."""

    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'sent', 'partially_received', 'received', 'closed', 'cancelled')",
            name="status",
        ),
        CheckConstraint("status IN ('draft', 'cancelled') OR sent_at IS NOT NULL", name="sent_at"),
        CheckConstraint(
            "(status IN ('closed', 'cancelled') AND ended_at IS NOT NULL)"
            " OR (status NOT IN ('closed', 'cancelled') AND ended_at IS NULL)",
            name="ended_at",
        ),
    )

    po_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    requisition_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_requisitions.requisition_id"), index=True
    )
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.supplier_id"), index=True)
    # Where the supplier should deliver.
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.warehouse_id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    expected_date: Mapped[date] = mapped_column(index=True)
    # Printed on the order.
    note: Mapped[str | None] = mapped_column(String(500))
    # Goes up with every change to a draft, so nobody can send something they have not seen.
    version: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # When it was closed or cancelled, and why.
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    end_reason: Mapped[str | None] = mapped_column(String(500))

    requisition: Mapped[Requisition] = relationship()
    supplier: Mapped[Supplier] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
    creator: Mapped[User] = relationship()
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        cascade="all, delete-orphan", order_by="PurchaseOrderItem.po_item_id"
    )
    receipts: Mapped[list["GoodsReceipt"]] = relationship(
        back_populates="order", order_by="GoodsReceipt.receipt_id"
    )

    @property
    def number(self) -> str:
        return f"PO-{self.po_id:04d}"

    @property
    def total_value(self) -> Decimal:
        return sum((item.value for item in self.items), Decimal(0))


class PurchaseOrderItem(Base):
    __tablename__ = "po_items"
    __table_args__ = (
        UniqueConstraint("po_id", "req_item_id"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("unit_price > 0", name="unit_price"),
    )

    po_item_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.po_id"))
    # The approved line. It limits how much may be ordered, and at what price.
    req_item_id: Mapped[int] = mapped_column(ForeignKey("requisition_items.req_item_id"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    unit_price: Mapped[Decimal] = mapped_column(MONEY)

    requisition_item: Mapped[RequisitionItem] = relationship()
    material: Mapped[Material] = relationship()

    @property
    def value(self) -> Decimal:
        return line_value(self.quantity, self.unit_price)


class GoodsReceipt(Base):
    """One delivery. It adds nothing to stock until it is inspected."""

    __tablename__ = "goods_receipts"
    __table_args__ = (CheckConstraint("status IN ('pending_inspection', 'completed')", name="status"),)

    receipt_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.po_id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.warehouse_id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending_inspection", index=True)
    # The day it arrived, which can be before the day someone recorded it.
    received_on: Mapped[date] = mapped_column(index=True)
    # The number on the supplier's own paper.
    delivery_note: Mapped[str | None] = mapped_column(String(60))
    received_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    order: Mapped[PurchaseOrder] = relationship(back_populates="receipts")
    warehouse: Mapped[Warehouse] = relationship()
    receiver: Mapped[User] = relationship()
    items: Mapped[list["GoodsReceiptItem"]] = relationship(order_by="GoodsReceiptItem.receipt_item_id")

    @property
    def number(self) -> str:
        return f"GR-{self.receipt_id:04d}"


class GoodsReceiptItem(Base):
    __tablename__ = "goods_receipt_items"
    __table_args__ = (
        UniqueConstraint("receipt_id", "po_item_id"),
        CheckConstraint("quantity > 0", name="quantity"),
    )

    receipt_item_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("goods_receipts.receipt_id"))
    po_item_id: Mapped[int] = mapped_column(ForeignKey("po_items.po_item_id"), index=True)
    # What arrived. The inspection says how much of it was good.
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)

    order_item: Mapped[PurchaseOrderItem] = relationship()
    inspection: Mapped["QualityInspection | None"] = relationship()


class QualityInspection(Base):
    """The result for one delivered line. The API's database user can add rows but never change them."""

    __tablename__ = "quality_inspections"
    __table_args__ = (
        CheckConstraint(
            "accepted_quantity >= 0 AND rejected_quantity >= 0 AND accepted_quantity + rejected_quantity > 0",
            name="quantities",
        ),
        CheckConstraint("rejected_quantity = 0 OR reason IS NOT NULL", name="reason"),
    )

    inspection_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    receipt_item_id: Mapped[int] = mapped_column(
        ForeignKey("goods_receipt_items.receipt_item_id"), unique=True
    )
    accepted_quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    rejected_quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    # What is wrong with the rejected goods.
    reason: Mapped[str | None] = mapped_column(String(200))
    inspected_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    inspected_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    inspector: Mapped[User] = relationship()
