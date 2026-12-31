"""How much stock there is, and every change that led to it."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    and_,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship, remote

from app.db.base import Base
from app.db.types import QUANTITY, UtcDateTime, utc_now
from app.models.access import User
from app.models.master_data import Material, Warehouse


class Inventory(Base):
    """The balance of one material in one warehouse. Only services/inventory.py changes it."""

    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("material_id", "warehouse_id"),
        CheckConstraint("quantity_on_hand >= 0", name="quantity_on_hand"),
        CheckConstraint("quantity_reserved BETWEEN 0 AND quantity_on_hand", name="quantity_reserved"),
    )

    inventory_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.warehouse_id"), index=True)
    quantity_on_hand: Mapped[Decimal] = mapped_column(QUANTITY, default=Decimal(0))
    # Held for production plans. STOCK_RESERVATIONS says for which ones.
    quantity_reserved: Mapped[Decimal] = mapped_column(QUANTITY, default=Decimal(0))

    material: Mapped[Material] = relationship()
    warehouse: Mapped[Warehouse] = relationship()

    @property
    def quantity_available(self) -> Decimal:
        return self.quantity_on_hand - self.quantity_reserved


class StockMovement(Base):
    """One change to one balance. The API's database user can add rows but never change them."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        # What comes in is positive and what goes out is negative, so the sum is the balance.
        CheckConstraint(
            "(movement_type IN ('receipt', 'transfer_in') AND quantity > 0)"
            " OR (movement_type IN ('issue', 'transfer_out') AND quantity < 0)"
            " OR (movement_type = 'adjustment' AND quantity <> 0)",
            name="quantity",
        ),
        CheckConstraint(
            "(movement_type IN ('transfer_in', 'transfer_out') AND transfer_group_id IS NOT NULL)"
            " OR (movement_type NOT IN ('transfer_in', 'transfer_out') AND transfer_group_id IS NULL)",
            name="transfer_group_id",
        ),
        CheckConstraint("balance_after >= 0", name="balance_after"),
        CheckConstraint(
            "(reference_type IS NULL AND reference_id IS NULL)"
            " OR (reference_type IS NOT NULL AND reference_id IS NOT NULL)",
            name="reference",
        ),
        Index(None, "material_id", "warehouse_id"),
        # The order of the movement list. Oracle reads its first page from here instead of sorting all.
        Index(None, "created_at", "movement_id"),
    )

    movement_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.material_id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.warehouse_id"), index=True)
    movement_type: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    balance_after: Mapped[Decimal] = mapped_column(QUANTITY)
    reason: Mapped[str] = mapped_column(String(200))
    # The kind of document and its number, such as "document" and "Challan 118".
    reference_type: Mapped[str | None] = mapped_column(String(30))
    reference_id: Mapped[str | None] = mapped_column(String(60))
    # The two rows of a transfer, out and in, share this.
    transfer_group_id: Mapped[str | None] = mapped_column(String(32), index=True)
    performed_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    material: Mapped[Material] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
    user: Mapped[User] = relationship()


# Set here, because the condition compares the class with itself.
StockMovement.other_half = relationship(
    StockMovement,
    primaryjoin=and_(
        foreign(StockMovement.transfer_group_id) == remote(StockMovement.transfer_group_id),
        StockMovement.movement_id != remote(StockMovement.movement_id),
    ),
    uselist=False,
    viewonly=True,
)


class IdempotencyKey(Base):
    """A request that must not run twice, and the answer it got the first time."""

    __tablename__ = "idempotency_keys"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    request_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
