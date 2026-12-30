"""Rules for finished products."""

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.db.types import utc_now
from app.models import Product
from app.repositories import boms
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.production import ProductCreate, ProductOut, ProductUpdate
from app.services import records
from app.services.records import Duplicate, RecordType

PRODUCT = RecordType(
    model=Product,
    entity_type="product",
    audited=("product_code", "product_name"),
    title=lambda product: f"{product.product_code} {product.product_name}",
    duplicates={
        "uq_products_product_code": Duplicate(
            "code_taken", "product_code", "Another product already has this code."
        )
    },
)


def list_products(
    session: Session, page: PageRequest, sort: str, search: str | None, is_active: bool | None
) -> Page[ProductOut]:
    found, total = boms.search_products(session, page, sort, search, is_active)
    return to_page(_to_out(session, found), total, page)


def get_product(session: Session, product_id: int) -> ProductOut:
    return _one(session, records.find(session, PRODUCT, product_id))


def create_product(session: Session, user: CurrentUser, data: ProductCreate) -> ProductOut:
    product = Product(**data.model_dump())
    records.create(session, PRODUCT, user.user_id, product)
    return _one(session, product)


def update_product(session: Session, user: CurrentUser, product_id: int, data: ProductUpdate) -> ProductOut:
    product = records.lock(session, PRODUCT, product_id)
    records.update(session, PRODUCT, user.user_id, product, data.model_dump(exclude_unset=True))
    return _one(session, product)


def set_active(session: Session, user: CurrentUser, product_id: int, is_active: bool) -> ProductOut:
    """A deactivated product gets no new BOMs or plans. Confirmed plans go on."""
    product = records.lock(session, PRODUCT, product_id)
    records.set_active(session, PRODUCT, user.user_id, product, is_active)
    return _one(session, product)


def _one(session: Session, product: Product) -> ProductOut:
    return _to_out(session, [product])[0]


def _to_out(session: Session, products: Collection[Product]) -> list[ProductOut]:
    current = boms.active_on(session, [product.product_id for product in products], utc_now().date())
    result = []
    for product in products:
        out = ProductOut.model_validate(product)
        if bom := current.get(product.product_id):
            out.current_bom_id, out.current_bom_version = bom.bom_id, bom.version
        result.append(out)
    return result
