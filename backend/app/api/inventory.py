from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query

from app.api.access import require_permission
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.analytics import LowStock
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep, SearchText
from app.schemas.inventory import (
    AdjustmentCreate,
    BalanceOut,
    BalanceSort,
    IssueCreate,
    MovementFilter,
    MovementOut,
    ReceiptCreate,
    StockChange,
    TransferCreate,
)
from app.services import analytics, inventory

router = APIRouter(prefix="/inventory", tags=["Stock"])

StockReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.STOCK_VIEW))]
StockMover = Annotated[CurrentUser, Depends(require_permission(PermissionCode.STOCK_MOVE))]
RequestKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=80,
        description="A new random value for each action. Sending the same one again changes nothing"
        " and returns the first result.",
    ),
]


@router.get("")
def list_balances(
    _user: StockReader,
    session: SessionDep,
    page: PageDep,
    sort: BalanceSort = "material_code",
    search: SearchText = None,
    warehouse_id: int | None = None,
    in_stock: bool | None = None,
) -> Page[BalanceOut]:
    """One row for each material in each warehouse that has ever held it, unless it is empty and closed."""
    return inventory.list_balances(session, page, sort, search, warehouse_id, in_stock)


@router.get("/low")
def list_low_stock(_user: StockReader, session: SessionDep, page: PageDep) -> Page[LowStock]:
    """Materials whose free stock has come down to the reorder level or the safety stock."""
    return analytics.list_low_stock(session, page)


@router.get("/movements")
def list_movements(
    _user: StockReader, session: SessionDep, page: PageDep, filters: Annotated[MovementFilter, Query()]
) -> Page[MovementOut]:
    """Every change to stock, newest first."""
    return inventory.list_movements(session, page, filters)


@router.post("/receipts", status_code=201)
def receive_stock(
    user: StockMover, session: SessionDep, request_key: RequestKey, data: ReceiptCreate
) -> StockChange:
    """Add stock that has no purchase order, such as opening stock."""
    return inventory.receive(session, user.user_id, request_key, data)


@router.post("/issues", status_code=201)
def issue_stock(
    user: StockMover, session: SessionDep, request_key: RequestKey, data: IssueCreate
) -> StockChange:
    """Take stock out for use."""
    return inventory.issue(session, user.user_id, request_key, data)


@router.post("/transfers", status_code=201)
def transfer_stock(
    user: StockMover, session: SessionDep, request_key: RequestKey, data: TransferCreate
) -> StockChange:
    """Move stock between two warehouses."""
    return inventory.transfer(session, user.user_id, request_key, data)


@router.post("/adjustments", status_code=201)
def adjust_stock(
    user: StockMover, session: SessionDep, request_key: RequestKey, data: AdjustmentCreate
) -> StockChange:
    """Correct the balance after counting."""
    return inventory.adjust(session, user.user_id, request_key, data)
