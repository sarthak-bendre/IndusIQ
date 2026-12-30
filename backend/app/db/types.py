from datetime import UTC, datetime

from sqlalchemy import Numeric
from sqlalchemy.dialects.oracle import TIMESTAMP
from sqlalchemy.types import TypeDecorator

# Exact decimals, never floating point.
QUANTITY = Numeric(18, 3)
MONEY = Numeric(18, 4)


class UtcDateTime(TypeDecorator):
    """Stores UTC in a plain TIMESTAMP and always hands back a time that says it is UTC."""

    impl = TIMESTAMP
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Times must include a time zone")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)
