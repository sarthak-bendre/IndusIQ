"""Lets sample data lie in the past."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.db.types import utc_now
from app.models import GoodsReceipt, QualityInspection, StockMovement


class Clock:
    def __init__(self, now: datetime | None = None):
        self.now = now or utc_now()


@contextmanager
def recorded_at(session: Session, clock: Clock) -> Iterator[None]:
    """Date the records that nobody can change once they are written. Others can be dated afterwards."""

    def set_dates(session: Session, *_) -> None:
        for record in session.new:
            if isinstance(record, GoodsReceipt | StockMovement):
                record.created_at = clock.now
            elif isinstance(record, QualityInspection):
                record.inspected_at = clock.now

    event.listen(session, "before_flush", set_dates)
    try:
        yield
    finally:
        event.remove(session, "before_flush", set_dates)
