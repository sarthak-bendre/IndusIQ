from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.types import QUANTITY, utc_now
from app.models import (
    GoodsReceipt,
    GoodsReceiptItem,
    Material,
    PurchaseOrder,
    PurchaseOrderItem,
    QualityInspection,
    Requisition,
    RequisitionItem,
    Supplier,
)
from app.repositories.records import contains_text, document_id, fetch_page
from app.schemas.common import PageRequest
from app.schemas.orders import OrderFilter, OrderStatus
from app.schemas.requisitions import RequisitionStatus

# Something is still to come.
OPEN = (OrderStatus.SENT, OrderStatus.PARTIALLY_RECEIVED)
ITEMS = selectinload(PurchaseOrder.items).joinedload(PurchaseOrderItem.material)
RECEIPTS = selectinload(PurchaseOrder.receipts)
RECEIVED = RECEIPTS.selectinload(GoodsReceipt.items)
DETAILS = (
    joinedload(PurchaseOrder.supplier),
    joinedload(PurchaseOrder.requisition),
    joinedload(PurchaseOrder.warehouse),
    joinedload(PurchaseOrder.creator),
    ITEMS,
    RECEIPTS.joinedload(GoodsReceipt.warehouse),
    RECEIPTS.joinedload(GoodsReceipt.receiver),
    RECEIVED.joinedload(GoodsReceiptItem.inspection).joinedload(QualityInspection.inspector),
)


def get(session: Session, po_id: int) -> PurchaseOrder | None:
    return session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.po_id == po_id)
        .options(*DETAILS)
        .execution_options(populate_existing=True)
    )


def search(session: Session, page: PageRequest, filters: OrderFilter) -> tuple[list[PurchaseOrder], int]:
    query = select(PurchaseOrder).options(
        joinedload(PurchaseOrder.supplier), joinedload(PurchaseOrder.requisition), ITEMS
    )
    if filters.search:
        query = query.where(_matches(filters.search))
    if filters.status == "open":
        query = query.where(PurchaseOrder.status.in_(OPEN))
    elif filters.status is not None:
        query = query.where(PurchaseOrder.status == filters.status)
    if filters.late:
        query = query.where(*is_late())
    if filters.requisition_id is not None:
        query = query.where(PurchaseOrder.requisition_id == filters.requisition_id)
    columns = {"created_at": PurchaseOrder.po_id, "expected_date": PurchaseOrder.expected_date}
    return fetch_page(session, query, page, filters.sort, columns)


def is_late() -> tuple:
    return PurchaseOrder.status.in_(OPEN), PurchaseOrder.expected_date < utc_now().date()


def _matches(text: str):
    conditions = [
        exists().where(
            Supplier.supplier_id == PurchaseOrder.supplier_id, contains_text(text, Supplier.name)
        ),
        exists().where(
            PurchaseOrderItem.po_id == PurchaseOrder.po_id,
            PurchaseOrderItem.material_id == Material.material_id,
            contains_text(text, Material.material_code, Material.material_name),
        ),
    ]
    if po_id := document_id(text, "PO"):
        conditions.append(PurchaseOrder.po_id == po_id)
    return or_(*conditions)


def _accepted():
    """How much of each order line passed inspection. Lines without any are missing."""
    return (
        select(
            GoodsReceiptItem.po_item_id,
            func.sum(QualityInspection.accepted_quantity, type_=QUANTITY).label("quantity"),
        )
        .join(GoodsReceiptItem.inspection)
        .group_by(GoodsReceiptItem.po_item_id)
        .subquery()
    )


def _ordered():
    """How much of each requisition line is on orders. Each order counts as described below."""
    accepted = _accepted()
    counted = case(
        (PurchaseOrder.status == OrderStatus.CANCELLED, 0),
        (
            PurchaseOrder.status == OrderStatus.CLOSED,
            func.least(PurchaseOrderItem.quantity, func.coalesce(accepted.c.quantity, 0)),
        ),
        else_=PurchaseOrderItem.quantity,
    )
    return (
        select(PurchaseOrderItem.req_item_id, func.sum(counted, type_=QUANTITY).label("quantity"))
        .join(PurchaseOrder, PurchaseOrder.po_id == PurchaseOrderItem.po_id)
        .outerjoin(accepted, accepted.c.po_item_id == PurchaseOrderItem.po_item_id)
        .group_by(PurchaseOrderItem.req_item_id)
    )


def ordered_by_line(
    session: Session, requisition_id: int, *, sent_only: bool = False, except_po_id: int | None = None
) -> dict[int, Decimal]:
    """How much of each requisition line is on orders, by req_item_id.

    A cancelled order counts as 0, and a closed one as what was accepted: the rest will not come, so it
    may be ordered again. A line that was never on any order is missing from the result.
    """
    query = _ordered().where(PurchaseOrder.requisition_id == requisition_id)
    if sent_only:
        query = query.where(PurchaseOrder.status != OrderStatus.DRAFT)
    if except_po_id is not None:
        query = query.where(PurchaseOrder.po_id != except_po_id)
    return {req_item_id: quantity for req_item_id, quantity in session.execute(query)}


@dataclass(frozen=True)
class Incoming:
    """What a supplier still has to deliver, or has delivered but nobody inspected yet."""

    material_id: int
    po_id: int
    expected_date: date
    quantity: Decimal


def incoming(session: Session, material_ids: Collection[int]) -> list[Incoming]:
    """The earliest first. An order that is still a draft brings nothing."""
    accepted = _accepted()
    due = PurchaseOrderItem.quantity - func.coalesce(accepted.c.quantity, 0, type_=QUANTITY)
    query = (
        select(PurchaseOrderItem.material_id, PurchaseOrder.po_id, PurchaseOrder.expected_date, due)
        .join(PurchaseOrder, PurchaseOrder.po_id == PurchaseOrderItem.po_id)
        .outerjoin(accepted, accepted.c.po_item_id == PurchaseOrderItem.po_item_id)
        .where(PurchaseOrder.status.in_(OPEN), PurchaseOrderItem.material_id.in_(material_ids), due > 0)
        .order_by(PurchaseOrder.expected_date, PurchaseOrder.po_id)
    )
    return [Incoming(*row) for row in session.execute(query)]


def requested(session: Session, material_ids: Collection[int]) -> dict[int, Decimal]:
    """By material: what is on requisitions that may still be ordered, but not on a sent order."""
    ordered = _ordered().where(PurchaseOrder.status != OrderStatus.DRAFT).subquery()
    remaining = RequisitionItem.quantity - func.coalesce(ordered.c.quantity, 0, type_=QUANTITY)
    query = (
        select(RequisitionItem.material_id, func.sum(func.greatest(remaining, 0), type_=QUANTITY))
        .join(Requisition, Requisition.requisition_id == RequisitionItem.requisition_id)
        .outerjoin(ordered, ordered.c.req_item_id == RequisitionItem.req_item_id)
        .where(
            Requisition.status.not_in((RequisitionStatus.REJECTED, RequisitionStatus.ORDERED)),
            RequisitionItem.material_id.in_(material_ids),
        )
        .group_by(RequisitionItem.material_id)
    )
    return {material_id: quantity for material_id, quantity in session.execute(query)}
