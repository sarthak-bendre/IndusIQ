"""Rules for deciding which roles approve a requisition, and above what value."""

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import PermissionCode, approval_permission
from app.models import ApprovalRule, Role
from app.repositories import approval_rules, requisitions, roles, users
from app.schemas.common import plain_number
from app.schemas.requisitions import ApprovalStep, ApprovalStepOut
from app.services import audit


def list_rules(session: Session) -> list[ApprovalStepOut]:
    return [_to_out(rule) for rule in approval_rules.list_all(session)]


def set_rules(session: Session, actor_id: int, steps: list[ApprovalStep]) -> list[ApprovalStepOut]:
    """Requisitions that are already submitted keep the steps they were submitted with."""
    # The same lock as changing a role, so a role cannot lose its permission at the same moment.
    users.lock_permission(session, PermissionCode.SYSTEM_MANAGE)
    known_roles = {role.role_id: role for role in roles.list_all(session)}
    _check_steps(steps, known_roles)

    before = _describe(approval_rules.list_all(session))
    rules = [
        ApprovalRule(step_number=number, role=known_roles[step.role_id], above_value=step.above_value)
        for number, step in enumerate(steps, start=1)
    ]
    approval_rules.replace_all(session, rules)
    if changed := audit.differences(before, _describe(rules)):
        audit.record(session, user_id=actor_id, action="updated", entity_type="approval_rules", **changed)
    session.commit()
    return [_to_out(rule) for rule in rules]


def require_approvers(session: Session, role: Role, codes: Collection[str]) -> None:
    """Refuse to leave an approval step that nobody can take. codes is what the role will be able to do."""
    for rule in approval_rules.list_all(session):
        if rule.role_id == role.role_id and approval_permission(rule.step_number) not in codes:
            raise AppError(
                "approval_step",
                f"{role.role_name} approves step {rule.step_number}. Change the approval rules first.",
            )
    open_steps = requisitions.open_steps_of_role(session, role.role_id)
    if any(approval_permission(step) not in codes for step in open_steps):
        raise AppError("approval_step", f"Requisitions are still waiting for the {role.role_name}.")


def _check_steps(steps: list[ApprovalStep], known_roles: dict[int, Role]) -> None:
    fields = {}
    lowest = 0
    for index, step in enumerate(steps):
        role = known_roles.get(step.role_id)
        if role is None:
            fields[f"steps.{index}.role_id"] = "Choose a role from the list."
        elif step.role_id in {other.role_id for other in steps[:index]}:
            fields[f"steps.{index}.role_id"] = "This role already approves an earlier step."
        elif approval_permission(index + 1) not in {permission.code for permission in role.permissions}:
            needed = "the first step" if index == 0 else "high-value requisitions"
            fields[f"steps.{index}.role_id"] = (
                f"{role.role_name} may not approve {needed}. Allow that under Roles first."
            )
        if index == 0 and step.above_value != 0:
            fields["steps.0.above_value"] = "The first step applies to every requisition, so use 0."
        elif index > 0 and step.above_value <= 0:
            fields[f"steps.{index}.above_value"] = "Enter more than 0."
        elif step.above_value < lowest:
            fields[f"steps.{index}.above_value"] = "Use at least the amount of the step before it."
        lowest = step.above_value
    if fields:
        raise AppError("validation_error", "Some fields are not valid.", status_code=422, fields=fields)


def _describe(rules: Collection[ApprovalRule]) -> dict[str, list[str]]:
    return {
        "steps": [
            rule.role.role_name
            + (f" above {plain_number(rule.above_value)}" if rule.above_value else " always")
            for rule in rules
        ]
    }


def _to_out(rule: ApprovalRule) -> ApprovalStepOut:
    return ApprovalStepOut(
        step_number=rule.step_number,
        role_id=rule.role.role_id,
        role_name=rule.role.role_name,
        above_value=rule.above_value,
    )
