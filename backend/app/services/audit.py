"""Writes and reads the audit log."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.repositories import audit as audit_repository
from app.schemas.audit import AuditEntry, AuditFilter
from app.schemas.common import Page, PageRequest


def record(
    session: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | str | None = None,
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


def list_entries(session: Session, page: PageRequest, filters: AuditFilter) -> Page[AuditEntry]:
    rows, total = audit_repository.search(session, page, filters)
    return Page(
        items=[AuditEntry(**row) for row in rows], total=total, page=page.page, page_size=page.page_size
    )
