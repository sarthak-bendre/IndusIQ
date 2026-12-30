from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.access import require_permission
from app.api.inventory import RequestKey, StockMover
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.schemas.orders import (
    EndRequest,
    GoodsReceiptCreate,
    GoodsReceiptOut,
    OrderCreate,
    OrderDocument,
    OrderFilter,
    OrderOut,
    OrderSummary,
    OrderUpdate,
)
from app.schemas.requisitions import SeenVersion
from app.services import goods_receipts, purchase_orders

router = APIRouter(prefix="/procurement/purchase-orders", tags=["Purchase orders"])

# Everyone who asks for, approves, orders or receives goods. Prices depend on another permission.
OrderReader = Annotated[
    CurrentUser,
    Depends(
        require_permission(
            PermissionCode.PURCHASE_ORDER_MANAGE,
            PermissionCode.STOCK_MOVE,
            PermissionCode.REQUISITION_CREATE,
            PermissionCode.REQUISITION_APPROVE,
            PermissionCode.REQUISITION_APPROVE_HIGH_VALUE,
        )
    ),
]
Buyer = Annotated[CurrentUser, Depends(require_permission(PermissionCode.PURCHASE_ORDER_MANAGE))]
SeesPrices = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_VIEW_PRICES))]


@router.get("")
def list_orders(
    user: OrderReader, session: SessionDep, page: PageDep, filters: Annotated[OrderFilter, Query()]
) -> Page[OrderSummary]:
    return purchase_orders.list_orders(session, user, page, filters)


@router.post("", status_code=201)
def create_order(user: Buyer, _sees_prices: SeesPrices, session: SessionDep, data: OrderCreate) -> OrderOut:
    """Save a draft for one supplier, from lines of an approved requisition."""
    return purchase_orders.create(session, user, data)


@router.get("/{po_id}")
def get_order(user: OrderReader, session: SessionDep, po_id: int) -> OrderOut:
    return purchase_orders.get_order(session, user, po_id)


@router.get("/{po_id}/document")
def get_document(user: OrderReader, _sees_prices: SeesPrices, session: SessionDep, po_id: int) -> OrderDocument:
    """What the printed order shows."""
    return purchase_orders.get_document(session, user, po_id)


@router.put("/{po_id}")
def update_order(
    user: Buyer, _sees_prices: SeesPrices, session: SessionDep, po_id: int, data: OrderUpdate
) -> OrderOut:
    """Replace the content of a draft."""
    return purchase_orders.update(session, user, po_id, data)


@router.post("/{po_id}/send")
def send_order(user: Buyer, session: SessionDep, po_id: int, data: SeenVersion) -> OrderOut:
    """Record that the supplier has the order. This sends no email."""
    return purchase_orders.send(session, user, po_id, data)


@router.post("/{po_id}/cancel")
def cancel_order(user: Buyer, session: SessionDep, po_id: int, data: EndRequest) -> OrderOut:
    """Only before the first delivery."""
    return purchase_orders.cancel(session, user, po_id, data)


@router.post("/{po_id}/close")
def close_order(user: Buyer, session: SessionDep, po_id: int, data: EndRequest) -> OrderOut:
    """Expect nothing more. Needs a reason if something is still due."""
    return purchase_orders.close(session, user, po_id, data)


@router.post("/{po_id}/receipts", status_code=201)
def receive_goods(
    user: StockMover, session: SessionDep, request_key: RequestKey, po_id: int, data: GoodsReceiptCreate
) -> GoodsReceiptOut:
    """Record a delivery, or a part of one. It becomes stock after inspection."""
    return goods_receipts.receive(session, user.user_id, po_id, request_key, data)
