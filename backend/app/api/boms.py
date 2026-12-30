from fastapi import APIRouter

from app.api.products import Planner, ProductionReader
from app.db.session import SessionDep
from app.schemas.common import Page, PageDep
from app.schemas.production import BomCreate, BomOut, BomSummary, BomUpdate, SeenRevision
from app.services import boms

router = APIRouter(prefix="/production/boms", tags=["BOMs"])


@router.get("")
def list_boms(
    _user: ProductionReader, session: SessionDep, page: PageDep, product_id: int | None = None
) -> Page[BomSummary]:
    """Newest first."""
    return boms.list_boms(session, page, product_id)


@router.post("", status_code=201)
def create_bom(user: Planner, session: SessionDep, data: BomCreate) -> BomOut:
    """Save the next version of a product's BOM as a draft."""
    return boms.create(session, user, data)


@router.get("/{bom_id}")
def get_bom(user: ProductionReader, session: SessionDep, bom_id: int) -> BomOut:
    return boms.get_bom(session, user, bom_id)


@router.put("/{bom_id}")
def update_bom(user: Planner, session: SessionDep, bom_id: int, data: BomUpdate) -> BomOut:
    """Replace the content of a draft."""
    return boms.update(session, user, bom_id, data)


@router.post("/{bom_id}/activate")
def activate_bom(user: Planner, session: SessionDep, bom_id: int, data: SeenRevision) -> BomOut:
    """Use it from its first day on. The version before it ends the day before."""
    return boms.activate(session, user, bom_id, data)


@router.post("/{bom_id}/retire")
def retire_bom(user: Planner, session: SessionDep, bom_id: int) -> BomOut:
    """No new plan uses it. Confirmed plans keep it."""
    return boms.retire(session, user, bom_id)
