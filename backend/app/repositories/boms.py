"""Products and their BOM versions."""

from collections.abc import Collection
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Bom, BomItem, Product
from app.repositories.records import contains_text, fetch_page
from app.schemas.common import PageRequest
from app.schemas.production import BomStatus

PRODUCT_SORT = {"product_code": Product.product_code, "product_name": Product.product_name}
DETAILS = (
    joinedload(Bom.product),
    joinedload(Bom.creator),
    selectinload(Bom.items).joinedload(BomItem.material),
)


def search_products(
    session: Session, page: PageRequest, sort: str, search: str | None, is_active: bool | None
) -> tuple[list[Product], int]:
    query = select(Product)
    if search:
        query = query.where(contains_text(search, Product.product_code, Product.product_name))
    if is_active is not None:
        query = query.where(Product.is_active == is_active)
    return fetch_page(session, query, page, sort, PRODUCT_SORT)


def get(session: Session, bom_id: int) -> Bom | None:
    return session.scalar(
        select(Bom).where(Bom.bom_id == bom_id).options(*DETAILS).execution_options(populate_existing=True)
    )


def search(session: Session, page: PageRequest, product_id: int | None) -> tuple[list[Bom], int]:
    """Newest version first."""
    query = select(Bom).options(*DETAILS)
    if product_id is not None:
        query = query.where(Bom.product_id == product_id)
    return fetch_page(session, query, page, "-newest", {"newest": Bom.bom_id})


def of_product(session: Session, product_id: int, status: BomStatus) -> list[Bom]:
    """Earliest first."""
    query = select(Bom).where(Bom.product_id == product_id, Bom.status == status)
    return list(
        session.scalars(query.order_by(Bom.effective_from).execution_options(populate_existing=True))
    )


def last_version(session: Session, product_id: int) -> int:
    return session.scalar(select(func.max(Bom.version)).where(Bom.product_id == product_id)) or 0


def active_on(session: Session, product_ids: Collection[int], day: date) -> dict[int, Bom]:
    """The version of each product that applies on this day, by product ID."""
    query = select(Bom).where(
        Bom.product_id.in_(product_ids),
        Bom.status == BomStatus.ACTIVE,
        Bom.effective_from <= day,
        or_(Bom.effective_to.is_(None), Bom.effective_to >= day),
    )
    return {bom.product_id: bom for bom in session.scalars(query.options(*DETAILS))}


def uses_material(session: Session, material_id: int) -> bool:
    query = select(BomItem.bom_item_id).where(BomItem.material_id == material_id)
    return session.scalar(query.limit(1)) is not None
