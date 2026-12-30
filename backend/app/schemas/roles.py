from pydantic import BaseModel

from app.core.permissions import PermissionCode


class PermissionOut(BaseModel):
    code: str
    description: str


class RoleOut(BaseModel):
    role_id: int
    role_name: str
    permissions: list[str]


class RolePermissionsUpdate(BaseModel):
    """The complete new list, not only the changes."""

    permissions: set[PermissionCode]
