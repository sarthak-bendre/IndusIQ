"""Queries that work for any table."""

import re
from collections.abc import Mapping

from sqlalchemy import ColumnElement, Select, func, inspect, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.db.base import Base
from app.schemas.common import PageRequest


def add(session: Session, record: Base) -> None:
    session.add(record)
    session.flush()


def lock[Model: Base](session: Session, model: type[Model], record_id: int) -> Model | None:
    """Lock the row until commit, so two changes to one record cannot mix."""
    key = inspect(model).primary_key[0]
    return session.scalar(
        select(model).where(key == record_id).with_for_update().execution_options(populate_existing=True)
    )


def contains_text(search: str, *columns: InstrumentedAttribute) -> ColumnElement[bool]:
    """Match any of the columns, ignoring upper and lower case."""
    return or_(*(func.lower(column).contains(search.lower(), autoescape=True) for column in columns))


def document_id(search: str, prefix: str) -> int | None:
    """With the prefix "PR", the texts "PR-0012", "pr 12" and "12" all mean document 12."""
    match = re.fullmatch(rf"(?:{prefix}[-\s]*)?0*(\d{{1,9}})", search, re.IGNORECASE)
    return int(match[1]) if match else None


def fetch_page(
    session: Session,
    query: Select,
    page: PageRequest,
    sort: str,
    sort_columns: Mapping[str, ColumnElement],
) -> tuple[list, int]:
    """Return one page of rows and the total. A "-" before the sort name means descending."""
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    column = sort_columns[sort.removeprefix("-")]
    # The key decides between equal values, so no row appears on two pages.
    key = inspect(query.column_descriptions[0]["entity"]).primary_key[0]
    query = query.order_by(column.desc() if sort.startswith("-") else column, key)
    return list(session.scalars(query.offset(page.offset).limit(page.page_size))), total
