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
    Supplier,
)
from app.repositories.records import contains_text, document_id, fetch_page
from app.schemas.common import PageRequest
from app.schemas.orders import OrderFilter, OrderStatus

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
    if filters.status is not None:
        query = query.where(PurchaseOrder.status == filters.status)
    if filters.late:
        query = query.where(PurchaseOrder.status.in_(OPEN), PurchaseOrder.expected_date < utc_now().date())
    if filters.requisition_id is not None:
        query = query.where(PurchaseOrder.requisition_id == filters.requisition_id)
    columns = {"created_at": PurchaseOrder.po_id, "expected_date": PurchaseOrder.expected_date}
    return fetch_page(session, query, page, filters.sort, columns)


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


def ordered_by_line(
    session: Session, requisition_id: int, *, sent_only: bool = False, except_po_id: int | None = None
) -> dict[int, Decimal]:
    """How much of each requisition line is on orders, by req_item_id.

    A cancelled order counts as 0, and a closed one as what was accepted: the rest will not come, so it
    may be ordered again. A line that was never on any order is missing from the result.
    """
    accepted = (
        select(
            GoodsReceiptItem.po_item_id,
            func.sum(QualityInspection.accepted_quantity, type_=QUANTITY).label("quantity"),
        )
        .join(GoodsReceiptItem.inspection)
        .group_by(GoodsReceiptItem.po_item_id)
        .subquery()
    )
    counted = case(
        (PurchaseOrder.status == OrderStatus.CANCELLED, 0),
        (
            PurchaseOrder.status == OrderStatus.CLOSED,
            func.least(PurchaseOrderItem.quantity, func.coalesce(accepted.c.quantity, 0)),
        ),
        else_=PurchaseOrderItem.quantity,
    )
    query = (
        select(PurchaseOrderItem.req_item_id, func.sum(counted, type_=QUANTITY))
        .join(PurchaseOrder, PurchaseOrder.po_id == PurchaseOrderItem.po_id)
        .outerjoin(accepted, accepted.c.po_item_id == PurchaseOrderItem.po_item_id)
        .where(PurchaseOrder.requisition_id == requisition_id)
        .group_by(PurchaseOrderItem.req_item_id)
    )
    if sent_only:
        query = query.where(PurchaseOrder.status != OrderStatus.DRAFT)
    if except_po_id is not None:
        query = query.where(PurchaseOrder.po_id != except_po_id)
    return {req_item_id: quantity for req_item_id, quantity in session.execute(query)}
