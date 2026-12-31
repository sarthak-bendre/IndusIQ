"""What was used of each material, how old its stock is, and who sells it."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.db.types import QUANTITY
from app.models import (
    Inventory,
    Material,
    PurchaseOrder,
    PurchaseOrderItem,
    StockMovement,
    Supplier,
    SupplierMaterial,
)
from app.schemas.inventory import MovementType
from app.schemas.orders import OrderStatus

NEVER_SENT = (OrderStatus.DRAFT, OrderStatus.CANCELLED)


@dataclass(frozen=True)
class Use:
    material_id: int
    quantity: Decimal
    first_moved_at: datetime
    last_used_at: datetime | None


@dataclass(frozen=True)
class Arrival:
    """The part of one receipt that is still in stock, if the oldest goods are always used first."""

    material_id: int
    arrived_at: datetime
    quantity: Decimal


def materials(session: Session, material_ids: Collection[int] | None = None) -> list[Material]:
    query = select(Material).order_by(Material.material_code)
    if material_ids is not None:
        query = query.where(Material.material_id.in_(material_ids))
    return list(session.scalars(query))


def use(session: Session, since: datetime, material_ids: Collection[int]) -> dict[int, Use]:
    """What was issued from stock since then. A material that never moved is missing."""
    is_issue = StockMovement.movement_type == MovementType.ISSUE
    is_counted = and_(is_issue, StockMovement.created_at >= since)
    query = (
        select(
            StockMovement.material_id,
            func.sum(case((is_counted, -StockMovement.quantity), else_=0), type_=QUANTITY),
            func.min(StockMovement.created_at),
            func.max(case((is_issue, StockMovement.created_at)), type_=StockMovement.created_at.type),
        )
        .where(StockMovement.material_id.in_(material_ids))
        .group_by(StockMovement.material_id)
    )
    return {row[0]: Use(*row) for row in session.execute(query)}


def arrivals_in_stock(session: Session, material_ids: Collection[int]) -> list[Arrival]:
    """What today's stock is made of, the oldest first. Moving it between warehouses changes no age."""
    on_hand = (
        select(Inventory.material_id, func.sum(Inventory.quantity_on_hand, type_=QUANTITY).label("quantity"))
        .where(Inventory.material_id.in_(material_ids))
        .group_by(Inventory.material_id)
        .subquery()
    )
    newest_first = (StockMovement.created_at.desc(), StockMovement.movement_id.desc())
    newer = func.sum(StockMovement.quantity, type_=QUANTITY).over(
        partition_by=StockMovement.material_id, order_by=newest_first
    )
    arrival = (
        select(
            StockMovement.material_id,
            StockMovement.created_at,
            StockMovement.movement_id,
            StockMovement.quantity,
            (newer - StockMovement.quantity).label("newer"),
        )
        .where(
            or_(
                StockMovement.movement_type == MovementType.RECEIPT,
                and_(StockMovement.movement_type == MovementType.ADJUSTMENT, StockMovement.quantity > 0),
            )
        )
        .subquery()
    )
    left = func.least(arrival.c.quantity, on_hand.c.quantity - arrival.c.newer, type_=QUANTITY)
    query = (
        select(arrival.c.material_id, arrival.c.created_at, left)
        .join(on_hand, on_hand.c.material_id == arrival.c.material_id)
        .where(on_hand.c.quantity > arrival.c.newer)
        .order_by(arrival.c.created_at, arrival.c.movement_id)
    )
    return [Arrival(*row) for row in session.execute(query)]


def usual_offers(session: Session, material_ids: Collection[int]) -> dict[int, SupplierMaterial]:
    """By material: the offer of the supplier who got the last order for it.

    If they no longer sell it, or nobody ever got one: the cheapest offer. Without any offer, the
    material is missing.
    """
    last_sent = (
        select(
            PurchaseOrder.supplier_id,
            PurchaseOrderItem.material_id,
            func.max(PurchaseOrder.sent_at).label("sent_at"),
        )
        .join(PurchaseOrderItem, PurchaseOrderItem.po_id == PurchaseOrder.po_id)
        .where(PurchaseOrder.status.not_in(NEVER_SENT))
        .group_by(PurchaseOrder.supplier_id, PurchaseOrderItem.material_id)
        .subquery()
    )
    offer_of = and_(
        last_sent.c.supplier_id == SupplierMaterial.supplier_id,
        last_sent.c.material_id == SupplierMaterial.material_id,
    )
    best_first = (last_sent.c.sent_at.desc().nulls_last(), SupplierMaterial.unit_price, Supplier.name)
    ranked = (
        select(
            SupplierMaterial.supplier_material_id,
            func.row_number()
            .over(partition_by=SupplierMaterial.material_id, order_by=best_first)
            .label("place"),
        )
        .join(SupplierMaterial.supplier)
        .outerjoin(last_sent, offer_of)
        .where(
            SupplierMaterial.material_id.in_(material_ids),
            SupplierMaterial.is_active == True,  # noqa: E712
            Supplier.is_active == True,  # noqa: E712
        )
        .subquery()
    )
    is_best = and_(
        ranked.c.supplier_material_id == SupplierMaterial.supplier_material_id, ranked.c.place == 1
    )
    query = select(SupplierMaterial).join(ranked, is_best).options(joinedload(SupplierMaterial.supplier))
    return {offer.material_id: offer for offer in session.scalars(query)}
