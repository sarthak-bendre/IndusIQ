"""Shared steps for records that are created, edited and deactivated, but never deleted.

A service adds its own rules around these. Each function here commits.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.base import Base
from app.repositories import records
from app.schemas.common import plain_number
from app.services import audit


@dataclass(frozen=True)
class Duplicate:
    """What to tell the user when a unique constraint refuses a value."""

    code: str
    field: str
    message: str


@dataclass(frozen=True)
class RecordType:
    model: type[Base]
    entity_type: str  # Its name in the audit log.
    audited: tuple[str, ...]  # The fields the audit log records.
    title: Callable[[Any], str]  # How the audit log names one record.
    duplicates: Mapping[str, Duplicate]  # By constraint name.


def find(session: Session, kind: RecordType, record_id: int) -> Any:
    return _require(session.get(kind.model, record_id), kind)


def lock(session: Session, kind: RecordType, record_id: int) -> Any:
    return _require(records.lock(session, kind.model, record_id), kind)


def create(session: Session, kind: RecordType, actor_id: int | None, record: Any) -> None:
    session.add(record)
    _flush(session, kind)
    after = {field: value for field, value in _describe(kind, record).items() if value is not None}
    _record(session, kind, actor_id, "created", record, after=after)
    session.commit()


def update(session: Session, kind: RecordType, actor_id: int, record: Any, changes: dict[str, Any]) -> None:
    """The record must be locked."""
    before = _describe(kind, record)
    for field, value in changes.items():
        setattr(record, field, value)
    _flush(session, kind)
    if changed := audit.differences(before, _describe(kind, record)):
        _record(session, kind, actor_id, "updated", record, **changed)
    session.commit()


def set_active(session: Session, kind: RecordType, actor_id: int, record: Any, is_active: bool) -> None:
    """The record must be locked."""
    if record.is_active != is_active:
        record.is_active = is_active
        _record(session, kind, actor_id, "activated" if is_active else "deactivated", record)
    session.commit()


def _require(record: Any, kind: RecordType) -> Any:
    if record is None:
        name = kind.entity_type.replace("_", " ")
        raise AppError("not_found", f"There is no such {name}.", status_code=404)
    return record


def _flush(session: Session, kind: RecordType) -> None:
    try:
        session.flush()
    except IntegrityError as error:
        for constraint, duplicate in kind.duplicates.items():
            if constraint.upper() in str(error.orig).upper():
                fields = {duplicate.field: duplicate.message}
                raise AppError(duplicate.code, duplicate.message, fields=fields) from error
        raise


def _describe(kind: RecordType, record: Any) -> dict[str, Any]:
    values = {field: getattr(record, field) for field in kind.audited}
    return {
        field: plain_number(value) if isinstance(value, Decimal) else value for field, value in values.items()
    }


def _record(session: Session, kind: RecordType, actor_id: int | None, action: str, record: Any, **data) -> None:
    audit.record(
        session,
        user_id=actor_id,
        action=action,
        entity_type=kind.entity_type,
        entity_id=inspect(record).identity[0],
        entity_name=kind.title(record),
        **data,
    )
