"""Rules for warehouses."""

from sqlalchemy.orm import Session

from app.core.errors import invalid_field
from app.models import Warehouse
from app.repositories import master_data
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.master_data import WarehouseCreate, WarehouseOut, WarehouseUpdate
from app.services import records
from app.services.records import Duplicate, RecordType

WAREHOUSE = RecordType(
    model=Warehouse,
    entity_type="warehouse",
    audited=("warehouse_code", "warehouse_name", "location"),
    title=lambda warehouse: f"{warehouse.warehouse_code} {warehouse.warehouse_name}",
    duplicates={
        "uq_warehouses_warehouse_code": Duplicate(
            "code_taken", "warehouse_code", "Another warehouse already has this code."
        )
    },
)


def list_warehouses(
    session: Session, page: PageRequest, sort: str, search: str | None, is_active: bool | None
) -> Page[WarehouseOut]:
    found, total = master_data.search_warehouses(session, page, sort, search, is_active)
    return to_page([WarehouseOut.model_validate(warehouse) for warehouse in found], total, page)


def find_active(session: Session, warehouse_id: int, field: str = "warehouse_id") -> Warehouse:
    """field is where the page shows a problem."""
    warehouse = session.get(Warehouse, warehouse_id)
    if warehouse is None:
        raise invalid_field(field, "Choose a warehouse from the list.")
    if not warehouse.is_active:
        raise invalid_field(field, f"{warehouse.warehouse_code} is deactivated. Choose another warehouse.")
    return warehouse


def create_warehouse(session: Session, actor_id: int | None, data: WarehouseCreate) -> WarehouseOut:
    warehouse = Warehouse(**data.model_dump())
    records.create(session, WAREHOUSE, actor_id, warehouse)
    return WarehouseOut.model_validate(warehouse)


def update_warehouse(
    session: Session, actor_id: int, warehouse_id: int, data: WarehouseUpdate
) -> WarehouseOut:
    warehouse = records.lock(session, WAREHOUSE, warehouse_id)
    records.update(session, WAREHOUSE, actor_id, warehouse, data.model_dump(exclude_unset=True))
    return WarehouseOut.model_validate(warehouse)


def set_active(session: Session, actor_id: int, warehouse_id: int, is_active: bool) -> WarehouseOut:
    warehouse = records.lock(session, WAREHOUSE, warehouse_id)
    records.set_active(session, WAREHOUSE, actor_id, warehouse, is_active)
    return WarehouseOut.model_validate(warehouse)
