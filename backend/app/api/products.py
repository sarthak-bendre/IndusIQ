from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.access import require_permission
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep, SearchText
from app.schemas.production import ProductCreate, ProductOut, ProductSort, ProductUpdate
from app.services import products

router = APIRouter(prefix="/products", tags=["Products"])

# Everyone who plans, buys for a plan, or hands materials over to one.
ProductionReader = Annotated[
    CurrentUser,
    Depends(
        require_permission(
            PermissionCode.PRODUCTION_MANAGE, PermissionCode.SHORTAGE_VIEW, PermissionCode.STOCK_MOVE
        )
    ),
]
Planner = Annotated[CurrentUser, Depends(require_permission(PermissionCode.PRODUCTION_MANAGE))]


@router.get("")
def list_products(
    _user: ProductionReader,
    session: SessionDep,
    page: PageDep,
    sort: ProductSort = "product_code",
    search: SearchText = None,
    is_active: bool | None = None,
) -> Page[ProductOut]:
    return products.list_products(session, page, sort, search, is_active)


@router.get("/{product_id}")
def get_product(_user: ProductionReader, session: SessionDep, product_id: int) -> ProductOut:
    return products.get_product(session, product_id)


@router.post("", status_code=201)
def create_product(user: Planner, session: SessionDep, data: ProductCreate) -> ProductOut:
    return products.create_product(session, user, data)


@router.patch("/{product_id}")
def update_product(user: Planner, session: SessionDep, product_id: int, data: ProductUpdate) -> ProductOut:
    return products.update_product(session, user, product_id, data)


@router.post("/{product_id}/activate")
def activate_product(user: Planner, session: SessionDep, product_id: int) -> ProductOut:
    return products.set_active(session, user, product_id, is_active=True)


@router.post("/{product_id}/deactivate")
def deactivate_product(user: Planner, session: SessionDep, product_id: int) -> ProductOut:
    """Stop new BOMs and plans. Confirmed plans go on."""
    return products.set_active(session, user, product_id, is_active=False)
