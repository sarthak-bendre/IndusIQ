"""Users, roles, permissions and login sessions."""

from datetime import datetime

from sqlalchemy import CheckConstraint, Column, ForeignKey, Identity, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UtcDateTime, utc_now

role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", ForeignKey("roles.role_id"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.permission_id"), primary_key=True, index=True),
)


class Permission(Base):
    __tablename__ = "permissions"

    permission_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True)
    description: Mapped[str] = mapped_column(String(200))


class Role(Base):
    __tablename__ = "roles"

    role_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    role_name: Mapped[str] = mapped_column(String(60), unique=True)

    permissions: Mapped[list[Permission]] = relationship(
        secondary=role_permissions, order_by=Permission.permission_id
    )


class User(Base):
    __tablename__ = "users"
    # Without this, "A@x.com" and "a@x.com" could be two accounts.
    __table_args__ = (CheckConstraint("email = LOWER(email)", name="email_lowercase"),)

    user_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.role_id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    role: Mapped[Role] = relationship()


class RefreshToken(Base):
    """One row per token. All tokens that came from one login share a session_id."""

    __tablename__ = "refresh_tokens"

    token_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    used_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    user: Mapped[User] = relationship()
