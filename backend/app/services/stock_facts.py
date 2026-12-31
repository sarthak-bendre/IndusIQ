"""What is known about each material today. Reorder suggestions and the search for slow and excess stock
both start from this, so they never disagree about stock or use."""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal

from sqlalchemy.orm import Session

from app.core.dates import COMPANY_TIME, company_today, start_of
from app.models import Material
from app.repositories import inventory, production_plans, purchase_orders, stock_facts
from app.schemas.master_data import Unit

NOTHING = Decimal(0)
# A material that has just been added has hardly any use yet. Until it is this old, its use is averaged
# over this many days, and its stock is not called too much.
NEW_DAYS = 30


@dataclass(frozen=True)
class StockFacts:
    material: Material
    on_hand: Decimal
    # What suppliers still owe on sent orders.
    incoming: Decimal
    # What confirmed plans still need.
    needed: Decimal
    # What was issued from stock during the days counted.
    used: Decimal
    days_counted: int
    first_moved_on: date | None
    last_used_on: date | None

    @property
    def projected(self) -> Decimal:
        """What is left once every order has arrived and every plan has its materials. Can be negative."""
        return self.on_hand + self.incoming - self.needed

    def use_in(self, days: int) -> Decimal:
        """What will be used in so many days if use stays the same."""
        return self.used * days / self.days_counted


def round_up(quantity: Decimal, unit: str) -> Decimal:
    return quantity.quantize(Decimal(1) if Unit(unit).is_whole else Decimal("0.001"), ROUND_CEILING)


def days_to_count(first_moved_on: date | None, today: date, usage_days: int) -> int:
    """A new material did not exist on all of the days, so its average must not count them all."""
    if first_moved_on is None:
        return usage_days
    return min(usage_days, max(NEW_DAYS, (today - first_moved_on).days))


def load(session: Session, usage_days: int, material_ids: Collection[int] | None = None) -> list[StockFacts]:
    """Of these materials or, without IDs, of all of them. By code."""
    today = company_today()
    materials = stock_facts.materials(session, material_ids)
    ids = [material.material_id for material in materials]
    on_hand = inventory.on_hand(session, ids)
    use = stock_facts.use(session, start_of(today - timedelta(days=usage_days)), ids)
    incoming, needed = defaultdict(Decimal), defaultdict(Decimal)
    for order in purchase_orders.incoming(session, ids):
        incoming[order.material_id] += order.quantity
    for demand in production_plans.open_demand(session, ids):
        needed[demand.material_id] += demand.needed

    facts = []
    for material in materials:
        material_id = material.material_id
        moved = use.get(material_id)
        first_moved_on = company_day(moved.first_moved_at) if moved else None
        facts.append(
            StockFacts(
                material=material,
                on_hand=on_hand.get(material_id, NOTHING),
                incoming=incoming[material_id],
                needed=needed[material_id],
                used=moved.quantity if moved else NOTHING,
                days_counted=days_to_count(first_moved_on, today, usage_days),
                first_moved_on=first_moved_on,
                last_used_on=company_day(moved.last_used_at) if moved and moved.last_used_at else None,
            )
        )
    return facts


def company_day(moment: datetime) -> date:
    return moment.astimezone(COMPANY_TIME).date()
