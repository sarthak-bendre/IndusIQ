from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Permission, Role, User
from app.repositories.records import contains_text, fetch_page
from app.schemas.common import PageRequest

SORT_COLUMNS = {"name": func.lower(User.name), "email": User.email, "created_at": User.created_at}


def get_with_permissions(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id, options=[joinedload(User.role).selectinload(Role.permissions)])


def lock_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == email).with_for_update())


def search(
    session: Session,
    page: PageRequest,
    sort: str,
    text: str | None,
    role_id: int | None,
    is_active: bool | None,
) -> tuple[list[User], int]:
    query = select(User)
    if text:
        query = query.where(contains_text(text, User.name, User.email))
    if role_id is not None:
        query = query.where(User.role_id == role_id)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    return fetch_page(session, query.options(joinedload(User.role)), page, sort, SORT_COLUMNS)


def lock_permission(session: Session, code: str) -> None:
    """Make changes that could remove the last holder of a permission wait for each other."""
    session.execute(select(Permission.permission_id).where(Permission.code == code).with_for_update())


def count_active_with_permission(session: Session, code: str) -> int:
    return session.scalar(
        select(func.count(User.user_id))
        .join(User.role)
        .join(Role.permissions)
        .where(User.is_active == True, Permission.code == code)  # noqa: E712
    )
