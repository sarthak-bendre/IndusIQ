from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Permission, Role


def list_all(session: Session) -> list[Role]:
    return list(session.scalars(select(Role).order_by(Role.role_id).options(selectinload(Role.permissions))))


def get(session: Session, role_id: int) -> Role | None:
    return session.get(Role, role_id)


def get_by_name(session: Session, name: str) -> Role | None:
    return session.scalar(select(Role).where(Role.role_name == name))


def lock(session: Session, role_id: int) -> Role | None:
    return session.scalar(
        select(Role).where(Role.role_id == role_id).with_for_update().execution_options(populate_existing=True)
    )


def list_permissions(session: Session, codes: Collection[str] | None = None) -> list[Permission]:
    query = select(Permission).order_by(Permission.permission_id)
    if codes is not None:
        query = query.where(Permission.code.in_(codes))
    return list(session.scalars(query))
