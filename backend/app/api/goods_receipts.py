from typing import Annotated

from fastapi import APIRouter, Query

from app.api.inventory import RequestKey, StockMover
from app.api.purchase_orders import OrderReader
from app.db.session import SessionDep
from app.schemas.common import Page, PageDep
from app.schemas.orders import GoodsReceiptFilter, GoodsReceiptOut, InspectionCreate
from app.services import goods_receipts

router = APIRouter(prefix="/procurement/receipts", tags=["Deliveries"])


@router.get("")
def list_receipts(
    _user: OrderReader, session: SessionDep, page: PageDep, filters: Annotated[GoodsReceiptFilter, Query()]
) -> Page[GoodsReceiptOut]:
    return goods_receipts.list_receipts(session, page, filters)


@router.get("/{receipt_id}")
def get_receipt(_user: OrderReader, session: SessionDep, receipt_id: int) -> GoodsReceiptOut:
    return goods_receipts.get_receipt(session, receipt_id)


@router.post("/{receipt_id}/inspect")
def inspect_receipt(
    user: StockMover, session: SessionDep, request_key: RequestKey, receipt_id: int, data: InspectionCreate
) -> GoodsReceiptOut:
    """Say how much of each line is good. That part is added to stock."""
    return goods_receipts.inspect(session, user.user_id, receipt_id, request_key, data)
