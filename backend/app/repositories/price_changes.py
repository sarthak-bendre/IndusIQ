"""The price on an order, compared with the last order for the same material."""

from collections.abc import Collection
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session, aliased

from app.models import Material, PurchaseOrder, PurchaseOrderItem, Supplier
from app.models.reporting import PRICE_CHANGES
from app.repositories.purchase_orders import OPEN
from app.repositories.stock_facts import NEVER_SENT

CHANGES = PRICE_CHANGES.c


def increases(limit_percent: Decimal) -> Select:
    """The latest first."""
    previous_supplier, previous_order = aliased(Supplier), aliased(PurchaseOrder)
    return (
        select(
            *(CHANGES[name] for name in ("po_item_id", "po_id", "sent_at", "quantity", "unit_price")),
            *(CHANGES[name] for name in ("previous_po_id", "previous_price")),
            CHANGES.increase_percent,
            CHANGES.extra_cost,
            previous_order.sent_at.label("previous_sent_at"),
            previous_supplier.name.label("previous_supplier_name"),
            Supplier.supplier_id,
            Supplier.name.label("supplier_name"),
            Material.material_id,
            Material.material_code,
            Material.material_name,
            Material.unit,
        )
        .join(Supplier, Supplier.supplier_id == CHANGES.supplier_id)
        .join(previous_supplier, previous_supplier.supplier_id == CHANGES.previous_supplier_id)
        .join(previous_order, previous_order.po_id == CHANGES.previous_po_id)
        .join(Material, Material.material_id == CHANGES.material_id)
        .where(CHANGES.increase_percent >= limit_percent)
        .order_by(CHANGES.sent_at.desc(), CHANGES.po_item_id.desc())
    )


def sent_between(start: datetime, end: datetime):
    return CHANGES.sent_at >= start, CHANGES.sent_at < end


def is_open():
    return CHANGES.status.in_(OPEN)


def last_orders(
    session: Session, material_ids: Collection[int], before: datetime, except_requisition_id: int
) -> dict[int, Row]:
    """By material: the last order that was sent before then, without those for this requisition."""
    newest_first = (PurchaseOrder.sent_at.desc(), PurchaseOrder.po_id.desc())
    position = func.row_number().over(partition_by=PurchaseOrderItem.material_id, order_by=newest_first)
    ranked = (
        select(
            PurchaseOrderItem.material_id,
            PurchaseOrderItem.unit_price,
            PurchaseOrder.po_id,
            PurchaseOrder.sent_at,
            PurchaseOrder.supplier_id,
            position.label("position"),
        )
        .join(PurchaseOrder, PurchaseOrder.po_id == PurchaseOrderItem.po_id)
        .where(
            PurchaseOrderItem.material_id.in_(material_ids),
            PurchaseOrder.status.not_in(NEVER_SENT),
            PurchaseOrder.sent_at < before,
            PurchaseOrder.requisition_id != except_requisition_id,
        )
        .subquery()
    )
    query = (
        select(ranked, Supplier.name.label("supplier_name"))
        .join(Supplier, Supplier.supplier_id == ranked.c.supplier_id)
        .where(ranked.c.position == 1)
    )
    return {row.material_id: row for row in session.execute(query)}
