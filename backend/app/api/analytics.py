from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import CurrentUserDep, require_permission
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
from app.services import analytics, supplier_scores

router = APIRouter(prefix="/analytics", tags=["Reports"])

SpendReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SPEND_VIEW))]
ScoreReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_VIEW_SCORES))]
Category = Annotated[str | None, Query(max_length=60)]


class CsvFile(Response):
    media_type = "text/csv; charset=utf-8"


def _download(content: str, name: str, period: Period) -> CsvFile:
    filename = f"{name}-{period.from_date}-to-{period.to_date}.csv"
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
