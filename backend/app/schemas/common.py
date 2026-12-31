"""Shapes that several endpoints share."""

import re
from decimal import Decimal
from typing import Annotated

from fastapi import Depends, Query
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
)


def plain_number(value: Decimal) -> str:
    """180.5000 becomes "180.5". Sent as text, because JavaScript would round large decimals."""
    return f"{value.normalize():f}"


def text(max_length: int):
    """Text that must say something. Oracle stores an empty string as NULL, so blanks are refused."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


def optional_text(max_length: int):
    """Text that may be missing. Blank means missing."""
    return Annotated[text(max_length) | None, BeforeValidator(_blank_to_none)]


def _blank_to_none(value):
    return None if isinstance(value, str) and not value.strip() else value


def _check_code(code: str) -> str:
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._/-]*", code):
        raise ValueError("Use letters, digits, and - . _ / only, starting with a letter or digit")
    return code


Text120 = text(120)
# Upper case, so "brg-6205" and "BRG-6205" cannot be two records.
Code = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, max_length=40),
    AfterValidator(_check_code),
]
AsText = PlainSerializer(plain_number, return_type=str, when_used="json")
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=4), AsText]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=3), AsText]
# May be below zero.
Difference = Annotated[Decimal, AsText]
# For amounts that cannot be zero, such as a pack size.
PositiveQuantity = Annotated[Quantity, Field(gt=0)]
SearchText = Annotated[str | None, Query(max_length=120), AfterValidator(lambda s: (s or "").strip() or None)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class Update(BaseModel):
    """Base for edits: send only what changes."""

    @model_validator(mode="after")
    def something_changes(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        return self


class Page[Item](BaseModel):
    items: list[Item]
    total: int
    page: int
    page_size: int


class PageRequest(BaseModel):
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def read_page_request(
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PageRequest:
    return PageRequest(page=page, page_size=page_size)


PageDep = Annotated[PageRequest, Depends(read_page_request)]


def to_page[Item](items: list[Item], total: int, request: PageRequest) -> Page[Item]:
    return Page(items=items, total=total, page=request.page, page_size=request.page_size)
