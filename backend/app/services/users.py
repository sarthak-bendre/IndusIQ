"""Rules for managing users. There is no delete: history must keep pointing at real people."""

from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.core.security import hash_password
from app.db.types import utc_now
from app.models import Role, User
from app.repositories import refresh_tokens, roles, users
from app.schemas.common import Page, PageRequest
from app.schemas.users import UserCreate, UserOut, UserUpdate
from app.services import audit


def list_users(
    session: Session,
    page: PageRequest,
    sort: str,
    text: str | None,
    role_id: int | None,
    is_active: bool | None,
) -> Page[UserOut]:
    found, total = users.search(session, page, sort, text, role_id, is_active)
    return Page(items=[to_out(user) for user in found], total=total, page=page.page, page_size=page.page_size)


def create_user(session: Session, actor_id: int | None, data: UserCreate) -> UserOut:
    role = _get_role(session, data.role_id)
    user = User(name=data.name, email=data.email, role=role, password_hash=hash_password(data.password))
    try:
        users.add(session, user)
    except IntegrityError as error:
        raise _explain(error) from error
    _record(session, actor_id, "created", user, after=_describe(user))
    session.commit()
    return to_out(user)


def update_user(session: Session, actor_id: int, user_id: int, data: UserUpdate) -> UserOut:
    users.lock_permission(session, PermissionCode.SYSTEM_MANAGE)
    user = _lock_user(session, user_id)
    before = _describe(user)
    changes = data.model_dump(exclude_unset=True)

    if "role_id" in changes and changes["role_id"] != user.role_id:
        if user_id == actor_id:
            raise AppError("own_account", "You cannot change your own role.")
        user.role = _get_role(session, changes.pop("role_id"))
    changes.pop("role_id", None)
    for field, value in changes.items():
        setattr(user, field, value)
    try:
        session.flush()
    except IntegrityError as error:
        raise _explain(error) from error
    require_an_administrator(session)

    after = _describe(user)
    changed = [field for field in after if after[field] != before[field]]
    if changed:
        _record(
            session,
            actor_id,
            "updated",
            user,
            before={field: before[field] for field in changed},
            after={field: after[field] for field in changed},
        )
    session.commit()
    return to_out(user)


def set_active(session: Session, actor_id: int, user_id: int, is_active: bool) -> UserOut:
    if user_id == actor_id and not is_active:
        raise AppError("own_account", "You cannot deactivate your own account.")
    users.lock_permission(session, PermissionCode.SYSTEM_MANAGE)
    user = _lock_user(session, user_id)
    if user.is_active != is_active:
        user.is_active = is_active
        session.flush()
        if not is_active:
            require_an_administrator(session)
            refresh_tokens.revoke_user(session, user_id, utc_now())
        _record(session, actor_id, "activated" if is_active else "deactivated", user)
    session.commit()
    return to_out(user)


def reset_password(session: Session, actor_id: int, user_id: int, password: str) -> None:
    user = _lock_user(session, user_id)
    user.password_hash = hash_password(password)
    # Whoever knew the old password must not stay signed in.
    refresh_tokens.revoke_user(session, user_id, utc_now())
    _record(session, actor_id, "password_reset", user)
    session.commit()


def require_an_administrator(session: Session) -> None:
    """Call after a change and before commit, while holding the lock from lock_permission."""
    if users.count_active_with_permission(session, PermissionCode.SYSTEM_MANAGE) == 0:
        raise AppError("last_administrator", "At least one active user must be able to manage the system.")


def to_out(user: User) -> UserOut:
    return UserOut(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        role_id=user.role.role_id,
        role_name=user.role.role_name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _lock_user(session: Session, user_id: int) -> User:
    user = users.lock(session, user_id)
    if user is None:
        raise AppError("not_found", "There is no such user.", status_code=404)
    return user


def _get_role(session: Session, role_id: int) -> Role:
    role = roles.get(session, role_id)
    if role is None:
        message = "Choose a role from the list."
        raise AppError("validation_error", message, status_code=422, fields={"role_id": message})
    return role


def _explain(error: IntegrityError) -> Exception:
    if "UQ_USERS_EMAIL" in str(error.orig).upper():
        message = "Another user already has this email."
        return AppError("email_taken", message, fields={"email": message})
    return error


def _describe(user: User) -> dict[str, Any]:
    """What the audit log may show. The password hash is left out on purpose."""
    return {"name": user.name, "email": user.email, "role": user.role.role_name}


def _record(session: Session, actor_id: int | None, action: str, user: User, before=None, after=None) -> None:
    audit.record(
        session,
        user_id=actor_id,
        action=action,
        entity_type="user",
        entity_id=user.user_id,
        before=before,
        after=after,
    )
