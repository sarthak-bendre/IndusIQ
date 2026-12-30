from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.access import require_permission
from app.api.inventory import StockReader
from app.api.suppliers import SupplierReader
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep, SearchText
from app.schemas.inventory import MaterialStock
from app.schemas.master_data import (
    MaterialCreate,
    MaterialOut,
    MaterialSort,
    MaterialUpdate,
    SupplierMaterialOut,
)
from app.services import inventory, materials, suppliers

router = APIRouter(prefix="/materials", tags=["Materials"])

MasterDataReader = Annotated[
    CurrentUser, Depends(require_permission(PermissionCode.STOCK_VIEW, PermissionCode.MATERIAL_MANAGE))
]
MasterDataEditor = Annotated[CurrentUser, Depends(require_permission(PermissionCode.MATERIAL_MANAGE))]


@router.get("")
def list_materials(
    user: MasterDataReader,
    session: SessionDep,
    page: PageDep,
    sort: MaterialSort = "material_code",
    search: SearchText = None,
    category: Annotated[str | None, Query(max_length=60)] = None,
    is_active: bool | None = None,
) -> Page[MaterialOut]:
    return materials.list_materials(session, user, page, sort, search, category, is_active)


@router.get("/categories")
def list_categories(_user: MasterDataReader, session: SessionDep) -> list[str]:
    return materials.list_categories(session)


@router.get("/{material_id}")
def get_material(user: MasterDataReader, session: SessionDep, material_id: int) -> MaterialOut:
    return materials.get_material(session, user, material_id)


@router.get("/{material_id}/suppliers")
def list_suppliers_of_material(
    user: SupplierReader, session: SessionDep, page: PageDep, material_id: int
) -> Page[SupplierMaterialOut]:
    """Who sells this material, sorted by supplier name."""
    return suppliers.list_suppliers_of_material(session, user, material_id, page)


@router.get("/{material_id}/stock")
def get_material_stock(_user: StockReader, session: SessionDep, material_id: int) -> MaterialStock:
    """The total, and how much is in each warehouse."""
    return inventory.get_material_stock(session, material_id)


@router.post("", status_code=201)
def create_material(user: MasterDataEditor, session: SessionDep, data: MaterialCreate) -> MaterialOut:
    return materials.create_material(session, user, data)


@router.patch("/{material_id}")
def update_material(
    user: MasterDataEditor, session: SessionDep, material_id: int, data: MaterialUpdate
) -> MaterialOut:
    return materials.update_material(session, user, material_id, data)


@router.post("/{material_id}/activate")
def activate_material(user: MasterDataEditor, session: SessionDep, material_id: int) -> MaterialOut:
    return materials.set_active(session, user, material_id, is_active=True)


@router.post("/{material_id}/deactivate")
def deactivate_material(user: MasterDataEditor, session: SessionDep, material_id: int) -> MaterialOut:
    """Stop new use of the material. Its history stays."""
    return materials.set_active(session, user, material_id, is_active=False)
