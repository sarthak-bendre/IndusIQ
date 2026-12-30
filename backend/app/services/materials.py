"""Rules for materials."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import SEES_STANDARD_COST
from app.models import Material
from app.repositories import boms, inventory, master_data, requisitions
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.master_data import MaterialCreate, MaterialOut, MaterialUpdate, Unit
from app.services import records
from app.services.records import Duplicate, RecordType

MATERIAL = RecordType(
    model=Material,
    entity_type="material",
    audited=(
        "material_code",
        "material_name",
        "category",
        "unit",
        "standard_cost",
        "safety_stock",
        "reorder_level",
    ),
    title=lambda material: f"{material.material_code} {material.material_name}",
    duplicates={
        "uq_materials_material_code": Duplicate(
            "code_taken", "material_code", "Another material already has this code."
        )
    },
)


def list_materials(
    session: Session,
    user: CurrentUser,
    page: PageRequest,
    sort: str,
    search: str | None,
    category: str | None,
    is_active: bool | None,
) -> Page[MaterialOut]:
    found, total = master_data.search_materials(session, page, sort, search, category, is_active)
    return to_page([_to_out(material, user) for material in found], total, page)


def list_categories(session: Session) -> list[str]:
    return master_data.list_categories(session)


def get_material(session: Session, user: CurrentUser, material_id: int) -> MaterialOut:
    return _to_out(records.find(session, MATERIAL, material_id), user)


def create_material(session: Session, user: CurrentUser | None, data: MaterialCreate) -> MaterialOut:
    """Scripts pass None as the user."""
    check_whole(data.unit, safety_stock=data.safety_stock, reorder_level=data.reorder_level)
    material = Material(**data.model_dump())
    material.category = _known_spelling(session, data.category)
    records.create(session, MATERIAL, user and user.user_id, material)
    return _to_out(material, user)


def update_material(session: Session, user: CurrentUser, material_id: int, data: MaterialUpdate) -> MaterialOut:
    material = records.lock(session, MATERIAL, material_id)
    changes = data.model_dump(exclude_unset=True)
    if "category" in changes:
        changes["category"] = _known_spelling(session, changes["category"])

    unit = changes.get("unit", material.unit)
    if unit != material.unit and (
        master_data.has_suppliers(session, material_id)
        or inventory.has_balance(session, material_id)
        or requisitions.uses_material(session, material_id)
        or boms.uses_material(session, material_id)
    ):
        message = f"This material is already in use, counted in {material.unit}. Add a new material instead."
        raise AppError("unit_in_use", message, fields={"unit": message})
    check_whole(
        unit,
        safety_stock=changes.get("safety_stock", material.safety_stock),
        reorder_level=changes.get("reorder_level", material.reorder_level),
    )
    records.update(session, MATERIAL, user.user_id, material, changes)
    return _to_out(material, user)


def set_active(session: Session, user: CurrentUser, material_id: int, is_active: bool) -> MaterialOut:
    material = records.lock(session, MATERIAL, material_id)
    records.set_active(session, MATERIAL, user.user_id, material, is_active)
    return _to_out(material, user)


def check_whole(unit: str, **quantities: Decimal | None) -> None:
    """Refuse 2.5 bearings, but allow 2.5 kg."""
    if not Unit(unit).is_whole:
        return
    message = f"Use a whole number, because this material is counted in {unit}."
    fields = {name: message for name, value in quantities.items() if value is not None and value % 1}
    if fields:
        raise AppError("validation_error", "Some fields are not valid.", status_code=422, fields=fields)


def _known_spelling(session: Session, category: str) -> str:
    """Use the spelling already in use, so "bearings" does not start a second category."""
    for known in master_data.list_categories(session):
        if known.lower() == category.lower():
            return known
    return category


def _to_out(material: Material, user: CurrentUser | None) -> MaterialOut:
    out = MaterialOut.model_validate(material)
    if user is None or not user.can(*SEES_STANDARD_COST):
        out.standard_cost = None
    return out
