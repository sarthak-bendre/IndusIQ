"""Writes and reads the audit log."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.permissions import SEES_PURCHASE_VALUE, SEES_STANDARD_COST, SEES_SUPPLIER_PRICE
from app.models import AuditLog
from app.repositories import audit as audit_repository
from app.schemas.audit import AuditEntry, AuditFilter
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, to_page

# The Administrator reads this log but may not see supplier prices, so the log must not show them.
PRIVATE_FIELDS = {
    "unit_price": SEES_SUPPLIER_PRICE,
    "standard_cost": SEES_STANDARD_COST,
    "estimated_prices": SEES_PURCHASE_VALUE,
    "unit_prices": SEES_PURCHASE_VALUE,
    "total_value": SEES_PURCHASE_VALUE,
}
HIDDEN = "hidden"


def record(
    session: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | str | None = None,
    entity_name: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Add an entry to the caller's transaction, so the change and its record succeed or fail together.

    Never pass passwords, hashes or tokens in before or after.
    """
    audit_repository.add(
        session,
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=None if entity_id is None else str(entity_id),
            entity_name=entity_name,
            before_data=before,
            after_data=after,
        ),
    )


def record_denied(session: Session, user_id: int, permission: str, request: str) -> None:
    record(
        session,
        user_id=user_id,
        action="denied",
        entity_type="permission",
        entity_id=permission,
        after={"request": request},
    )
    session.commit()


def differences(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
    """Keep only the fields that changed, ready to pass to record(). None if nothing did."""
    changed = [field for field in after if after[field] != before[field]]
    if not changed:
        return None
    return {
        "before": {field: before[field] for field in changed},
        "after": {field: after[field] for field in changed},
    }


def list_entries(
    session: Session, user: CurrentUser, page: PageRequest, filters: AuditFilter
) -> Page[AuditEntry]:
    rows, total = audit_repository.search(session, page, filters)
    entries = [AuditEntry(**row) for row in rows]
    for entry in entries:
        entry.before_data = _hide_private(entry.before_data, user)
        entry.after_data = _hide_private(entry.after_data, user)
    return to_page(entries, total, page)


def _hide_private(data: dict[str, Any] | None, user: CurrentUser) -> dict[str, Any] | None:
    if data is None:
        return None
    return {
        field: value if field not in PRIVATE_FIELDS or user.can(*PRIVATE_FIELDS[field]) else HIDDEN
        for field, value in data.items()
    }
