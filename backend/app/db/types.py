from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Numeric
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


class JsonDocument(TypeDecorator):
    """Oracle returns every number in JSON as a Decimal. This makes whole numbers, such as IDs, whole again."""

    impl = JSON
    cache_ok = True

    def process_result_value(self, value: Any, dialect):
        return _whole_numbers(value)


def _whole_numbers(value: Any) -> Any:
    if isinstance(value, dict):
        return {name: _whole_numbers(each) for name, each in value.items()}
    if isinstance(value, list):
        return [_whole_numbers(each) for each in value]
    if isinstance(value, Decimal) and value == value.to_integral_value():
        return int(value)
    return value


def utc_now() -> datetime:
    return datetime.now(UTC)
