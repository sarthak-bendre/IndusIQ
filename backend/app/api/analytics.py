from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import CurrentUserDep, require_permission
from app.core.dates import company_today
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.analytics import (
    Dashboard,
    InspectedGoods,
    InventoryReport,
    Period,
    PeriodDep,
    ProcurementReport,
    PurchaseFilter,
    ScoreReport,
    StockedMaterial,
)
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.schemas.planning import IdleFilter, IdleStockReport, PriceIncreaseReport, ReorderAdvice
from app.services import analytics, price_changes, reorder, slow_stock, supplier_scores

router = APIRouter(prefix="/analytics", tags=["Reports"])

SpendReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SPEND_VIEW))]
ScoreReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_VIEW_SCORES))]
StockReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.STOCK_VIEW))]
# Whoever sees what the stock is worth may also see how much of it is too much.
IdleStockReader = Annotated[
    CurrentUser, Depends(require_permission(PermissionCode.STOCK_VIEW, PermissionCode.SPEND_VIEW))
]
PriceReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_VIEW_PRICES))]
IdleFilterDep = Annotated[IdleFilter, Query()]
Category = Annotated[str | None, Query(max_length=60)]


class CsvFile(Response):
    media_type = "text/csv; charset=utf-8"


def _download(content: str, name: str, period: Period | None = None) -> CsvFile:
    """Without a period, the figures are those of today."""
    days = f"{period.from_date}-to-{period.to_date}" if period else company_today()
    filename = f"{name}-{days}.csv"
    return CsvFile(content, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/dashboard")
def get_dashboard(user: CurrentUserDep, session: SessionDep) -> Dashboard:
    """The figures this role may look into. The others are empty."""
    return analytics.get_dashboard(session, user)


@router.get("/inventory")
def get_inventory_report(_user: SpendReader, session: SessionDep, period: PeriodDep) -> InventoryReport:
    return analytics.get_inventory_report(session, period)


@router.get("/inventory/materials")
def list_stocked_materials(
    _user: SpendReader, session: SessionDep, period: PeriodDep, page: PageDep, category: Category = None
) -> Page[StockedMaterial]:
    """What the stock value at the end of the last day is made of, the most valuable first."""
    return analytics.list_stocked_materials(session, period, category, page)


@router.get("/inventory/export", response_class=CsvFile)
def export_stocked_materials(
    _user: SpendReader, session: SessionDep, period: PeriodDep, category: Category = None
):
    """The same list, complete, for a spreadsheet."""
    return _download(analytics.export_stocked_materials(session, period, category), "stock-value", period)


@router.get("/procurement")
def get_procurement_report(_user: SpendReader, session: SessionDep, period: PeriodDep) -> ProcurementReport:
    return analytics.get_procurement_report(session, period)


@router.get("/procurement/purchases")
def list_purchases(
    user: SpendReader,
    session: SessionDep,
    period: PeriodDep,
    page: PageDep,
    filters: Annotated[PurchaseFilter, Query()],
) -> Page[InspectedGoods]:
    """What the spending is made of, the latest first."""
    return analytics.list_purchases(session, user, period, filters, page)


@router.get("/procurement/export", response_class=CsvFile)
def export_purchases(
    user: SpendReader, session: SessionDep, period: PeriodDep, filters: Annotated[PurchaseFilter, Query()]
):
    """The same list, complete, for a spreadsheet."""
    return _download(analytics.export_purchases(session, user, period, filters), "spending", period)


@router.get("/suppliers")
def list_scores(_user: ScoreReader, session: SessionDep, period: PeriodDep) -> ScoreReport:
    """Every supplier with orders or deliveries in the period, the best first."""
    return supplier_scores.list_scores(session, period)


@router.get("/suppliers/export", response_class=CsvFile)
def export_scores(_user: ScoreReader, session: SessionDep, period: PeriodDep):
    return _download(analytics.export_scores(session, period), "supplier-scores", period)


# What to do about stock and prices. The figures of the first two are those of today.


@router.get("/reorder")
def list_reorder(user: StockReader, session: SessionDep, page: PageDep) -> Page[ReorderAdvice]:
    """What is down to its reorder point, and how much to order. The first to run out comes first."""
    return reorder.list_due(session, user, page)


@router.get("/reorder/export", response_class=CsvFile)
def export_reorder(user: StockReader, session: SessionDep):
    return _download(reorder.export_due(session, user), "reorder")


@router.get("/reorder/{material_id}")
def get_reorder_advice(user: StockReader, session: SessionDep, material_id: int) -> ReorderAdvice:
    """The calculation for one material, also if there is enough of it."""
    return reorder.get_advice(session, user, material_id)


@router.get("/excess-stock")
def get_idle_stock(
    user: IdleStockReader, session: SessionDep, page: PageDep, filters: IdleFilterDep
) -> IdleStockReport:
    """Stock that nobody used for a long time, and stock that is more than anyone needs."""
    return slow_stock.get_report(session, user, filters, page)


@router.get("/excess-stock/export", response_class=CsvFile)
def export_idle_stock(user: IdleStockReader, session: SessionDep, filters: IdleFilterDep):
    return _download(slow_stock.export(session, user, filters), "slow-and-excess-stock")


@router.get("/price-increases")
def list_price_increases(
    _user: PriceReader, session: SessionDep, period: PeriodDep, page: PageDep
) -> PriceIncreaseReport:
    """Orders sent in the period at a clearly higher price than the last order for the same material."""
    return price_changes.list_increases(session, period, page)


@router.get("/price-increases/export", response_class=CsvFile)
def export_price_increases(_user: PriceReader, session: SessionDep, period: PeriodDep):
    return _download(price_changes.export_increases(session, period), "price-increases", period)
