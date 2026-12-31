"""What is missing, for one plan and for all plans together.

    shortage = needed - usable stock - incoming, and never below 0

Usable stock is what is on hand, minus what other plans reserved. Incoming is what suppliers still owe
on sent orders, if they expect to deliver before the plan starts. The shortage is given twice: like
this, and with the safety stock added to what is needed.

One plan alone cannot see that a second plan counts on the same free stock. The list of all shortages
can: it adds the plans up in the order in which they start.
"""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.types import utc_now
from app.models import Material
from app.repositories import inventory, production_plans, purchase_orders
from app.repositories.production_plans import Demand
from app.repositories.purchase_orders import Incoming
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.master_data import Unit
from app.schemas.production import IncomingOrder, ShortageOut, ShortPlan, StockCheck

NOTHING = Decimal(0)


# The calculations


def gross_quantity(per_unit: Decimal, scrap_percent: Decimal, planned: int, unit: str) -> Decimal:
    """What the whole plan needs of one material. Rounded up, because half a bearing does not exist."""
    exact = per_unit * planned * (1 + scrap_percent / 100)
    return exact.quantize(Decimal(1) if Unit(unit).is_whole else Decimal("0.001"), ROUND_CEILING)


def net_shortage(
    needed: Decimal, usable: Decimal, incoming: Decimal, safety_stock: Decimal = NOTHING
) -> Decimal:
    return max(NOTHING, needed + safety_stock - usable - incoming)


@dataclass(frozen=True)
class Supply:
    """What there is of one material, and which open plans want it."""

    on_hand: Decimal
    incoming: Collection[Incoming]
    demand: Collection[Demand]

    def incoming_before(self, day: date) -> list[Incoming]:
        return [order for order in self.incoming if order.expected_date < day]


@dataclass(frozen=True)
class Position:
    """All plans together, on the start date of one of them."""

    day: date
    needed: Decimal
    usable: Decimal
    incoming: Decimal

    @property
    def missing(self) -> Decimal:
        """Negative when something is left over."""
        return self.needed - self.usable - self.incoming


def positions(supply: Supply) -> list[Position]:
    """One for each start date: what the plans up to that day need, against what they can use.

    What later plans reserved is not usable, even though it is still there.
    """
    result = []
    for day in sorted({demand.start_date for demand in supply.demand}):
        later = sum((each.reserved for each in supply.demand if each.start_date > day), NOTHING)
        result.append(
            Position(
                day=day,
                needed=sum((each.needed for each in supply.demand if each.start_date <= day), NOTHING),
                usable=supply.on_hand - later,
                incoming=_total(supply.incoming_before(day)),
            )
        )
    return result


# One plan


class PlanChecker:
    """Compares what plans need with what there is. Reads everything once, for any number of plans."""

    def __init__(self, session: Session, material_ids: Collection[int]):
        self._supplies = _load(session, material_ids)
        self._requested = purchase_orders.requested(session, material_ids)

    def check(self, plan_id: int, start_date: date, material: Material, needed: Decimal) -> StockCheck:
        supply = self._supplies[material.material_id]
        others = [each for each in supply.demand if each.plan_id != plan_id]
        reserved_for_others = sum((each.reserved for each in others), NOTHING)
        usable = supply.on_hand - reserved_for_others
        orders = supply.incoming_before(start_date)
        incoming = _total(orders)
        with_safety_stock = net_shortage(needed, usable, incoming, material.safety_stock)
        requested = self._requested.get(material.material_id, NOTHING)
        today = utc_now().date()
        return StockCheck(
            needed_quantity=needed,
            on_hand_quantity=supply.on_hand,
            reserved_for_others=reserved_for_others,
            usable_quantity=usable,
            incoming_quantity=incoming,
            incoming_orders=[
                IncomingOrder(
                    po_id=order.po_id,
                    number=f"PO-{order.po_id:04d}",
                    expected_date=order.expected_date,
                    is_late=order.expected_date < today,
                    quantity=order.quantity,
                )
                for order in orders
            ],
            safety_stock=material.safety_stock,
            shortage=net_shortage(needed, usable, incoming),
            shortage_with_safety_stock=with_safety_stock,
            wanted_by_others=sum((each.needed - each.reserved for each in others), NOTHING),
            requested_quantity=requested,
            to_request_quantity=max(NOTHING, with_safety_stock - requested),
        )


# All plans


def list_shortages(session: Session, page: PageRequest) -> Page[ShortageOut]:
    found = find_shortages(session)
    return to_page(found[page.offset : page.offset + page.page_size], len(found), page)


def find_shortages(session: Session) -> list[ShortageOut]:
    """The first to run short comes first. Those that only eat into the safety stock come last."""
    needed_ids = {demand.material_id for demand in production_plans.open_demand(session)}
    supplies = _load(session, needed_ids)
    requested = purchase_orders.requested(session, needed_ids)
    materials = session.scalars(select(Material).where(Material.material_id.in_(needed_ids)))
    found = [
        shortage
        for material in materials
        if (
            shortage := _shortage_of(
                material, supplies[material.material_id], requested.get(material.material_id, NOTHING)
            )
        )
    ]
    return sorted(found, key=lambda each: (each.short_from or date.max, each.material_code))


def _shortage_of(material: Material, supply: Supply, requested: Decimal) -> ShortageOut | None:
    days = positions(supply)
    # The earliest of equals.
    worst = max(days, key=lambda position: position.missing)
    with_safety_stock = net_shortage(worst.needed, worst.usable, worst.incoming, material.safety_stock)
    if not with_safety_stock:
        return None
    return ShortageOut(
        material_id=material.material_id,
        material_code=material.material_code,
        material_name=material.material_name,
        unit=material.unit,
        needed_quantity=worst.needed,
        usable_quantity=worst.usable,
        incoming_quantity=worst.incoming,
        safety_stock=material.safety_stock,
        shortage=net_shortage(worst.needed, worst.usable, worst.incoming),
        shortage_with_safety_stock=with_safety_stock,
        short_from=next((position.day for position in days if position.missing > 0), None),
        requested_quantity=requested,
        to_request_quantity=max(NOTHING, with_safety_stock - requested),
        plans=[
            ShortPlan(
                plan_id=demand.plan_id,
                number=f"PP-{demand.plan_id:04d}",
                start_date=demand.start_date,
                needed_quantity=demand.needed,
            )
            for demand in supply.demand
        ],
    )


def _load(session: Session, material_ids: Collection[int]) -> dict[int, Supply]:
    on_hand = inventory.on_hand(session, material_ids)
    incoming, demand = defaultdict(list), defaultdict(list)
    for order in purchase_orders.incoming(session, material_ids):
        incoming[order.material_id].append(order)
    for each in production_plans.open_demand(session, material_ids):
        demand[each.material_id].append(each)
    return {
        material_id: Supply(
            on_hand=on_hand.get(material_id, NOTHING),
            incoming=incoming[material_id],
            demand=demand[material_id],
        )
        for material_id in material_ids
    }


def _total(orders: Collection[Incoming]) -> Decimal:
    return sum((order.quantity for order in orders), NOTHING)
