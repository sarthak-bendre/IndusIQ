from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.access import require_permission
from app.api.analytics import ScoreReader
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.analytics import DueOrder, InspectedGoods, PeriodDep, SupplierPerformance
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep, SearchText
from app.schemas.master_data import (
    SupplierCreate,
    SupplierMaterialCreate,
    SupplierMaterialOut,
    SupplierMaterialUpdate,
    SupplierOut,
    SupplierSort,
    SupplierUpdate,
)
from app.services import analytics, supplier_scores, suppliers

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])

SupplierReader = Annotated[
    CurrentUser,
    Depends(require_permission(PermissionCode.SUPPLIER_MANAGE, PermissionCode.SUPPLIER_VIEW_PRICES)),
]
SupplierEditor = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_MANAGE))]


def _require_price_access(
    user: SupplierEditor,
    _user: Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_VIEW_PRICES))],
) -> CurrentUser:
    return user


# What a supplier sells includes its price, so editing it needs both permissions.
OfferEditor = Annotated[CurrentUser, Depends(_require_price_access)]


@router.get("")
def list_suppliers(
    _user: SupplierReader,
    session: SessionDep,
    page: PageDep,
    sort: SupplierSort = "name",
    search: SearchText = None,
    is_active: bool | None = None,
) -> Page[SupplierOut]:
    return suppliers.list_suppliers(session, page, sort, search, is_active)


@router.get("/{supplier_id}")
def get_supplier(_user: SupplierReader, session: SessionDep, supplier_id: int) -> SupplierOut:
    return suppliers.get_supplier(session, supplier_id)


@router.post("", status_code=201)
def create_supplier(user: SupplierEditor, session: SessionDep, data: SupplierCreate) -> SupplierOut:
    return suppliers.create_supplier(session, user.user_id, data)


@router.patch("/{supplier_id}")
def update_supplier(
    user: SupplierEditor, session: SessionDep, supplier_id: int, data: SupplierUpdate
) -> SupplierOut:
    return suppliers.update_supplier(session, user.user_id, supplier_id, data)


@router.post("/{supplier_id}/activate")
def activate_supplier(user: SupplierEditor, session: SessionDep, supplier_id: int) -> SupplierOut:
    return suppliers.set_supplier_active(session, user.user_id, supplier_id, is_active=True)


@router.post("/{supplier_id}/deactivate")
def deactivate_supplier(user: SupplierEditor, session: SessionDep, supplier_id: int) -> SupplierOut:
    """Stop new use of the supplier. Its history stays."""
    return suppliers.set_supplier_active(session, user.user_id, supplier_id, is_active=False)


@router.get("/{supplier_id}/materials")
def list_supplier_materials(
    user: SupplierReader, session: SessionDep, page: PageDep, supplier_id: int
) -> Page[SupplierMaterialOut]:
    """What this supplier sells, sorted by material code."""
    return suppliers.list_materials_of_supplier(session, user, supplier_id, page)


@router.post("/{supplier_id}/materials", status_code=201)
def add_supplier_material(
    user: OfferEditor, session: SessionDep, supplier_id: int, data: SupplierMaterialCreate
) -> SupplierMaterialOut:
    return suppliers.add_material(session, user, supplier_id, data)


@router.patch("/{supplier_id}/materials/{material_id}")
def update_supplier_material(
    user: OfferEditor, session: SessionDep, supplier_id: int, material_id: int, data: SupplierMaterialUpdate
) -> SupplierMaterialOut:
    return suppliers.update_material(session, user, supplier_id, material_id, data)


@router.post("/{supplier_id}/materials/{material_id}/activate")
def activate_supplier_material(
    user: OfferEditor, session: SessionDep, supplier_id: int, material_id: int
) -> SupplierMaterialOut:
    return suppliers.set_material_active(session, user, supplier_id, material_id, is_active=True)


@router.post("/{supplier_id}/materials/{material_id}/deactivate")
def deactivate_supplier_material(
    user: OfferEditor, session: SessionDep, supplier_id: int, material_id: int
) -> SupplierMaterialOut:
    return suppliers.set_material_active(session, user, supplier_id, material_id, is_active=False)


@router.get("/{supplier_id}/performance")
def get_performance(
    _user: ScoreReader, session: SessionDep, supplier_id: int, period: PeriodDep
) -> SupplierPerformance:
    """The score with its parts, weights, dates and the number of orders it comes from."""
    return supplier_scores.get_performance(session, supplier_id, period)


@router.get("/{supplier_id}/performance/orders")
def list_due_orders(
    _user: ScoreReader, session: SessionDep, supplier_id: int, period: PeriodDep, page: PageDep
) -> Page[DueOrder]:
    """What delivery and reliability are worked out from, the latest first."""
    return supplier_scores.list_due_orders(session, supplier_id, period, page)


@router.get("/{supplier_id}/performance/goods")
def list_inspected_goods(
    user: ScoreReader, session: SessionDep, supplier_id: int, period: PeriodDep, page: PageDep
) -> Page[InspectedGoods]:
    """What quality and cost are worked out from, the latest first."""
    return analytics.list_goods_of_supplier(session, user, supplier_id, period, page)
