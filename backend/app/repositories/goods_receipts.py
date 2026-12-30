from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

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
from app.schemas.orders import GoodsReceiptFilter

ITEMS = selectinload(GoodsReceipt.items)
DETAILS = (
    joinedload(GoodsReceipt.order).joinedload(PurchaseOrder.supplier),
    joinedload(GoodsReceipt.warehouse),
    joinedload(GoodsReceipt.receiver),
    ITEMS.joinedload(GoodsReceiptItem.order_item).joinedload(PurchaseOrderItem.material),
    ITEMS.joinedload(GoodsReceiptItem.inspection).joinedload(QualityInspection.inspector),
)


def get(session: Session, receipt_id: int) -> GoodsReceipt | None:
    return session.scalar(
        select(GoodsReceipt)
        .where(GoodsReceipt.receipt_id == receipt_id)
        .options(*DETAILS)
        .execution_options(populate_existing=True)
    )


def search(
    session: Session, page: PageRequest, filters: GoodsReceiptFilter
) -> tuple[list[GoodsReceipt], int]:
    query = select(GoodsReceipt).options(*DETAILS)
    if filters.search:
        query = query.where(_matches(filters.search))
    if filters.status is not None:
        query = query.where(GoodsReceipt.status == filters.status)
    return fetch_page(session, query, page, filters.sort, {"created_at": GoodsReceipt.receipt_id})


def _matches(text: str):
    conditions = [
        contains_text(text, GoodsReceipt.delivery_note),
        exists().where(
            PurchaseOrder.po_id == GoodsReceipt.po_id,
            PurchaseOrder.supplier_id == Supplier.supplier_id,
            contains_text(text, Supplier.name),
        ),
        exists().where(
            GoodsReceiptItem.receipt_id == GoodsReceipt.receipt_id,
            GoodsReceiptItem.po_item_id == PurchaseOrderItem.po_item_id,
            PurchaseOrderItem.material_id == Material.material_id,
            contains_text(text, Material.material_code, Material.material_name),
        ),
    ]
    if receipt_id := document_id(text, "GR"):
        conditions.append(GoodsReceipt.receipt_id == receipt_id)
    if po_id := document_id(text, "PO"):
        conditions.append(GoodsReceipt.po_id == po_id)
    return or_(*conditions)
