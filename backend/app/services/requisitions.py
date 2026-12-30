"""Rules for requisitions: who may write, price, send and decide them.

Every change locks the requisition first, so two people cannot change or decide it at the same time.
"""

from collections.abc import Collection
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import SEES_REQUISITION_VALUE, PermissionCode, approval_permission
from app.db.types import utc_now
from app.models import (
    Approval,
    ApprovalRule,
    Material,
    Requisition,
    RequisitionItem,
    Supplier,
    SupplierQuotation,
)
from app.repositories import approval_rules, master_data, requisitions
from app.repositories.records import add, lock
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.requisitions import (
    ApprovalOut,
    ApproveRequest,
    Decision,
    ItemInput,
    ItemOut,
    QuotationCreate,
    QuotationInput,
    QuotationOut,
    RejectRequest,
    RequisitionCreate,
    RequisitionFilter,
    RequisitionOut,
    RequisitionStatus,
    RequisitionSummary,
    RequisitionUpdate,
    SeenVersion,
)
from app.services import audit
from app.services.materials import check_whole

# The most that total_value can hold.
MAX_TOTAL = Decimal("99999999999999")


def list_requisitions(
    session: Session, user: CurrentUser, page: PageRequest, filters: RequisitionFilter
) -> Page[RequisitionSummary]:
    found, total = requisitions.search(session, page, filters, user.user_id)
    waiting_for = requisitions.pending_roles(session, [each.requisition_id for each in found])
    items = [
        RequisitionSummary(**_summary(each, user, waiting_for.get(each.requisition_id))) for each in found
    ]
    return to_page(items, total, page)


def get_requisition(session: Session, user: CurrentUser, requisition_id: int) -> RequisitionOut:
    requisition = requisitions.get(session, requisition_id)
    if requisition is None:
        raise _not_found()
    return _to_out(session, requisition, user)


# Writing


def create(session: Session, user: CurrentUser, data: RequisitionCreate) -> RequisitionOut:
    requisition = Requisition(
        requested_by=user.user_id,
        status=RequisitionStatus.DRAFT,
        justification=data.justification,
        needed_by=data.needed_by,
        version=0,
    )
    requisition.items = _build_items(session, user, [], data.items)
    _content_changed(requisition)
    add(session, requisition)
    after = {field: value for field, value in _describe(requisition).items() if value is not None}
    return _finish(session, user, requisition, "created", after=after)


def update(
    session: Session, user: CurrentUser, requisition_id: int, data: RequisitionUpdate
) -> RequisitionOut:
    requisition = _lock_draft(session, user, requisition_id, data)
    before = _describe(requisition)
    requisition.justification = data.justification
    requisition.needed_by = data.needed_by
    requisition.items = _build_items(session, user, requisition.items, data.items)
    return _save_content(session, user, requisition, before)


def submit(session: Session, user: CurrentUser, requisition_id: int, seen: SeenVersion) -> RequisitionOut:
    requisition = _lock_draft(session, user, requisition_id, seen)
    for item in requisition.items:
        _require_ready(item, user)
    requisition.version += 1
    requisition.status = RequisitionStatus.SUBMITTED
    requisition.submitted_by = user.user_id
    requisition.submitted_at = utc_now()
    for rule in _rules_for(session, requisition.total_value):
        session.add(
            Approval(
                document_type=requisitions.DOCUMENT_TYPE,
                document_id=requisition.requisition_id,
                document_version=requisition.version,
                step_number=rule.step_number,
                role_id=rule.role_id,
                decision=Decision.PENDING if rule.step_number == 1 else Decision.WAITING,
            )
        )
    after = {"total_value": plain_number(requisition.total_value)}
    return _finish(session, user, requisition, "submitted", after=after)


def revise(session: Session, user: CurrentUser, requisition_id: int) -> RequisitionOut:
    """Turn a rejected requisition back into a draft."""
    requisition = _lock(session, requisition_id)
    _require_editor(requisition, user)
    if requisition.status != RequisitionStatus.REJECTED:
        raise AppError("wrong_status", "Only a rejected requisition can be revised.")
    requisition.status = RequisitionStatus.DRAFT
    return _finish(session, user, requisition, "reopened")


# Quotations


def add_quotation(
    session: Session, user: CurrentUser, requisition_id: int, req_item_id: int, data: QuotationCreate
) -> RequisitionOut:
    requisition = _lock_draft(session, user, requisition_id)
    item = next((item for item in requisition.items if item.req_item_id == req_item_id), None)
    if item is None:
        raise AppError("not_found", "There is no such line.", status_code=404)
    supplier = _find_supplier(session, data.supplier_id, "supplier_id")
    if any(quotation.supplier_id == data.supplier_id for quotation in item.quotations):
        message = "This supplier already has a quotation here. Edit that one."
        raise AppError("already_added", message, fields={"supplier_id": message})
    check_whole(item.material.unit, min_order_quantity=data.min_order_quantity)

    quotation = SupplierQuotation(supplier=supplier, **data.model_dump(exclude={"supplier_id"}))
    item.quotations.append(quotation)
    session.flush()
    after = {field: value for field, value in _describe_quotation(quotation).items() if value is not None}
    _record_quotation(session, user, "created", requisition, item, quotation, after=after)
    return _finish(session, user, requisition)


def update_quotation(
    session: Session, user: CurrentUser, requisition_id: int, quotation_id: int, data: QuotationInput
) -> RequisitionOut:
    requisition = _lock_draft(session, user, requisition_id)
    item, quotation = _find_quotation(requisition, quotation_id)
    check_whole(item.material.unit, min_order_quantity=data.min_order_quantity)
    before, content_before = _describe_quotation(quotation), _describe(requisition)
    was_chosen = _is_chosen(item, quotation)
    for field, value in data.model_dump().items():
        setattr(quotation, field, value)
    if changed := audit.differences(before, _describe_quotation(quotation)):
        _record_quotation(session, user, "updated", requisition, item, quotation, **changed)
    if was_chosen:
        item.estimated_unit_price = quotation.unit_price
    return _save_content(session, user, requisition, content_before)


def remove_quotation(
    session: Session, user: CurrentUser, requisition_id: int, quotation_id: int
) -> RequisitionOut:
    requisition = _lock_draft(session, user, requisition_id)
    item, quotation = _find_quotation(requisition, quotation_id)
    _record_quotation(
        session, user, "removed", requisition, item, quotation, before=_describe_quotation(quotation)
    )
    item.quotations.remove(quotation)
    return _finish(session, user, requisition)


def choose_quotation(
    session: Session, user: CurrentUser, requisition_id: int, quotation_id: int
) -> RequisitionOut:
    """Take over the supplier and the price."""
    requisition = _lock_draft(session, user, requisition_id)
    item, quotation = _find_quotation(requisition, quotation_id)
    before = _describe(requisition)
    item.preferred_supplier = _find_supplier(session, quotation.supplier_id, "supplier_id")
    item.estimated_unit_price = quotation.unit_price
    return _save_content(session, user, requisition, before)


# Deciding


def approve(session: Session, user: CurrentUser, requisition_id: int, data: ApproveRequest) -> RequisitionOut:
    requisition, step, later_steps = _lock_step(session, user, requisition_id, data)
    _decide(step, user, Decision.APPROVED, data.comment)
    if later_steps:
        later_steps[0].decision = Decision.PENDING
    else:
        requisition.status = RequisitionStatus.APPROVED
    return _finish(session, user, requisition, "approved", after=_describe_decision(step))


def reject(session: Session, user: CurrentUser, requisition_id: int, data: RejectRequest) -> RequisitionOut:
    requisition, step, later_steps = _lock_step(session, user, requisition_id, data)
    _decide(step, user, Decision.REJECTED, data.comment)
    for later in later_steps:
        later.decision = Decision.NOT_NEEDED
    requisition.status = RequisitionStatus.REJECTED
    return _finish(session, user, requisition, "rejected", after=_describe_decision(step))


def _lock_step(
    session: Session, user: CurrentUser, requisition_id: int, seen: SeenVersion
) -> tuple[Requisition, Approval, list[Approval]]:
    """Return the step this person may decide now, and the steps after it."""
    requisition = _lock(session, requisition_id)
    if requisition.status != RequisitionStatus.SUBMITTED:
        raise AppError("wrong_status", f"This requisition {_STATUS_WORDS[requisition.status]}.")
    _require_same_version(requisition, seen)
    steps = _current_steps(requisition, requisitions.approvals_of(session, requisition_id))
    step = _pending(steps)
    if not _is_turn_of(step, user):
        message = f"This requisition is waiting for the {step.role.role_name}."
        raise AppError("not_your_step", message, status_code=403)
    if reason := _conflict_of_interest(requisition, steps, user):
        raise AppError("own_requisition", reason, status_code=403)
    return requisition, step, [other for other in steps if other.step_number > step.step_number]


def _is_turn_of(step: Approval, user: CurrentUser) -> bool:
    return user.role_name == step.role.role_name and user.can(approval_permission(step.step_number))


def _conflict_of_interest(
    requisition: Requisition, steps: Collection[Approval], user: CurrentUser
) -> str | None:
    """At least two people must agree to every purchase, and three to one with two steps."""
    if requisition.requested_by == user.user_id:
        return "You raised this requisition, so someone else must decide."
    if requisition.submitted_by == user.user_id:
        return "You sent this requisition for approval, so someone else must decide."
    if any(step.approver_id == user.user_id for step in steps):
        return "You approved an earlier step, so someone else must decide this one."
    return None


def _decide(step: Approval, user: CurrentUser, decision: Decision, comment: str | None) -> None:
    step.decision = decision
    step.approver_id = user.user_id
    step.comments = comment
    step.decided_at = utc_now()


def _current_steps(requisition: Requisition, approvals: Collection[Approval]) -> list[Approval]:
    return [step for step in approvals if step.document_version == requisition.version]


def _pending(steps: Collection[Approval]) -> Approval | None:
    return next((step for step in steps if step.decision == Decision.PENDING), None)


def _rules_for(session: Session, total_value: Decimal) -> list[ApprovalRule]:
    """The first step always applies, even to a value of almost nothing."""
    return [
        rule
        for rule in approval_rules.list_all(session)
        if rule.step_number == 1 or total_value > rule.above_value
    ]


# Checks

_STATUS_WORDS = {
    RequisitionStatus.DRAFT: "is a draft again",
    RequisitionStatus.SUBMITTED: "is waiting for approval",
    RequisitionStatus.APPROVED: "is already approved",
    RequisitionStatus.REJECTED: "is already rejected",
    RequisitionStatus.PARTLY_ORDERED: "is already being ordered",
    RequisitionStatus.ORDERED: "is already ordered",
}


def _not_found() -> AppError:
    return AppError("not_found", "There is no such requisition.", status_code=404)


def _lock(session: Session, requisition_id: int) -> Requisition:
    requisition = lock(session, Requisition, requisition_id)
    if requisition is None:
        raise _not_found()
    return requisition


def _lock_draft(
    session: Session, user: CurrentUser, requisition_id: int, seen: SeenVersion | None = None
) -> Requisition:
    requisition = _lock(session, requisition_id)
    _require_editor(requisition, user)
    if requisition.status != RequisitionStatus.DRAFT:
        message = f"This requisition {_STATUS_WORDS[requisition.status]}, so it can no longer be changed."
        raise AppError("wrong_status", message)
    if seen is not None:
        _require_same_version(requisition, seen)
    return requisition


def _may_edit(requisition: Requisition, user: CurrentUser) -> bool:
    """The person who raised it, or Procurement, who add suppliers and prices to a planner's draft."""
    return user.can(PermissionCode.REQUISITION_CREATE) and (
        requisition.requested_by == user.user_id or user.can(PermissionCode.SUPPLIER_VIEW_PRICES)
    )


def _require_editor(requisition: Requisition, user: CurrentUser) -> None:
    if not _may_edit(requisition, user):
        message = "Only the person who raised this requisition, or Procurement, can change it."
        raise AppError("not_allowed", message, status_code=403)


def _require_same_version(requisition: Requisition, seen: SeenVersion) -> None:
    if requisition.version != seen.version:
        message = "Someone changed this requisition while you had it open. Look at it again."
        raise AppError("changed_meanwhile", message)


def _require_ready(item: RequisitionItem, user: CurrentUser) -> None:
    code = item.material.material_code
    problem = None
    if not item.material.is_active:
        problem = f"{code} is deactivated. Remove it first."
    elif item.preferred_supplier is not None and not item.preferred_supplier.is_active:
        problem = f"{item.preferred_supplier.name} is deactivated. Choose another supplier for {code}."
    elif item.estimated_unit_price is None:
        who = "Add one" if user.can(PermissionCode.SUPPLIER_VIEW_PRICES) else "Ask Procurement to add one"
        problem = f"{code} has no price. {who} first."
    if problem:
        raise AppError("not_ready", problem)


def _refuse_field(field: str, message: str) -> AppError:
    return AppError("validation_error", message, status_code=422, fields={field: message})


def _find_supplier(session: Session, supplier_id: int, field: str) -> Supplier:
    supplier = session.get(Supplier, supplier_id)
    if supplier is None:
        raise _refuse_field(field, "Choose a supplier from the list.")
    if not supplier.is_active:
        raise _refuse_field(field, f"{supplier.name} is deactivated. Choose another supplier.")
    return supplier


def _find_quotation(
    requisition: Requisition, quotation_id: int
) -> tuple[RequisitionItem, SupplierQuotation]:
    for item in requisition.items:
        for quotation in item.quotations:
            if quotation.quotation_id == quotation_id:
                return item, quotation
    raise AppError("not_found", "There is no such quotation.", status_code=404)


# Lines and values


def _build_items(
    session: Session, user: CurrentUser, current: Collection[RequisitionItem], wanted: list[ItemInput]
) -> list[RequisitionItem]:
    """Reuse the line of a material that stays, because its quotations belong to it."""
    materials = master_data.lock_materials(session, [data.material_id for data in wanted])
    lines = {item.material_id: item for item in current}
    result = []
    for index, data in enumerate(wanted):
        material = materials.get(data.material_id)
        if material is None:
            raise _refuse_field(f"items.{index}.material_id", "Choose a material from the list.")
        if not material.is_active:
            message = f"{material.material_code} is deactivated. Choose another material."
            raise _refuse_field(f"items.{index}.material_id", message)
        check_whole(material.unit, **{f"items.{index}.quantity": data.quantity})
        supplier = None
        if data.preferred_supplier_id is not None:
            supplier = _find_supplier(
                session, data.preferred_supplier_id, f"items.{index}.preferred_supplier_id"
            )

        item = lines.get(data.material_id)
        if item is None:
            item = RequisitionItem(material_id=data.material_id, material=material)
        # First, because it compares the new supplier with the one the line had.
        item.estimated_unit_price = _price_for(session, user, index, item, data)
        item.preferred_supplier = supplier
        item.preferred_supplier_id = data.preferred_supplier_id
        item.quantity = data.quantity
        result.append(item)
    return result


def _price_for(
    session: Session, user: CurrentUser, index: int, item: RequisitionItem, data: ItemInput
) -> Decimal | None:
    if not user.can(PermissionCode.SUPPLIER_VIEW_PRICES):
        if data.estimated_unit_price is not None:
            raise _refuse_field(f"items.{index}.estimated_unit_price", "Your role cannot set prices.")
        # They cannot see the price, so they do not know that saving would replace it.
        same_supplier = item.preferred_supplier_id == data.preferred_supplier_id
        if item.estimated_unit_price is not None and same_supplier:
            return item.estimated_unit_price
    if data.estimated_unit_price is not None:
        return data.estimated_unit_price
    price = None
    if data.preferred_supplier_id is not None:
        price = master_data.current_price(session, data.preferred_supplier_id, item.material_id)
    # A price of 0 means that nobody entered one.
    return price or item.material.standard_cost or None


def _content_changed(requisition: Requisition) -> None:
    values = [item.value for item in requisition.items]
    total = None if None in values else sum(values)
    if total is not None and total > MAX_TOTAL:
        message = "The total is too large. Check the quantities and prices."
        raise AppError("too_large", message, status_code=422)
    requisition.total_value = total
    requisition.version += 1


def _save_content(
    session: Session, user: CurrentUser, requisition: Requisition, before: dict[str, Any]
) -> RequisitionOut:
    if audit.differences(before, _describe(requisition)) is None:
        return _finish(session, user, requisition)
    _content_changed(requisition)
    changed = audit.differences(before, _describe(requisition))
    return _finish(session, user, requisition, "updated", **changed)


# What the audit log records


def _describe(requisition: Requisition) -> dict[str, Any]:
    lines = []
    prices = []
    for item in requisition.items:
        code = item.material.material_code
        line = f"{code} {plain_number(item.quantity)} {item.material.unit}"
        lines.append(f"{line} from {item.preferred_supplier.name}" if item.preferred_supplier else line)
        price = item.estimated_unit_price
        prices.append(f"{code} {'none' if price is None else plain_number(price)}")
    total = requisition.total_value
    return {
        "justification": requisition.justification,
        "needed_by": requisition.needed_by and requisition.needed_by.isoformat(),
        "items": lines,
        "estimated_prices": prices,
        "total_value": None if total is None else plain_number(total),
    }


def _describe_quotation(quotation: SupplierQuotation) -> dict[str, Any]:
    return {
        "unit_price": plain_number(quotation.unit_price),
        "lead_time_days": quotation.lead_time_days,
        "min_order_quantity": plain_number(quotation.min_order_quantity),
        "reference": quotation.reference,
        "valid_until": quotation.valid_until and quotation.valid_until.isoformat(),
    }


def _describe_decision(step: Approval) -> dict[str, Any]:
    described = {"as": step.role.role_name}
    return described | {"comment": step.comments} if step.comments else described


def _record_quotation(
    session: Session,
    user: CurrentUser,
    action: str,
    requisition: Requisition,
    item: RequisitionItem,
    quotation: SupplierQuotation,
    **data,
) -> None:
    audit.record(
        session,
        user_id=user.user_id,
        action=action,
        entity_type="quotation",
        entity_id=quotation.quotation_id,
        entity_name=f"from {quotation.supplier.name} for {item.material.material_code} on {requisition.number}",
        **data,
    )


def _finish(
    session: Session, user: CurrentUser, requisition: Requisition, action: str | None = None, **data
) -> RequisitionOut:
    if action is not None:
        audit.record(
            session,
            user_id=user.user_id,
            action=action,
            entity_type="requisition",
            entity_id=requisition.requisition_id,
            entity_name=requisition.number,
            **data,
        )
    session.commit()
    return get_requisition(session, user, requisition.requisition_id)


# Responses


def _summary(requisition: Requisition, user: CurrentUser, waiting_for: str | None) -> dict[str, Any]:
    return {
        "requisition_id": requisition.requisition_id,
        "number": requisition.number,
        "status": requisition.status,
        "justification": requisition.justification,
        "needed_by": requisition.needed_by,
        "total_value": requisition.total_value if user.can(*SEES_REQUISITION_VALUE) else None,
        "materials": [item.material.material_code for item in requisition.items],
        "requested_by": requisition.requested_by,
        "requested_by_name": requisition.requester.name,
        "created_at": requisition.created_at,
        "submitted_at": requisition.submitted_at,
        "waiting_for": waiting_for,
    }


def _to_out(session: Session, requisition: Requisition, user: CurrentUser) -> RequisitionOut:
    approvals = requisitions.approvals_of(session, requisition.requisition_id)
    steps = _current_steps(requisition, approvals)
    step = _pending(steps)
    is_draft = requisition.status == RequisitionStatus.DRAFT
    is_my_turn = step is not None and _is_turn_of(step, user)
    blocked_reason = _conflict_of_interest(requisition, steps, user) if is_my_turn else None

    actions = []
    if _may_edit(requisition, user) and is_draft:
        actions.append("edit")
    if _may_edit(requisition, user) and requisition.status == RequisitionStatus.REJECTED:
        actions.append("revise")
    if is_my_turn and not blocked_reason:
        actions.append("decide")

    next_steps = []
    if is_draft and requisition.total_value is not None:
        next_steps = [rule.role.role_name for rule in _rules_for(session, requisition.total_value)]
    return RequisitionOut(
        **_summary(requisition, user, step and step.role.role_name),
        version=requisition.version,
        items=[_item_out(item, user) for item in requisition.items],
        approvals=[_approval_out(approval) for approval in approvals],
        steps_if_submitted=next_steps,
        actions=actions,
        blocked_reason=blocked_reason,
    )


def _is_chosen(item: RequisitionItem, quotation: SupplierQuotation) -> bool:
    return (
        item.preferred_supplier_id == quotation.supplier_id
        and item.estimated_unit_price == quotation.unit_price
    )


def _item_out(item: RequisitionItem, user: CurrentUser) -> ItemOut:
    sees_value = user.can(*SEES_REQUISITION_VALUE)
    return ItemOut(
        req_item_id=item.req_item_id,
        material_id=item.material_id,
        material_code=item.material.material_code,
        material_name=item.material.material_name,
        unit=item.material.unit,
        quantity=item.quantity,
        estimated_unit_price=item.estimated_unit_price if sees_value else None,
        value=item.value if sees_value else None,
        preferred_supplier_id=item.preferred_supplier_id,
        preferred_supplier_name=item.preferred_supplier and item.preferred_supplier.name,
        quotations=[
            QuotationOut(
                quotation_id=quotation.quotation_id,
                supplier_id=quotation.supplier_id,
                supplier_name=quotation.supplier.name,
                reference=quotation.reference,
                unit_price=quotation.unit_price if sees_value else None,
                value=item.value_at(quotation.unit_price) if sees_value else None,
                lead_time_days=quotation.lead_time_days,
                min_order_quantity=quotation.min_order_quantity,
                valid_until=quotation.valid_until,
                is_chosen=_is_chosen(item, quotation),
            )
            for quotation in item.quotations
        ],
    )


def _approval_out(approval: Approval) -> ApprovalOut:
    return ApprovalOut(
        document_version=approval.document_version,
        step_number=approval.step_number,
        role_name=approval.role.role_name,
        decision=approval.decision,
        approver_name=approval.approver and approval.approver.name,
        comment=approval.comments,
        decided_at=approval.decided_at,
    )
