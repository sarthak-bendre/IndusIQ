from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.schemas.audit import AuditFilter
from app.schemas.common import PageRequest


def add(session: Session, entry: AuditLog) -> None:
    session.add(entry)


def latest_actions(
    session: Session, entity_type: str, entity_id: str, since: datetime, limit: int
) -> list[tuple[str, datetime]]:
    """Newest first."""
    rows = session.execute(
        select(AuditLog.action, AuditLog.created_at)
        .where(
            AuditLog.entity_type == entity_type,
            AuditLog.entity_id == entity_id,
            AuditLog.created_at > since,
        )
        .order_by(AuditLog.audit_id.desc())
        .limit(limit)
    )
    return [(action, created_at) for action, created_at in rows]


def search(session: Session, page: PageRequest, filters: AuditFilter) -> tuple[list, int]:
    conditions = []
    if filters.user_id is not None:
        conditions.append(AuditLog.user_id == filters.user_id)
    if filters.entity_type:
        conditions.append(AuditLog.entity_type == filters.entity_type)
    if filters.action:
        conditions.append(AuditLog.action == filters.action)
    if filters.created_from:
        conditions.append(AuditLog.created_at >= filters.created_from)
    if filters.created_before:
        conditions.append(AuditLog.created_at < filters.created_before)

    total = session.scalar(select(func.count(AuditLog.audit_id)).where(*conditions))

    rows = session.execute(
        select(
            AuditLog.audit_id,
            AuditLog.created_at,
            AuditLog.user_id,
            User.name.label("user_name"),
            AuditLog.action,
            AuditLog.entity_type,
            AuditLog.entity_id,
            AuditLog.entity_name,
            AuditLog.before_data,
            AuditLog.after_data,
        )
        .outerjoin(User, User.user_id == AuditLog.user_id)
        .where(*conditions)
        .order_by(AuditLog.audit_id.desc())
        .offset(page.offset)
        .limit(page.page_size)
    )
    return list(rows.mappings()), total
