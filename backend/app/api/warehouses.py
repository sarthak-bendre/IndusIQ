from fastapi import APIRouter

from app.api.materials import MasterDataEditor, MasterDataReader
from app.db.session import SessionDep
from app.schemas.common import Page, PageDep, SearchText
from app.schemas.master_data import WarehouseCreate, WarehouseOut, WarehouseSort, WarehouseUpdate
from app.services import warehouses

router = APIRouter(prefix="/warehouses", tags=["Warehouses"])


@router.get("")
def list_warehouses(
    _user: MasterDataReader,
    session: SessionDep,
    page: PageDep,
    sort: WarehouseSort = "warehouse_code",
    search: SearchText = None,
    is_active: bool | None = None,
) -> Page[WarehouseOut]:
    return warehouses.list_warehouses(session, page, sort, search, is_active)


@router.post("", status_code=201)
def create_warehouse(user: MasterDataEditor, session: SessionDep, data: WarehouseCreate) -> WarehouseOut:
    return warehouses.create_warehouse(session, user.user_id, data)


@router.patch("/{warehouse_id}")
def update_warehouse(
    user: MasterDataEditor, session: SessionDep, warehouse_id: int, data: WarehouseUpdate
) -> WarehouseOut:
    return warehouses.update_warehouse(session, user.user_id, warehouse_id, data)


@router.post("/{warehouse_id}/activate")
def activate_warehouse(user: MasterDataEditor, session: SessionDep, warehouse_id: int) -> WarehouseOut:
    return warehouses.set_active(session, user.user_id, warehouse_id, is_active=True)


@router.post("/{warehouse_id}/deactivate")
def deactivate_warehouse(user: MasterDataEditor, session: SessionDep, warehouse_id: int) -> WarehouseOut:
    return warehouses.set_active(session, user.user_id, warehouse_id, is_active=False)
