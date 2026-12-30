"""What the factory makes, from which materials, and when."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import QUANTITY, UtcDateTime, utc_now
from app.models.access import User
from app.models.master_data import Material, Warehouse


class Product(Base):
    """A finished product. It is counted in pieces."""

    __tablename__ = "products"
    __table_args__ = (CheckConstraint("product_code = UPPER(product_code)", name="code_uppercase"),)

    product_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    product_code: Mapped[str] = mapped_column(String(40), unique=True)
    product_name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


class Bom(Base):
    """One version of the list of materials for one piece of a product."""

    __tablename__ = "bom_headers"
    __table_args__ = (
        UniqueConstraint("product_id", "version"),
        CheckConstraint("status IN ('draft', 'active', 'retired')", name="status"),
        CheckConstraint("effective_to >= effective_from", name="effective_to"),
    )

    bom_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"))
    # 1, 2, 3 for each product.
    version: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    effective_from: Mapped[date]
    # The last day. Set when a later version takes over.
    effective_to: Mapped[date | None]
    # What is different in this version.
    note: Mapped[str | None] = mapped_column(String(500))
    # Goes up with every change to a draft, so nobody can activate something they have not seen.
    revision: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    product: Mapped[Product] = relationship()
    creator: Mapped[User] = relationship()
    items: Mapped[list["BomItem"]] = relationship(
        cascade="all, delete-orphan", order_by="BomItem.bom_item_id"
    )

    @property
    def title(self) -> str:
        return f"{self.product.product_code} version {self.version}"


class BomItem(Base):
    __tablename__ = "bom_items"
    __table_args__ = (
        UniqueConstraint("bom_id", "material_id"),
        CheckConstraint("quantity_per_unit > 0", name="quantity_per_unit"),
        CheckConstraint("scrap_percent BETWEEN 0 AND 100", name="scrap_percent"),
    )

    bom_item_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    bom_id: Mapped[int] = mapped_column(ForeignKey("bom_headers.bom_id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"), index=True)
    quantity_per_unit: Mapped[Decimal] = mapped_column(QUANTITY)
    # How much more is needed because some is wasted: with 5, a need of 100 becomes 105.
    scrap_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))

    material: Mapped[Material] = relationship()


class ProductionPlan(Base):
    __tablename__ = "production_plans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled')", name="status"
        ),
        CheckConstraint("planned_quantity > 0", name="planned_quantity"),
        CheckConstraint("due_date >= start_date", name="due_date"),
        CheckConstraint(
            "status IN ('draft', 'cancelled') OR (bom_id IS NOT NULL AND confirmed_at IS NOT NULL)",
            name="confirmed_at",
        ),
        CheckConstraint(
            "status NOT IN ('in_progress', 'completed') OR started_at IS NOT NULL", name="started_at"
        ),
        CheckConstraint(
            "(status IN ('completed', 'cancelled') AND ended_at IS NOT NULL)"
            " OR (status NOT IN ('completed', 'cancelled') AND ended_at IS NULL)",
            name="ended_at",
        ),
    )

    plan_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"), index=True)
    # The version that applied on the start date. Fixed when the plan is confirmed.
    bom_id: Mapped[int | None] = mapped_column(ForeignKey("bom_headers.bom_id"), index=True)
    planned_quantity: Mapped[int]
    start_date: Mapped[date] = mapped_column(index=True)
    due_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    note: Mapped[str | None] = mapped_column(String(500))
    # Goes up with every change to a draft, so nobody can confirm something they have not seen.
    version: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # When it was completed or cancelled, and why it was cancelled.
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    end_reason: Mapped[str | None] = mapped_column(String(500))

    product: Mapped[Product] = relationship()
    bom: Mapped[Bom | None] = relationship()
    creator: Mapped[User] = relationship()
    requirements: Mapped[list["MaterialRequirement"]] = relationship(
        order_by="MaterialRequirement.requirement_id"
    )
    reservations: Mapped[list["StockReservation"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="StockReservation.reservation_id"
    )

    @property
    def number(self) -> str:
        return f"PP-{self.plan_id:04d}"


class MaterialRequirement(Base):
    """How much of one material a confirmed plan needs, and how much it already got.

    What is short is not stored: it changes with every movement and every order.
    """

    __tablename__ = "material_requirements"
    __table_args__ = (
        UniqueConstraint("plan_id", "material_id"),
        CheckConstraint("gross_quantity > 0", name="gross_quantity"),
        CheckConstraint("issued_quantity BETWEEN 0 AND gross_quantity", name="issued_quantity"),
    )

    requirement_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("production_plans.plan_id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"), index=True)
    gross_quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    issued_quantity: Mapped[Decimal] = mapped_column(QUANTITY, default=Decimal(0))

    material: Mapped[Material] = relationship()


class StockReservation(Base):
    """Stock in one warehouse that is held for one plan. Only services/inventory.py changes it.

    For each balance, these rows add up to its quantity_reserved.
    """

    __tablename__ = "stock_reservations"
    __table_args__ = (
        UniqueConstraint("plan_id", "material_id", "warehouse_id"),
        CheckConstraint("quantity > 0", name="quantity"),
    )

    reservation_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("production_plans.plan_id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.warehouse_id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    plan: Mapped[ProductionPlan] = relationship(back_populates="reservations")
    material: Mapped[Material] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
