"""Rules for deciding what each role may do."""

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.models import Role
from app.repositories import roles, users
from app.schemas.roles import PermissionOut, RoleOut
from app.services import approval_rules, audit
from app.services.users import require_an_administrator


def list_roles(session: Session) -> list[RoleOut]:
    return [to_out(role) for role in roles.list_all(session)]


def list_permissions(session: Session) -> list[PermissionOut]:
    return [PermissionOut(code=p.code, description=p.description) for p in roles.list_permissions(session)]


def set_permissions(session: Session, actor_id: int, role_id: int, codes: Collection[str]) -> RoleOut:
    users.lock_permission(session, PermissionCode.SYSTEM_MANAGE)
    role = roles.lock(session, role_id)
    if role is None:
        raise AppError("not_found", "There is no such role.", status_code=404)

    before = {permission.code for permission in role.permissions}
    role.permissions = roles.list_permissions(session, codes)
    session.flush()
    require_an_administrator(session)

    after = {permission.code for permission in role.permissions}
    approval_rules.require_approvers(session, role, after)
    if after != before:
        audit.record(
            session,
            user_id=actor_id,
            action="permissions_changed",
            entity_type="role",
            entity_id=role_id,
            entity_name=role.role_name,
            before={"removed": sorted(before - after)},
            after={"added": sorted(after - before)},
        )
    session.commit()
    return to_out(role)


def to_out(role: Role) -> RoleOut:
    return RoleOut(
        role_id=role.role_id, role_name=role.role_name, permissions=[p.code for p in role.permissions]
    )
