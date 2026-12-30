from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.access import require_permission
from app.api.inventory import RequestKey, StockMover
from app.api.products import Planner, ProductionReader
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.schemas.production import (
    CancelRequest,
    PlanFilter,
    PlanInput,
    PlanIssue,
    PlanOut,
    PlanRequirements,
    PlanSummary,
    PlanUpdate,
    ShortageOut,
)
from app.schemas.requisitions import SeenVersion
from app.services import production_plans, shortages

router = APIRouter(prefix="/production", tags=["Production plans"])

ShortageReader = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SHORTAGE_VIEW))]


@router.get("/shortages")
def list_shortages(_user: ShortageReader, session: SessionDep, page: PageDep) -> Page[ShortageOut]:
    """What all confirmed plans together are short of, the first to run short first."""
    return shortages.list_shortages(session, page)


@router.get("/plans")
def list_plans(
    user: ProductionReader, session: SessionDep, page: PageDep, filters: Annotated[PlanFilter, Query()]
) -> Page[PlanSummary]:
    return production_plans.list_plans(session, user, page, filters)


@router.post("/plans", status_code=201)
def create_plan(user: Planner, session: SessionDep, data: PlanInput) -> PlanOut:
    """Save a draft."""
    return production_plans.create(session, user, data)


@router.get("/plans/{plan_id}")
def get_plan(user: ProductionReader, session: SessionDep, plan_id: int) -> PlanOut:
    return production_plans.get_plan(session, user, plan_id)


@router.get("/plans/{plan_id}/requirements")
def get_requirements(_user: ShortageReader, session: SessionDep, plan_id: int) -> PlanRequirements:
    """What the plan needs, what there is, and what is short, before and with safety stock."""
    return production_plans.get_requirements(session, plan_id)


@router.put("/plans/{plan_id}")
def update_plan(user: Planner, session: SessionDep, plan_id: int, data: PlanUpdate) -> PlanOut:
    """Replace the content of a draft."""
    return production_plans.update(session, user, plan_id, data)


@router.post("/plans/{plan_id}/confirm")
def confirm_plan(user: Planner, session: SessionDep, plan_id: int, data: SeenVersion) -> PlanOut:
    """Fix the BOM version and what is needed."""
    return production_plans.confirm(session, user, plan_id, data)


@router.post("/plans/{plan_id}/reserve")
def reserve_stock(user: Planner, session: SessionDep, plan_id: int) -> PlanOut:
    """Hold what is in stock for this plan. Repeat it when more has arrived."""
    return production_plans.reserve(session, user, plan_id)


@router.post("/plans/{plan_id}/release")
def release_stock(user: Planner, session: SessionDep, plan_id: int) -> PlanOut:
    """Let other plans have the reserved stock."""
    return production_plans.release(session, user, plan_id)


@router.post("/plans/{plan_id}/start")
def start_plan(user: Planner, session: SessionDep, plan_id: int) -> PlanOut:
    """Only when everything is reserved."""
    return production_plans.start(session, user, plan_id)


@router.post("/plans/{plan_id}/issues", status_code=201)
def issue_to_plan(
    user: StockMover, session: SessionDep, request_key: RequestKey, plan_id: int, data: PlanIssue
) -> PlanOut:
    """Hand over reserved materials. This takes them out of stock."""
    return production_plans.issue(session, user, plan_id, request_key, data)


@router.post("/plans/{plan_id}/complete")
def complete_plan(user: Planner, session: SessionDep, plan_id: int) -> PlanOut:
    """What was reserved but not used becomes free again."""
    return production_plans.complete(session, user, plan_id)


@router.post("/plans/{plan_id}/cancel")
def cancel_plan(user: Planner, session: SessionDep, plan_id: int, data: CancelRequest) -> PlanOut:
    """Possible until it is completed."""
    return production_plans.cancel(session, user, plan_id, data)
