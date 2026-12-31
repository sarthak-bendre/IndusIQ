"""What needs someone's attention, and who has already seen it."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import JsonDocument, UtcDateTime, utc_now


class Alert(Base):
    """Open until its reason is gone. Only services/alerts.py adds and closes them."""

    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('shortage', 'reorder', 'late_order', 'approval', 'price_increase')", name="kind"
        ),
        # Oracle treats two empty closed_at as equal here, so nothing can have two open alerts.
        UniqueConstraint("kind", "subject_id", "closed_at"),
    )

    alert_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    # The material, order, approval step or order line that it is about. The kind says which.
    subject_id: Mapped[int]
    # The figures to show. They follow the subject as long as the alert is open.
    details: Mapped[dict] = mapped_column(JsonDocument)
    raised_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, index=True)


class AlertCheck(Base):
    """One row. Whoever looks for alerts locks it, so two checks cannot run at the same time."""

    __tablename__ = "alert_checks"
    __table_args__ = (CheckConstraint("check_id = 1", name="check_id"),)

    check_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class AlertView(Base):
    """The newest alert that a person has seen. Every later one is new to them."""

    __tablename__ = "alert_views"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    last_alert_id: Mapped[int]
