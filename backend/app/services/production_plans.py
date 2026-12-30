"""Rules for production plans: what they need, what is held for them, and what they already got.

A plan can start only when everything it needs is reserved, so production never stops for a missing
part. The planner reserves; only the storekeeper takes stock out.

Every change locks the plan first and the balances second.
"""

from collections.abc import Collection
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.dates import is_past
from app.core.errors import AppError, invalid_field
from app.core.permissions import PermissionCode
from app.db.types import utc_now
from app.models import Bom, MaterialRequirement, Product, ProductionPlan
from app.repositories import production_plans
from app.repositories.records import add, lock
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.production import (
    CancelRequest,
    PlanFilter,
    PlanInput,
    PlanIssue,
    PlanMaterial,
    PlanOut,
    PlanRequirements,
    PlanReservation,
    PlanStatus,
    PlanSummary,
    PlanUpdate,
    RequirementOut,
)
from app.schemas.requisitions import SeenVersion
from app.services import audit, boms, inventory
from app.services.idempotency import run_once
from app.services.materials import check_whole
from app.services.shortages import PlanChecker, gross_quantity

STATUS_WORDS = {
    PlanStatus.DRAFT: "is still a draft",
    PlanStatus.CONFIRMED: "is already confirmed",
    PlanStatus.IN_PROGRESS: "is in progress",
    PlanStatus.COMPLETED: "is completed",
    PlanStatus.CANCELLED: "is cancelled",
}


def list_plans(
    session: Session, user: CurrentUser, page: PageRequest, filters: PlanFilter
) -> Page[PlanSummary]:
    found, total = production_plans.search(session, page, filters)
    short = _count_short(session, found) if user.can(PermissionCode.SHORTAGE_VIEW) else {}
    return to_page([PlanSummary(**_summary(plan, short.get(plan.plan_id))) for plan in found], total, page)


def get_plan(session: Session, user: CurrentUser, plan_id: int) -> PlanOut:
    return _to_out(session, find(session, plan_id), user)


def get_requirements(session: Session, plan_id: int) -> PlanRequirements:
    """Needed against available, for each material. A draft shows what confirming it would need now."""
    plan = find(session, plan_id)
    bom, requirements, problem = plan.bom, plan.requirements, None
    if plan.status == PlanStatus.DRAFT:
        try:
            bom = boms.version_on(session, plan.product, plan.start_date)
        except AppError as error:
            problem = error.message
        else:
            requirements = _requirements_of(bom, plan.planned_quantity)
    checker = PlanChecker(session, {each.material.material_id for each in requirements})
    has_ended = plan.status in (PlanStatus.COMPLETED, PlanStatus.CANCELLED)
    items = []
    for requirement in requirements:
        material = requirement.material
        needed = requirement.gross_quantity - requirement.issued_quantity
        items.append(
            RequirementOut(
                material_id=material.material_id,
                material_code=material.material_code,
                material_name=material.material_name,
                unit=material.unit,
                gross_quantity=requirement.gross_quantity,
                issued_quantity=requirement.issued_quantity,
                reserved_quantity=_reserved_of(plan, material.material_id),
                stock=checker.check(plan.plan_id, plan.start_date, material, needed)
                if needed and not has_ended
                else None,
            )
        )
    return PlanRequirements(
        plan_id=plan.plan_id,
        bom_id=bom and bom.bom_id,
        bom_version=bom and bom.version,
        problem=problem,
        items=items,
    )


# Writing


def create(session: Session, user: CurrentUser, data: PlanInput) -> PlanOut:
    plan = ProductionPlan(status=PlanStatus.DRAFT, version=1, created_by=user.user_id)
    _fill(session, plan, data)
    add(session, plan)
    after = {field: value for field, value in _describe(plan).items() if value is not None}
    return _finish(session, user, plan, "created", after=after)


def update(session: Session, user: CurrentUser, plan_id: int, data: PlanUpdate) -> PlanOut:
    plan = _lock_draft(session, plan_id, data)
    before = _describe(plan)
    _fill(session, plan, data)
    if changed := audit.differences(before, _describe(plan)):
        plan.version += 1
        return _finish(session, user, plan, "updated", **changed)
    return _finish(session, user, plan)


def confirm(session: Session, user: CurrentUser, plan_id: int, seen: SeenVersion) -> PlanOut:
    """Fix the BOM version and what is needed. From now on the plan counts in the shortages."""
    plan = _lock_draft(session, plan_id, seen)
    # Much can have changed since the draft was written.
    if not plan.product.is_active:
        raise AppError("not_ready", f"{plan.product.product_code} is deactivated.")
    if is_past(plan.start_date):
        raise AppError("not_ready", "The start date has passed. Change it first.")
    bom = boms.version_on(session, plan.product, plan.start_date)
    boms.require_active_materials([item.material for item in bom.items])
    plan.bom = bom
    plan.requirements = _requirements_of(bom, plan.planned_quantity)
    plan.status = PlanStatus.CONFIRMED
    plan.confirmed_at = utc_now()
    needed = [
        f"{each.material.material_code} {plain_number(each.gross_quantity)} {each.material.unit}"
        for each in plan.requirements
    ]
    return _finish(
        session, user, plan, "confirmed", after={"bom": f"version {bom.version}", "materials": needed}
    )


def reserve(session: Session, user: CurrentUser, plan_id: int) -> PlanOut:
    """Hold what is there. Can be repeated when more has arrived."""
    plan = _lock_in(session, plan_id, PlanStatus.CONFIRMED, "given stock")
    missing = _not_reserved(plan)
    if not missing:
        raise AppError("nothing_to_reserve", "Everything this plan needs is already reserved.")
    held = inventory.reserve(session, plan, missing)
    if not held:
        raise AppError("nothing_available", "Nothing of what is missing is in stock, so nothing was reserved.")
    return _finish(session, user, plan, "reserved", after={"materials": held})


def release(session: Session, user: CurrentUser, plan_id: int) -> PlanOut:
    """Let other plans have the stock."""
    plan = _lock_in(session, plan_id, PlanStatus.CONFIRMED, "released")
    if not plan.reservations:
        raise AppError("nothing_reserved", "Nothing is reserved for this plan.")
    released = inventory.release(session, plan)
    return _finish(session, user, plan, "released", after={"materials": released})


def start(session: Session, user: CurrentUser, plan_id: int) -> PlanOut:
    plan = _lock_in(session, plan_id, PlanStatus.CONFIRMED, "started")
    if missing := _not_reserved(plan):
        amounts = [
            f"{plain_number(missing[each.material_id])} {each.material.unit} {each.material.material_code}"
            for each in plan.requirements
            if each.material_id in missing
        ]
        raise AppError("not_reserved", f"Not reserved yet: {', '.join(amounts)}.")
    plan.status = PlanStatus.IN_PROGRESS
    plan.started_at = utc_now()
    return _finish(session, user, plan, "started")


def issue(session: Session, user: CurrentUser, plan_id: int, request_key: str, data: PlanIssue) -> PlanOut:
    """Hand over reserved materials. This is what takes them out of stock."""

    def work() -> PlanOut:
        plan = _lock_in(session, plan_id, PlanStatus.IN_PROGRESS, "given materials")
        reserved = {(each.material_id, each.warehouse_id): each for each in plan.reservations}
        requirements = {each.material_id: each for each in plan.requirements}
        quantities = {}
        for index, item in enumerate(data.items):
            field = f"items.{index}.quantity"
            reservation = reserved.get((item.material_id, item.warehouse_id))
            if reservation is None:
                raise invalid_field(field, "Nothing of this is reserved for the plan in this warehouse.")
            unit = requirements[item.material_id].material.unit
            if item.quantity > reservation.quantity:
                message = f"Only {plain_number(reservation.quantity)} {unit} are reserved here for this plan."
                raise invalid_field(field, message)
            check_whole(unit, **{field: item.quantity})
            quantities[item.material_id, item.warehouse_id] = item.quantity
        for (material_id, _), quantity in quantities.items():
            requirements[material_id].issued_quantity += quantity
        issued = inventory.issue_reserved(session, user.user_id, plan, quantities)
        _record(session, user, plan, "issued", after={"materials": issued})
        session.flush()
        return get_plan(session, user, plan_id)

    return run_once(session, user.user_id, request_key, data, PlanOut, work, about=f"plan {plan_id}")


def complete(session: Session, user: CurrentUser, plan_id: int) -> PlanOut:
    """What was reserved but not needed goes back to usable stock."""
    plan = _lock_in(session, plan_id, PlanStatus.IN_PROGRESS, "completed")
    if not any(each.issued_quantity for each in plan.requirements):
        message = "No materials were issued to this plan yet. The storekeeper issues them first."
        raise AppError("nothing_issued", message)
    return _end(session, user, plan, PlanStatus.COMPLETED)


def cancel(session: Session, user: CurrentUser, plan_id: int, data: CancelRequest) -> PlanOut:
    """Possible until it is completed. Issued materials stay issued; reserved ones become free."""
    plan = _lock(session, plan_id)
    if plan.status not in (PlanStatus.DRAFT, PlanStatus.CONFIRMED, PlanStatus.IN_PROGRESS):
        raise _wrong_status(plan, "cancelled")
    if plan.status != PlanStatus.DRAFT and data.reason is None:
        raise invalid_field("reason", "Say why, so that others understand it later.")
    return _end(session, user, plan, PlanStatus.CANCELLED, data.reason)


def _end(
    session: Session, user: CurrentUser, plan: ProductionPlan, status: PlanStatus, reason: str | None = None
) -> PlanOut:
    after = {"reason": reason} if reason else {}
    if released := inventory.release(session, plan):
        after["released"] = released
    plan.status = status
    plan.ended_at = utc_now()
    plan.end_reason = reason
    return _finish(session, user, plan, status, after=after or None)


# Checks


def find(session: Session, plan_id: int) -> ProductionPlan:
    plan = production_plans.get(session, plan_id)
    if plan is None:
        raise AppError("not_found", "There is no such production plan.", status_code=404)
    return plan


def _lock(session: Session, plan_id: int) -> ProductionPlan:
    lock(session, ProductionPlan, plan_id)
    return find(session, plan_id)


def _lock_in(session: Session, plan_id: int, status: PlanStatus, wanted: str) -> ProductionPlan:
    plan = _lock(session, plan_id)
    if plan.status != status:
        raise _wrong_status(plan, wanted)
    return plan


def _lock_draft(session: Session, plan_id: int, seen: SeenVersion) -> ProductionPlan:
    plan = _lock_in(session, plan_id, PlanStatus.DRAFT, "changed")
    if plan.version != seen.version:
        message = "Someone changed this plan while you had it open. Look at it again."
        raise AppError("changed_meanwhile", message)
    return plan


def _wrong_status(plan: ProductionPlan, wanted: str) -> AppError:
    return AppError("wrong_status", f"This plan {STATUS_WORDS[plan.status]}, so it cannot be {wanted}.")


def _fill(session: Session, plan: ProductionPlan, data: PlanInput) -> None:
    product = session.get(Product, data.product_id)
    if product is None:
        raise invalid_field("product_id", "Choose a product from the list.")
    if not product.is_active:
        raise invalid_field("product_id", "This product is deactivated.")
    if is_past(data.start_date):
        raise invalid_field("start_date", "This date has passed.")
    plan.product = product
    plan.planned_quantity = data.planned_quantity
    plan.start_date = data.start_date
    plan.due_date = data.due_date
    plan.note = data.note


# Materials


def _requirements_of(bom: Bom, planned_quantity: int) -> list[MaterialRequirement]:
    return [
        MaterialRequirement(
            material=item.material,
            gross_quantity=gross_quantity(
                item.quantity_per_unit, item.scrap_percent, planned_quantity, item.material.unit
            ),
            issued_quantity=Decimal(0),
        )
        for item in bom.items
    ]


def _reserved_of(plan: ProductionPlan, material_id: int) -> Decimal:
    return sum((each.quantity for each in plan.reservations if each.material_id == material_id), Decimal(0))


def _not_reserved(plan: ProductionPlan) -> dict[int, Decimal]:
    """By material ID. Empty when the plan holds all it needs."""
    missing = {
        each.material_id: each.gross_quantity - each.issued_quantity - _reserved_of(plan, each.material_id)
        for each in plan.requirements
    }
    return {material_id: quantity for material_id, quantity in missing.items() if quantity > 0}


def _count_short(session: Session, plans: Collection[ProductionPlan]) -> dict[int, int]:
    """How many materials each open plan is short of, by plan ID."""
    plans = [plan for plan in plans if plan.status in production_plans.OPEN]
    checker = PlanChecker(session, {each.material_id for plan in plans for each in plan.requirements})
    return {
        plan.plan_id: sum(
            1
            for each in plan.requirements
            if checker.check(
                plan.plan_id, plan.start_date, each.material, each.gross_quantity - each.issued_quantity
            ).shortage
        )
        for plan in plans
    }


# What the audit log records


def _describe(plan: ProductionPlan) -> dict[str, Any]:
    return {
        "product": plan.product.product_code,
        "quantity": plan.planned_quantity,
        "start_date": plan.start_date.isoformat(),
        "due_date": plan.due_date.isoformat(),
        "note": plan.note,
    }


def _record(session: Session, user: CurrentUser, plan: ProductionPlan, action: str, **data) -> None:
    audit.record(
        session,
        user_id=user.user_id,
        action=action,
        entity_type="production_plan",
        entity_id=plan.plan_id,
        entity_name=plan.number,
        **data,
    )


def _finish(
    session: Session, user: CurrentUser, plan: ProductionPlan, action: str | None = None, **data
) -> PlanOut:
    if action is not None:
        _record(session, user, plan, action, **data)
    session.commit()
    return get_plan(session, user, plan.plan_id)


# Responses


def _summary(plan: ProductionPlan, short_materials: int | None) -> dict[str, Any]:
    return {
        "plan_id": plan.plan_id,
        "number": plan.number,
        "status": plan.status,
        "product_id": plan.product_id,
        "product_code": plan.product.product_code,
        "product_name": plan.product.product_name,
        "planned_quantity": plan.planned_quantity,
        "start_date": plan.start_date,
        "due_date": plan.due_date,
        "is_late": plan.status in production_plans.OPEN and plan.due_date < utc_now().date(),
        "short_materials": short_materials,
        "created_by_name": plan.creator.name,
        "created_at": plan.created_at,
    }


def _to_out(session: Session, plan: ProductionPlan, user: CurrentUser) -> PlanOut:
    short = _count_short(session, [plan]) if user.can(PermissionCode.SHORTAGE_VIEW) else {}
    materials = [
        PlanMaterial(
            material_id=each.material_id,
            material_code=each.material.material_code,
            material_name=each.material.material_name,
            unit=each.material.unit,
            gross_quantity=each.gross_quantity,
            issued_quantity=each.issued_quantity,
            reserved_quantity=_reserved_of(plan, each.material_id),
            reservations=[
                PlanReservation(
                    warehouse_id=reservation.warehouse_id,
                    warehouse_code=reservation.warehouse.warehouse_code,
                    quantity=reservation.quantity,
                )
                for reservation in plan.reservations
                if reservation.material_id == each.material_id
            ],
        )
        for each in plan.requirements
    ]
    return PlanOut(
        **_summary(plan, short.get(plan.plan_id)),
        version=plan.version,
        note=plan.note,
        bom_id=plan.bom_id,
        bom_version=plan.bom and plan.bom.version,
        confirmed_at=plan.confirmed_at,
        started_at=plan.started_at,
        ended_at=plan.ended_at,
        end_reason=plan.end_reason,
        materials=materials,
        actions=_actions(plan, user),
    )


def _actions(plan: ProductionPlan, user: CurrentUser) -> list[str]:
    actions = []
    if user.can(PermissionCode.PRODUCTION_MANAGE):
        if plan.status == PlanStatus.DRAFT:
            actions += ["edit", "confirm"]
        if plan.status == PlanStatus.CONFIRMED:
            actions.append("reserve" if _not_reserved(plan) else "start")
            if plan.reservations:
                actions.append("release")
        if plan.status == PlanStatus.IN_PROGRESS and any(each.issued_quantity for each in plan.requirements):
            actions.append("complete")
        if plan.status in (PlanStatus.DRAFT, *production_plans.OPEN):
            actions.append("cancel")
    if plan.status == PlanStatus.IN_PROGRESS and plan.reservations and user.can(PermissionCode.STOCK_MOVE):
        actions.append("issue")
    return actions
