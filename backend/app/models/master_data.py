"""What the company buys, where it is kept, and who sells it."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Computed, ForeignKey, Identity, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import MONEY, QUANTITY, UtcDateTime, utc_now


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("material_code = UPPER(material_code)", name="code_uppercase"),
        CheckConstraint("standard_cost >= 0", name="standard_cost"),
        CheckConstraint("safety_stock >= 0", name="safety_stock"),
        CheckConstraint("reorder_level >= 0", name="reorder_level"),
    )

    material_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    material_code: Mapped[str] = mapped_column(String(40), unique=True)
    material_name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(60), index=True)
    unit: Mapped[str] = mapped_column(String(10))
    standard_cost: Mapped[Decimal] = mapped_column(MONEY)
    safety_stock: Mapped[Decimal] = mapped_column(QUANTITY, default=Decimal(0))
    # Normally empty: the reorder point is calculated. A value here replaces the calculation.
    reorder_level: Mapped[Decimal | None] = mapped_column(QUANTITY)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


class Warehouse(Base):
    __tablename__ = "warehouses"
    __table_args__ = (CheckConstraint("warehouse_code = UPPER(warehouse_code)", name="code_uppercase"),)

    warehouse_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    warehouse_code: Mapped[str] = mapped_column(String(40), unique=True)
    warehouse_name: Mapped[str] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


class Supplier(Base):
    __tablename__ = "suppliers"

    supplier_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # Oracle fills this in. It makes "Godavari Castings" and "GODAVARI CASTINGS" one supplier.
    name_key: Mapped[str] = mapped_column(
        String(120), Computed("LOWER(name)", persisted=False), unique=True, deferred=True
    )
    contact_person: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(300))
    payment_terms: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


class SupplierMaterial(Base):
    """One supplier's offer for one material."""

    __tablename__ = "supplier_materials"
    __table_args__ = (
        UniqueConstraint("supplier_id", "material_id"),
        CheckConstraint("unit_price >= 0", name="unit_price"),
        CheckConstraint("lead_time_days BETWEEN 0 AND 730", name="lead_time_days"),
        CheckConstraint("min_order_quantity > 0", name="min_order_quantity"),
        CheckConstraint("pack_size > 0", name="pack_size"),
    )

    supplier_material_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.supplier_id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"), index=True)
    supplier_part_number: Mapped[str | None] = mapped_column(String(60))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    lead_time_days: Mapped[int]
    min_order_quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    pack_size: Mapped[Decimal] = mapped_column(QUANTITY)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    supplier: Mapped[Supplier] = relationship()
    material: Mapped[Material] = relationship()
