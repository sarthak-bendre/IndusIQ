"""When to order a material again, and how much.

    reorder point = average daily use x delivery time in days + safety stock
    projected stock = in stock + still to come from suppliers - still needed by confirmed plans

Once the projected stock is down to the reorder point, there is just enough left until a delivery
arrives. The suggestion then fills it up to the reorder point plus the use of the order period (30 days),
without what is already requested, and rounds up to what the supplier delivers.

Example: 20 a day x 5 days + 30 safety stock = 130. With 130 left, the order is 30 days x 20 = 600.

Nothing is ordered by itself. A person turns a suggestion into a requisition.
"""

from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.core.csv_file import to_csv
from app.core.errors import AppError
from app.core.permissions import SEES_SUPPLIER_PRICE
from app.models import SupplierMaterial
from app.repositories import purchase_orders
from app.repositories import stock_facts as offers
from app.schemas.app_settings import AppSettings
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, to_page
from app.schemas.planning import ReorderAdvice
from app.services import app_settings, stock_facts
from app.services.stock_facts import NOTHING, StockFacts, round_up

# The calculations


def reorder_point(facts: StockFacts, lead_time_days: int) -> Decimal:
    """The level that someone typed in, if there is one. Otherwise the calculated one."""
    material = facts.material
    if material.reorder_level is not None:
        return material.reorder_level
    return round_up(facts.use_in(lead_time_days) + material.safety_stock, material.unit)


def order_quantity(missing: Decimal, minimum: Decimal, pack_size: Decimal) -> Decimal:
    """At least the minimum, in full packs."""
    if missing <= 0:
        return NOTHING
    return (max(missing, minimum) / pack_size).to_integral_value(ROUND_CEILING) * pack_size


def advise(
    facts: StockFacts, offer: SupplierMaterial | None, requested: Decimal, order_days: int
) -> ReorderAdvice:
    material = facts.material
    # Without a supplier nobody knows the delivery time, so only the safety stock protects.
    point = reorder_point(facts, offer.lead_time_days if offer else 0)
    target = point + round_up(facts.use_in(order_days), material.unit)
    projected = facts.projected
    is_due = material.is_active and projected <= point and projected < target
    suggested = NOTHING
    if is_due:
        minimum, pack_size = (offer.min_order_quantity, offer.pack_size) if offer else (NOTHING, None)
        missing = target - projected - requested
        suggested = order_quantity(missing, minimum, pack_size) if pack_size else max(NOTHING, missing)
    return ReorderAdvice(
        material_id=material.material_id,
        material_code=material.material_code,
        material_name=material.material_name,
        unit=material.unit,
        on_hand_quantity=facts.on_hand,
        incoming_quantity=facts.incoming,
        needed_quantity=facts.needed,
        projected_quantity=projected,
        used_quantity=facts.used,
        days_counted=facts.days_counted,
        daily_use=facts.use_in(1).quantize(Decimal("0.001"), ROUND_HALF_UP),
        lead_time_days=offer.lead_time_days if offer else None,
        safety_stock=material.safety_stock,
        reorder_point=point,
        is_manual=material.reorder_level is not None,
        order_days=order_days,
        target_quantity=target,
        is_due=is_due,
        days_left=_days_left(facts),
        requested_quantity=requested,
        suggested_quantity=suggested,
        supplier_id=offer.supplier_id if offer else None,
        supplier_name=offer.supplier.name if offer else None,
        min_order_quantity=offer.min_order_quantity if offer else None,
        pack_size=offer.pack_size if offer else None,
        unit_price=offer.unit_price if offer else None,
        value=(suggested * offer.unit_price).quantize(Decimal("0.0001")) if offer else None,
    )


def _days_left(facts: StockFacts) -> int | None:
    if facts.projected <= 0:
        return 0
    if not facts.used:
        return None
    return int((facts.projected * facts.days_counted / facts.used).to_integral_value(ROUND_FLOOR))


# Reading


def find_due(session: Session) -> list[ReorderAdvice]:
    """Every material to reorder. The first to run out comes first, those without any use come last."""
    found = [advice for advice in _advise_all(session, app_settings.get(session)) if advice.is_due]
    found.sort(key=lambda each: (each.days_left is None, each.days_left or 0, each.material_code))
    return found


def list_due(session: Session, user: CurrentUser, page: PageRequest) -> Page[ReorderAdvice]:
    found = find_due(session)
    shown = found[page.offset : page.offset + page.page_size]
    return to_page([_visible_to(user, advice) for advice in shown], len(found), page)


def get_advice(session: Session, user: CurrentUser, material_id: int) -> ReorderAdvice:
    """The same calculation for one material, whether it is due or not."""
    found = advise_on(session, user, [material_id])
    if not found:
        raise AppError("not_found", "There is no such material.", status_code=404)
    return found[0]


def advise_on(session: Session, user: CurrentUser, material_ids: list[int]) -> list[ReorderAdvice]:
    found = _advise_all(session, app_settings.get(session), material_ids)
    return [_visible_to(user, advice) for advice in found]


def export_due(session: Session, user: CurrentUser) -> str:
    header = (
        "Material", "Name", "Unit", "In stock", "To come", "Needed by plans", "Projected",
        "Average daily use", "Delivery days", "Safety stock", "Reorder point", "Requested",
        "Suggested", "Supplier", "Price", "Value",
    )  # fmt: skip
    return to_csv(
        header,
        (
            (
                a.material_code, a.material_name, a.unit, a.on_hand_quantity, a.incoming_quantity,
                a.needed_quantity, a.projected_quantity, a.daily_use, a.lead_time_days, a.safety_stock,
                a.reorder_point, a.requested_quantity, a.suggested_quantity, a.supplier_name,
                a.unit_price, a.value,
            )
            for a in (_visible_to(user, advice) for advice in find_due(session))
        ),
    )  # fmt: skip


def _advise_all(
    session: Session, settings: AppSettings, material_ids: list[int] | None = None
) -> list[ReorderAdvice]:
    all_facts = stock_facts.load(session, settings.usage_days, material_ids)
    ids = [facts.material.material_id for facts in all_facts]
    by_material = offers.usual_offers(session, ids)
    requested = purchase_orders.requested(session, ids)
    return [
        advise(
            facts,
            by_material.get(facts.material.material_id),
            requested.get(facts.material.material_id, NOTHING),
            settings.order_days,
        )
        for facts in all_facts
    ]


def _visible_to(user: CurrentUser, advice: ReorderAdvice) -> ReorderAdvice:
    if user.can(*SEES_SUPPLIER_PRICE):
        return advice
    return advice.model_copy(update={"unit_price": None, "value": None})
