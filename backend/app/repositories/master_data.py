from collections.abc import Collection
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from app.models import Material, Supplier, SupplierMaterial, Warehouse
from app.repositories.records import contains_text, fetch_page
from app.schemas.common import PageRequest

MATERIAL_SORT = {
    "material_code": Material.material_code,
    "material_name": func.lower(Material.material_name),
    "category": func.lower(Material.category),
}
WAREHOUSE_SORT = {
    "warehouse_code": Warehouse.warehouse_code,
    "warehouse_name": func.lower(Warehouse.warehouse_name),
}
SUPPLIER_SORT = {"name": func.lower(Supplier.name), "created_at": Supplier.created_at}


def search_materials(
    session: Session,
    page: PageRequest,
    sort: str,
    search: str | None,
    category: str | None,
    is_active: bool | None,
) -> tuple[list[Material], int]:
    query = select(Material)
    if search:
        query = query.where(contains_text(search, Material.material_code, Material.material_name))
    if category:
        query = query.where(Material.category == category)
    if is_active is not None:
        query = query.where(Material.is_active == is_active)
    return fetch_page(session, query, page, sort, MATERIAL_SORT)


def list_categories(session: Session) -> list[str]:
    return list(session.scalars(select(Material.category).distinct().order_by(Material.category)))


def search_warehouses(
    session: Session, page: PageRequest, sort: str, search: str | None, is_active: bool | None
) -> tuple[list[Warehouse], int]:
    query = select(Warehouse)
    if search:
        columns = (Warehouse.warehouse_code, Warehouse.warehouse_name, Warehouse.location)
        query = query.where(contains_text(search, *columns))
    if is_active is not None:
        query = query.where(Warehouse.is_active == is_active)
    return fetch_page(session, query, page, sort, WAREHOUSE_SORT)


def search_suppliers(
    session: Session, page: PageRequest, sort: str, search: str | None, is_active: bool | None
) -> tuple[list[Supplier], int]:
    query = select(Supplier)
    if search:
        query = query.where(contains_text(search, Supplier.name, Supplier.contact_person, Supplier.email))
    if is_active is not None:
        query = query.where(Supplier.is_active == is_active)
    return fetch_page(session, query, page, sort, SUPPLIER_SORT)


def list_supplier_materials(
    session: Session, page: PageRequest, *, supplier_id: int | None = None, material_id: int | None = None
) -> tuple[list[SupplierMaterial], int]:
    """What one supplier sells, sorted by material code, or who sells one material, sorted by supplier."""
    query = (
        select(SupplierMaterial)
        .join(SupplierMaterial.supplier)
        .join(SupplierMaterial.material)
        .options(contains_eager(SupplierMaterial.supplier), contains_eager(SupplierMaterial.material))
    )
    if supplier_id is not None:
        query = query.where(SupplierMaterial.supplier_id == supplier_id)
        return fetch_page(session, query, page, "code", {"code": Material.material_code})
    query = query.where(SupplierMaterial.material_id == material_id)
    return fetch_page(session, query, page, "name", {"name": func.lower(Supplier.name)})


def lock_supplier_material(session: Session, supplier_id: int, material_id: int) -> SupplierMaterial | None:
    return session.scalar(
        select(SupplierMaterial)
        .where(SupplierMaterial.supplier_id == supplier_id, SupplierMaterial.material_id == material_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def current_price(session: Session, supplier_id: int, material_id: int) -> Decimal | None:
    return session.scalar(
        select(SupplierMaterial.unit_price).where(
            SupplierMaterial.supplier_id == supplier_id,
            SupplierMaterial.material_id == material_id,
            SupplierMaterial.is_active == True,  # noqa: E712
        )
    )


def lock_materials(session: Session, material_ids: Collection[int]) -> dict[int, Material]:
    """Locked, so a unit cannot change while something is recorded in it. Always in the same order."""
    query = select(Material).where(Material.material_id.in_(material_ids)).order_by(Material.material_id)
    found = session.scalars(query.with_for_update().execution_options(populate_existing=True))
    return {material.material_id: material for material in found}


def materials_with(session: Session, words: Collection[str]) -> list[Material]:
    """Those that have every word in their code or name."""
    columns = Material.material_code, Material.material_name
    query = select(Material).where(*(contains_text(word, *columns) for word in words))
    return list(session.scalars(query.order_by(Material.material_code)))


def suppliers_with(session: Session, words: Collection[str]) -> list[Supplier]:
    query = select(Supplier).where(*(contains_text(word, Supplier.name) for word in words))
    return list(session.scalars(query.order_by(func.lower(Supplier.name), Supplier.supplier_id)))


def has_suppliers(session: Session, material_id: int) -> bool:
    query = select(SupplierMaterial.supplier_material_id).where(SupplierMaterial.material_id == material_id)
    return session.scalar(query.limit(1)) is not None
