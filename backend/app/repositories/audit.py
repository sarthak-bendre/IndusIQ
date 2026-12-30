from datetime import datetime

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, aliased

from app.models import AuditLog, Role, User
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

    actor, target_user, target_role = aliased(User), aliased(User), aliased(Role)
    rows = session.execute(
        select(
            AuditLog.audit_id,
            AuditLog.created_at,
            AuditLog.user_id,
            actor.name.label("user_name"),
            AuditLog.action,
            AuditLog.entity_type,
            AuditLog.entity_id,
            func.coalesce(target_user.name, target_role.role_name).label("entity_name"),
            AuditLog.before_data,
            AuditLog.after_data,
        )
        .outerjoin(actor, actor.user_id == AuditLog.user_id)
        .outerjoin(
            target_user,
            and_(AuditLog.entity_type == "user", AuditLog.entity_id == func.to_char(target_user.user_id)),
        )
        .outerjoin(
            target_role,
            and_(AuditLog.entity_type == "role", AuditLog.entity_id == func.to_char(target_role.role_id)),
        )
        .where(*conditions)
        .order_by(AuditLog.audit_id.desc())
        .offset(page.offset)
        .limit(page.page_size)
    )
    return list(rows.mappings()), total
