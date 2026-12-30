from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.permissions import PermissionCode, require_permission
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.schemas.users import PasswordReset, UserCreate, UserOut, UserSort, UserUpdate
from app.services import users

router = APIRouter(prefix="/users", tags=["Users and roles"])

Administrator = Annotated[CurrentUser, Depends(require_permission(PermissionCode.SYSTEM_MANAGE))]


@router.get("")
def list_users(
    _user: Administrator,
    session: SessionDep,
    page: PageDep,
    sort: UserSort = "name",
    search: Annotated[str | None, Query(max_length=120)] = None,
    role_id: int | None = None,
    is_active: bool | None = None,
) -> Page[UserOut]:
    return users.list_users(session, page, sort, (search or "").strip() or None, role_id, is_active)


@router.post("", status_code=201)
def create_user(user: Administrator, session: SessionDep, data: UserCreate) -> UserOut:
    return users.create_user(session, user.user_id, data)


@router.patch("/{user_id}")
def update_user(user: Administrator, session: SessionDep, user_id: int, data: UserUpdate) -> UserOut:
    return users.update_user(session, user.user_id, user_id, data)


@router.post("/{user_id}/activate")
def activate_user(user: Administrator, session: SessionDep, user_id: int) -> UserOut:
    return users.set_active(session, user.user_id, user_id, is_active=True)


@router.post("/{user_id}/deactivate")
def deactivate_user(user: Administrator, session: SessionDep, user_id: int) -> UserOut:
    """Sign the user out everywhere and stop them signing in. Their history stays."""
    return users.set_active(session, user.user_id, user_id, is_active=False)


@router.post("/{user_id}/password", status_code=204)
def reset_password(user: Administrator, session: SessionDep, user_id: int, data: PasswordReset) -> None:
    """Set a new password and sign the user out everywhere."""
    users.reset_password(session, user.user_id, user_id, data.password)
