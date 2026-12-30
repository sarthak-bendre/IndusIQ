from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session, contains_eager, joinedload, selectinload

from app.db.types import QUANTITY
from app.models import MaterialRequirement, Product, ProductionPlan, StockReservation
from app.repositories.records import contains_text, document_id, fetch_page
from app.schemas.common import PageRequest
from app.schemas.production import PlanFilter, PlanStatus

# Still needs materials.
OPEN = (PlanStatus.CONFIRMED, PlanStatus.IN_PROGRESS)
SUMMARY = (joinedload(ProductionPlan.product), joinedload(ProductionPlan.creator))
REQUIREMENTS = selectinload(ProductionPlan.requirements).joinedload(MaterialRequirement.material)
DETAILS = (
    *SUMMARY,
    joinedload(ProductionPlan.bom),
    REQUIREMENTS,
    selectinload(ProductionPlan.reservations).joinedload(StockReservation.warehouse),
)


@dataclass(frozen=True)
class Demand:
    """What one open plan still needs of one material. Reserved is a part of needed."""

    plan_id: int
    start_date: date
    material_id: int
    needed: Decimal
    reserved: Decimal


def get(session: Session, plan_id: int) -> ProductionPlan | None:
    return session.scalar(
        select(ProductionPlan)
        .where(ProductionPlan.plan_id == plan_id)
        .options(*DETAILS)
        .execution_options(populate_existing=True)
    )


def search(session: Session, page: PageRequest, filters: PlanFilter) -> tuple[list[ProductionPlan], int]:
    query = select(ProductionPlan).options(*SUMMARY, REQUIREMENTS)
    if filters.search:
        query = query.where(_matches(filters.search))
    if filters.status is not None:
        query = query.where(ProductionPlan.status == filters.status)
    if filters.product_id is not None:
        query = query.where(ProductionPlan.product_id == filters.product_id)
    columns = {"created_at": ProductionPlan.plan_id, "start_date": ProductionPlan.start_date}
    return fetch_page(session, query, page, filters.sort, columns)


def _matches(text: str):
    conditions = [
        contains_text(text, ProductionPlan.note),
        exists().where(
            Product.product_id == ProductionPlan.product_id,
            contains_text(text, Product.product_code, Product.product_name),
        ),
    ]
    if plan_id := document_id(text, "PP"):
        conditions.append(ProductionPlan.plan_id == plan_id)
    return or_(*conditions)


def open_demand(session: Session, material_ids: Collection[int] | None = None) -> list[Demand]:
    """What all open plans still need, the earliest plan first. Without IDs: of every material."""
    reserved = (
        select(
            StockReservation.plan_id,
            StockReservation.material_id,
            func.sum(StockReservation.quantity, type_=QUANTITY).label("quantity"),
        )
        .group_by(StockReservation.plan_id, StockReservation.material_id)
        .subquery()
    )
    needed = MaterialRequirement.gross_quantity - MaterialRequirement.issued_quantity
    query = (
        select(
            ProductionPlan.plan_id,
            ProductionPlan.start_date,
            MaterialRequirement.material_id,
            needed,
            func.coalesce(reserved.c.quantity, 0, type_=QUANTITY),
        )
        .join(MaterialRequirement, MaterialRequirement.plan_id == ProductionPlan.plan_id)
        .outerjoin(
            reserved,
            and_(
                reserved.c.plan_id == MaterialRequirement.plan_id,
                reserved.c.material_id == MaterialRequirement.material_id,
            ),
        )
        .where(ProductionPlan.status.in_(OPEN), needed > 0)
        .order_by(ProductionPlan.start_date, ProductionPlan.plan_id)
    )
    if material_ids is not None:
        query = query.where(MaterialRequirement.material_id.in_(material_ids))
    return [Demand(*row) for row in session.execute(query)]


def reservations_of_material(session: Session, material_id: int) -> list[StockReservation]:
    query = (
        select(StockReservation)
        .join(StockReservation.plan)
        .where(StockReservation.material_id == material_id)
        .options(contains_eager(StockReservation.plan), joinedload(StockReservation.warehouse))
        .order_by(ProductionPlan.start_date, StockReservation.reservation_id)
    )
    return list(session.scalars(query))
