from collections.abc import Collection

from sqlalchemy import func, select, union_all
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.models import Inventory, Material, StockMovement, Warehouse
from app.repositories.records import contains_text, fetch_page
from app.schemas.common import PageRequest
from app.schemas.inventory import MovementFilter

BALANCE_SORT = {"material_code": Material.material_code, "warehouse_code": Warehouse.warehouse_code}


def warehouses_with_balance(session: Session, material_id: int, warehouse_ids: Collection[int]) -> set[int]:
    return set(
        session.scalars(
            select(Inventory.warehouse_id).where(
                Inventory.material_id == material_id, Inventory.warehouse_id.in_(warehouse_ids)
            )
        )
    )


def lock_balance(session: Session, material_id: int, warehouse_id: int) -> Inventory:
    return session.scalars(
        select(Inventory)
        .where(Inventory.material_id == material_id, Inventory.warehouse_id == warehouse_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()


def has_balance(session: Session, material_id: int) -> bool:
    query = select(Inventory.inventory_id).where(Inventory.material_id == material_id)
    return session.scalar(query.limit(1)) is not None


def _balances():
    return (
        select(Inventory)
        .join(Inventory.material)
        .join(Inventory.warehouse)
        .options(contains_eager(Inventory.material), contains_eager(Inventory.warehouse))
    )


def search_balances(
    session: Session,
    page: PageRequest,
    sort: str,
    search: str | None,
    warehouse_id: int | None,
    in_stock: bool | None,
) -> tuple[list[Inventory], int]:
    query = _balances()
    if search:
        query = query.where(contains_text(search, Material.material_code, Material.material_name))
    if warehouse_id is not None:
        query = query.where(Inventory.warehouse_id == warehouse_id)
    if in_stock is not None:
        query = query.where(Inventory.quantity_on_hand > 0 if in_stock else Inventory.quantity_on_hand == 0)
    return fetch_page(session, query, page, sort, BALANCE_SORT)


def balances_of_material(session: Session, material_id: int) -> list[Inventory]:
    query = _balances().where(Inventory.material_id == material_id).order_by(Warehouse.warehouse_code)
    return list(session.scalars(query))


def search_movements(
    session: Session, page: PageRequest, filters: MovementFilter
) -> tuple[list[StockMovement], int]:
    """Newest first."""
    query = (
        select(StockMovement)
        .join(StockMovement.material)
        .options(
            contains_eager(StockMovement.material),
            joinedload(StockMovement.warehouse),
            joinedload(StockMovement.user),
            joinedload(StockMovement.other_half).joinedload(StockMovement.warehouse),
        )
    )
    if filters.search:
        columns = (Material.material_code, Material.material_name, StockMovement.reference_id)
        query = query.where(contains_text(filters.search, *columns))
    if filters.material_id is not None:
        query = query.where(StockMovement.material_id == filters.material_id)
    if filters.warehouse_id is not None:
        query = query.where(StockMovement.warehouse_id == filters.warehouse_id)
    if filters.movement_type is not None:
        query = query.where(StockMovement.movement_type == filters.movement_type)
    if filters.created_from is not None:
        query = query.where(StockMovement.created_at >= filters.created_from)
    if filters.created_before is not None:
        query = query.where(StockMovement.created_at < filters.created_before)
    return fetch_page(session, query, page, "-newest", {"newest": StockMovement.movement_id})


def find_mismatches(session: Session) -> list[tuple[int, int]]:
    """Material and warehouse IDs whose movements do not add up to the balance. Always empty, or
    something changed stock without going through services/inventory.py."""
    lines = union_all(
        select(Inventory.material_id, Inventory.warehouse_id, Inventory.quantity_on_hand.label("quantity")),
        select(StockMovement.material_id, StockMovement.warehouse_id, -StockMovement.quantity),
    ).subquery()
    query = (
        select(lines.c.material_id, lines.c.warehouse_id)
        .group_by(lines.c.material_id, lines.c.warehouse_id)
        .having(func.sum(lines.c.quantity) != 0)
    )
    return [tuple(row) for row in session.execute(query)]
