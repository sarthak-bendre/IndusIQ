"""Rules for suppliers and the materials they sell."""

from sqlalchemy.orm import Session

from app.core.errors import AppError, invalid_field
from app.core.permissions import SEES_SUPPLIER_PRICE
from app.models import Material, Supplier, SupplierMaterial
from app.repositories import master_data
from app.repositories.records import lock as lock_row
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.master_data import (
    SupplierCreate,
    SupplierMaterialCreate,
    SupplierMaterialOut,
    SupplierMaterialUpdate,
    SupplierOut,
    SupplierUpdate,
)
from app.services import records
from app.services.materials import MATERIAL, check_whole
from app.services.records import Duplicate, RecordType

SUPPLIER = RecordType(
    model=Supplier,
    entity_type="supplier",
    audited=("name", "contact_person", "email", "phone", "address", "payment_terms"),
    title=lambda supplier: supplier.name,
    duplicates={
        "uq_suppliers_name_key": Duplicate("name_taken", "name", "Another supplier already has this name.")
    },
)
SUPPLIER_MATERIAL = RecordType(
    model=SupplierMaterial,
    entity_type="supplier_material",
    audited=("supplier_part_number", "unit_price", "lead_time_days", "min_order_quantity", "pack_size"),
    title=lambda offer: f"{offer.material.material_code} from {offer.supplier.name}",
    duplicates={
        "uq_supplier_materials_supplier_id_material_id": Duplicate(
            "already_added", "material_id", "This supplier already has this material."
        )
    },
)


def list_suppliers(
    session: Session, page: PageRequest, sort: str, search: str | None, is_active: bool | None
) -> Page[SupplierOut]:
    found, total = master_data.search_suppliers(session, page, sort, search, is_active)
    return to_page([SupplierOut.model_validate(supplier) for supplier in found], total, page)


def get_supplier(session: Session, supplier_id: int) -> SupplierOut:
    return SupplierOut.model_validate(records.find(session, SUPPLIER, supplier_id))


def find_active(session: Session, supplier_id: int, field: str) -> Supplier:
    """field is where the page shows a problem."""
    supplier = session.get(Supplier, supplier_id)
    if supplier is None:
        raise invalid_field(field, "Choose a supplier from the list.")
    if not supplier.is_active:
        raise invalid_field(field, f"{supplier.name} is deactivated. Choose another supplier.")
    return supplier


def create_supplier(session: Session, actor_id: int | None, data: SupplierCreate) -> SupplierOut:
    supplier = Supplier(**data.model_dump())
    records.create(session, SUPPLIER, actor_id, supplier)
    return SupplierOut.model_validate(supplier)


def update_supplier(session: Session, actor_id: int, supplier_id: int, data: SupplierUpdate) -> SupplierOut:
    supplier = records.lock(session, SUPPLIER, supplier_id)
    records.update(session, SUPPLIER, actor_id, supplier, data.model_dump(exclude_unset=True))
    return SupplierOut.model_validate(supplier)


def set_supplier_active(session: Session, actor_id: int, supplier_id: int, is_active: bool) -> SupplierOut:
    supplier = records.lock(session, SUPPLIER, supplier_id)
    records.set_active(session, SUPPLIER, actor_id, supplier, is_active)
    return SupplierOut.model_validate(supplier)


# Supplier materials


def list_materials_of_supplier(
    session: Session, user: CurrentUser, supplier_id: int, page: PageRequest
) -> Page[SupplierMaterialOut]:
    records.find(session, SUPPLIER, supplier_id)
    offers, total = master_data.list_supplier_materials(session, page, supplier_id=supplier_id)
    return to_page([_to_out(offer, user) for offer in offers], total, page)


def list_suppliers_of_material(
    session: Session, user: CurrentUser, material_id: int, page: PageRequest
) -> Page[SupplierMaterialOut]:
    records.find(session, MATERIAL, material_id)
    offers, total = master_data.list_supplier_materials(session, page, material_id=material_id)
    return to_page([_to_out(offer, user) for offer in offers], total, page)


def add_material(
    session: Session, user: CurrentUser | None, supplier_id: int, data: SupplierMaterialCreate
) -> SupplierMaterialOut:
    """Scripts pass None as the user."""
    supplier = records.find(session, SUPPLIER, supplier_id)
    # Locked, so the material's unit cannot change while a price for that unit is being added.
    material = lock_row(session, Material, data.material_id)
    if material is None:
        message = "Choose a material from the list."
        raise AppError("validation_error", message, status_code=422, fields={"material_id": message})
    if not supplier.is_active:
        raise AppError("inactive", "This supplier is deactivated. Activate it first.")
    if not material.is_active:
        message = "This material is deactivated. Activate it first."
        raise AppError("inactive", message, fields={"material_id": message})
    check_whole(material.unit, min_order_quantity=data.min_order_quantity, pack_size=data.pack_size)

    offer = SupplierMaterial(supplier=supplier, material=material, **data.model_dump(exclude={"material_id"}))
    records.create(session, SUPPLIER_MATERIAL, user and user.user_id, offer)
    return _to_out(offer, user)


def update_material(
    session: Session, user: CurrentUser, supplier_id: int, material_id: int, data: SupplierMaterialUpdate
) -> SupplierMaterialOut:
    offer = _lock_offer(session, supplier_id, material_id)
    changes = data.model_dump(exclude_unset=True)
    check_whole(
        offer.material.unit,
        min_order_quantity=changes.get("min_order_quantity"),
        pack_size=changes.get("pack_size"),
    )
    records.update(session, SUPPLIER_MATERIAL, user.user_id, offer, changes)
    return _to_out(offer, user)


def set_material_active(
    session: Session, user: CurrentUser, supplier_id: int, material_id: int, is_active: bool
) -> SupplierMaterialOut:
    offer = _lock_offer(session, supplier_id, material_id)
    records.set_active(session, SUPPLIER_MATERIAL, user.user_id, offer, is_active)
    return _to_out(offer, user)


def _lock_offer(session: Session, supplier_id: int, material_id: int) -> SupplierMaterial:
    offer = master_data.lock_supplier_material(session, supplier_id, material_id)
    if offer is None:
        raise AppError("not_found", "This supplier does not have this material.", status_code=404)
    return offer


def _to_out(offer: SupplierMaterial, user: CurrentUser | None) -> SupplierMaterialOut:
    may_see_price = user is not None and user.can(*SEES_SUPPLIER_PRICE)
    return SupplierMaterialOut(
        supplier_id=offer.supplier.supplier_id,
        supplier_name=offer.supplier.name,
        supplier_is_active=offer.supplier.is_active,
        material_id=offer.material.material_id,
        material_code=offer.material.material_code,
        material_name=offer.material.material_name,
        material_is_active=offer.material.is_active,
        unit=offer.material.unit,
        supplier_part_number=offer.supplier_part_number,
        unit_price=offer.unit_price if may_see_price else None,
        lead_time_days=offer.lead_time_days,
        min_order_quantity=offer.min_order_quantity,
        pack_size=offer.pack_size,
        is_active=offer.is_active,
        created_at=offer.created_at,
    )
