from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Identity, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UtcDateTime, utc_now


class AuditLog(Base):
    """Who did what, and when. The API's database user can add rows but never change them."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index(None, "entity_type", "entity_id"),)

    audit_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # Empty when nobody was logged in, such as for a failed login.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    # Text, because a failed login is recorded against an email address.
    entity_id: Mapped[str | None] = mapped_column(String(254))
    # The name at the time, so the entry still makes sense after a rename.
    entity_name: Mapped[str | None] = mapped_column(String(254))
    action: Mapped[str] = mapped_column(String(60))
    before_data: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    after_data: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now, index=True)
