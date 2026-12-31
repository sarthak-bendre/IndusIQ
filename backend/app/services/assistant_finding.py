"""What a topic is asked, and what it finds."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from app.core import words
from app.models import Material, Supplier
from app.schemas.analytics import Period
from app.schemas.common import PageRequest

NOTHING = Decimal(0)
EVERYTHING = PageRequest(page=1, page_size=100_000)
# The model chooses from the sentences, and a small one gets lost in a long list.
RECORDS_TOLD = 6


@dataclass(frozen=True)
class Asked:
    """What the question names. Without a period it is the usual one, and None stands for all."""

    period: Period
    materials: Sequence[Material] | None = None
    suppliers: Sequence[Supplier] | None = None

    @property
    def material_ids(self) -> list[int] | None:
        return None if self.materials is None else [each.material_id for each in self.materials]

    @property
    def supplier_ids(self) -> list[int] | None:
        return None if self.suppliers is None else [each.supplier_id for each in self.suppliers]

    @property
    def one_material(self) -> Material | None:
        return self.materials[0] if self.materials and len(self.materials) == 1 else None

    def has_material(self, material_id: int) -> bool:
        return self.materials is None or material_id in self.material_ids

    def has_supplier(self, supplier_id: int) -> bool:
        return self.suppliers is None or supplier_id in self.supplier_ids

    @property
    def of_material(self) -> str:
        """ " of BRG-6205", or nothing if the question names no material."""
        if self.materials is None:
            return ""
        return f" of {self.one_material.material_code}" if self.one_material else " of these materials"


@dataclass(frozen=True)
class Found:
    """The answer in one sentence, more sentences that may be of interest, and the figures behind them.

    Every sentence is put together here from the figures. The language model only chooses among them. So
    each must be true and clear without the others: no "that" or "of it" that needs the sentence before.
    Without rows, nothing was found.
    """

    message: str
    path: str
    facts: Sequence[tuple[str, str]] = ()
    columns: Sequence[str] = ()  # Those that begin with # hold numbers.
    rows: Sequence[Sequence[str]] = ()
    sentences: Sequence[str] = ()


def link(path: str, period: Period | None = None, **filters: str | date) -> str:
    if period:
        filters = {"from": period.from_date, "to": period.to_date, **filters}
    return f"{path}?{urlencode(filters)}" if filters else path


def count_are(value: int, one: str) -> str:
    """1 order is, 2 orders are."""
    return f"{words.count(value, one)} {'is' if value == 1 else 'are'}"


def worth(value: Decimal | None) -> str:
    """Empty for roles that may not see it."""
    return "" if value is None else words.rupees(value)
