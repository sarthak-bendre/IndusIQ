from fastapi import APIRouter

from app.api.users import Administrator
from app.db.session import SessionDep
from app.schemas.roles import PermissionOut, RoleOut, RolePermissionsUpdate
from app.services import roles

router = APIRouter(tags=["Users and roles"])


@router.get("/roles")
def list_roles(_user: Administrator, session: SessionDep) -> list[RoleOut]:
    return roles.list_roles(session)


@router.get("/permissions")
def list_permissions(_user: Administrator, session: SessionDep) -> list[PermissionOut]:
    return roles.list_permissions(session)


@router.put("/roles/{role_id}/permissions")
def set_permissions(
    user: Administrator, session: SessionDep, role_id: int, data: RolePermissionsUpdate
) -> RoleOut:
    """Replace the role's permissions. Everyone with the role is affected at once."""
    return roles.set_permissions(session, user.user_id, role_id, data.permissions)
