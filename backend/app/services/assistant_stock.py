"""What the assistant finds about stock. Every figure comes from the service behind the page."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import words
from app.models import Material
from app.schemas.analytics import InventoryReport
from app.schemas.auth import CurrentUser
from app.schemas.inventory import MaterialStock
from app.schemas.planning import IdleFilter, IdleStock, ReorderAdvice
from app.schemas.production import ShortageOut
from app.services import analytics, inventory, reorder, shortages, slow_stock
from app.services.assistant_finding import (
    EVERYTHING,
    NOTHING,
    RECORDS_TOLD,
    Asked,
    Found,
    count_are,
    link,
    worth,
)
from app.services.supplier_scores import percent

# What to reorder


def find_reorder(session: Session, user: CurrentUser, asked: Asked) -> Found:
    if asked.materials is None:
        found = reorder.list_due(session, user, EVERYTHING).items
    else:
        found = reorder.advise_on(session, user, asked.material_ids)
    columns = (
        "Material", "Name", "#Expected stock", "#Reorder point", "#Requested", "#Suggested", "Supplier",
    )  # fmt: skip
    rows = [
        (
            each.material_code,
            each.material_name,
            words.quantity(each.projected_quantity, each.unit),
            words.quantity(each.reorder_point, each.unit),
            words.quantity(each.requested_quantity, each.unit),
            words.quantity(each.suggested_quantity, each.unit),
            each.supplier_name or "",
        )
        for each in found
    ]
    if asked.one_material:
        (each,) = found
        return Found(
            _reorder_answer(each),
            f"/materials/{each.material_id}",
            facts=_reorder_facts(each),
            columns=columns,
            rows=rows,
            sentences=_reorder_reasons(each),
        )
    due = [each for each in found if each.is_due]
    return Found(
        f"{count_are(len(due), 'material')} down to the reorder point."
        if due
        else f"Nothing{asked.of_material} is down to its reorder point.",
        "/inventory/reorder",
        facts=[("To reorder", words.number(len(due)))],
        columns=columns,
        rows=rows,
        sentences=_reorder_sentences(due),
    )


def _reorder_answer(each: ReorderAdvice) -> str:
    expected = words.quantity(each.projected_quantity, each.unit)
    point = words.quantity(each.reorder_point, each.unit)
    if not each.is_due:
        return f"{each.material_code} is not due: {expected} are expected, above the reorder point of {point}."
    state = f"{each.material_code} is due: {expected} are expected, and the reorder point is {point}."
    return f"{state} {_order_advice(each)}"


def _order_advice(each: ReorderAdvice) -> str:
    requested, suggested = (
        words.quantity(value, each.unit) for value in (each.requested_quantity, each.suggested_quantity)
    )
    if not each.suggested_quantity:
        return "Enough is requested already."
    if each.requested_quantity:
        return f"{requested} are requested already, and {suggested} more are suggested."
    return f"The suggested order is {suggested}."


def _reorder_facts(each: ReorderAdvice) -> list[tuple[str, str]]:
    return [
        ("In stock", words.quantity(each.on_hand_quantity, each.unit)),
        ("Still to come", words.quantity(each.incoming_quantity, each.unit)),
        ("Needed by plans", words.quantity(each.needed_quantity, each.unit)),
        ("Average daily use", words.quantity(each.daily_use, each.unit)),
        ("Delivery time", "" if each.lead_time_days is None else words.count(each.lead_time_days, "day")),
        ("Safety stock", words.quantity(each.safety_stock, each.unit)),
    ]


def _reorder_reasons(each: ReorderAdvice) -> list[str]:
    safety = words.quantity(each.safety_stock, each.unit)
    use = words.quantity(each.daily_use, each.unit)
    if each.is_manual:
        sentences = ["The reorder point was typed in, so it is not worked out from the use."]
    elif each.lead_time_days is None:
        sentences = [f"No supplier sells it, so the reorder point is only the safety stock of {safety}."]
    else:
        delivery = f"{words.count(each.lead_time_days, 'day')} of delivery time"
        sentences = [f"The reorder point is {use} a day for {delivery}, plus {safety} of safety stock."]
    if each.days_left:
        days = words.count(each.days_left, "day")
        sentences.append(f"At the average use of {use} a day, the expected stock lasts about {days}.")
    if each.supplier_name:
        minimum = words.quantity(each.min_order_quantity, each.unit)
        sentences.append(f"The usual supplier is {each.supplier_name}, with a minimum order of {minimum}.")
    return sentences


def _reorder_sentences(due: list[ReorderAdvice]) -> list[str]:
    sentences = []
    short = sum(each.projected_quantity < 0 for each in due)
    if short:
        sentences.append(f"Materials without enough even for the confirmed plans: {words.number(short)}.")
    requested = sum(not each.suggested_quantity for each in due)
    if requested:
        sentences.append(f"Materials for which enough is requested already: {words.number(requested)}.")
    for each in due[:RECORDS_TOLD]:
        expected = words.quantity(abs(each.projected_quantity), each.unit)
        state = f"{expected} short of the plans" if each.projected_quantity < 0 else f"down to {expected}"
        sentences.append(f"{each.material_code} is {state}. {_order_advice(each)}")
    return sentences


# How much is there


def find_material_stock(session: Session, _user: CurrentUser, asked: Asked) -> Found:
    stocks = [(each, inventory.get_material_stock(session, each.material_id)) for each in asked.materials]
    if asked.one_material:
        return _one_stock(*stocks[0])
    in_stock = sum(stock.quantity_on_hand > 0 for _, stock in stocks)
    return Found(
        f"{words.number(in_stock)} of {words.count(len(stocks), 'matching material')} are in stock.",
        "/inventory",
        facts=[("Matching materials", words.number(len(stocks)))],
        columns=("Material", "Name", "#In stock", "#Free to use", "#Safety stock"),
        rows=[
            (
                material.material_code,
                material.material_name,
                words.quantity(stock.quantity_on_hand, material.unit),
                words.quantity(stock.quantity_available, material.unit),
                words.quantity(material.safety_stock, material.unit),
            )
            for material, stock in stocks
        ],
        sentences=[
            f"{words.quantity(stock.quantity_on_hand, material.unit)} of {material.material_code} are in stock"
            + (", which is below its safety stock." if stock.is_below_safety_stock else ".")
            for material, stock in stocks[:RECORDS_TOLD]
        ],
    )


def _one_stock(material: Material, stock: MaterialStock) -> Found:
    def quantity(value: Decimal) -> str:
        return words.quantity(value, material.unit)

    places = [each for each in stock.warehouses if each.quantity_on_hand]
    code, safety = material.material_code, quantity(material.safety_stock)
    sentences = []
    if len(places) > 1:
        sentences += [f"{quantity(each.quantity_on_hand)} are in {each.warehouse_name}." for each in places]
    if stock.is_below_safety_stock:
        sentences.append(f"The stock is below the safety stock of {safety}.")
    elif material.safety_stock:
        sentences.append(f"The safety stock of {safety} is covered.")
    sentences += [
        f"{quantity(each.quantity)} are reserved for {each.plan_number}, which starts on "
        f"{words.day(each.start_date)}."
        for each in stock.reservations[:RECORDS_TOLD]
    ]
    if stock.reservations:
        sentences.append(f"{quantity(stock.quantity_available)} are not reserved and free to use.")
    names = [each.warehouse_name for each in places]
    where = " and ".join(names) if len(names) < 3 else words.count(len(names), "warehouse")
    return Found(
        f"{quantity(stock.quantity_on_hand)} of {code} are in stock, in {where}."
        if places
        else f"{code} is not in stock.",
        f"/materials/{material.material_id}",
        facts=[
            ("In stock", quantity(stock.quantity_on_hand)),
            ("Free to use", quantity(stock.quantity_available)),
            ("Safety stock", safety),
        ],
        columns=("Warehouse", "Name", "#In stock", "#Reserved", "#Free to use"),
        rows=[
            (
                each.warehouse_code,
                each.warehouse_name,
                quantity(each.quantity_on_hand),
                quantity(each.quantity_reserved),
                quantity(each.quantity_available),
            )
            for each in places
        ],
        sentences=sentences,
    )


# What production lacks


def find_shortages(session: Session, _user: CurrentUser, asked: Asked) -> Found:
    found = [each for each in shortages.find_shortages(session) if asked.has_material(each.material_id)]
    missing = sum(each.shortage > 0 for each in found)
    if not found:
        message = f"The confirmed production plans have enough{asked.of_material}."
    elif asked.one_material:
        message = _shortage_answer(found[0])
    else:
        message = f"{words.count(missing, 'material')} will run short for the confirmed production plans."
        if len(found) > missing:
            message += f" {words.number(len(found) - missing)} more will fall below the safety stock."
    return Found(
        message,
        "/production/shortages",
        facts=[("Materials that run short", words.number(missing))],
        columns=("Material", "Name", "#Needed", "#Usable", "#To come", "#Missing", "From", "Plans"),
        rows=[
            (
                each.material_code,
                each.material_name,
                words.quantity(each.needed_quantity, each.unit),
                words.quantity(each.usable_quantity, each.unit),
                words.quantity(each.incoming_quantity, each.unit),
                words.quantity(each.shortage, each.unit),
                words.day(each.short_from) if each.short_from else "",
                ", ".join(plan.number for plan in each.plans),
            )
            for each in found
        ],
        sentences=_shortage_reasons(found[0])
        if asked.one_material and found
        else [_shortage_sentence(each) for each in found[:RECORDS_TOLD]],
    )


def _shortage_answer(each: ShortageOut) -> str:
    if each.shortage:
        short, needed, usable = (
            words.quantity(value, each.unit)
            for value in (each.shortage, each.needed_quantity, each.usable_quantity)
        )
        return (
            f"{each.material_code} runs short by {short} from {words.day(each.short_from)}. "
            f"The plans need {needed}, and only {usable} are usable."
        )
    safety = words.quantity(each.safety_stock, each.unit)
    return f"{each.material_code} is enough for the plans, but not for the safety stock of {safety}."


def _shortage_reasons(each: ShortageOut) -> list[str]:
    incoming, requested, wanted = (
        words.quantity(value, each.unit)
        for value in (each.incoming_quantity, each.requested_quantity, each.to_request_quantity)
    )
    plans = ", ".join(plan.number for plan in each.plans)
    sentences = []
    if plans:
        sentences.append(f"The plans that run short are {plans}.")
    if each.incoming_quantity:
        sentences.append(f"{incoming} will arrive in time from suppliers.")
    else:
        sentences.append("Nothing will arrive in time from suppliers.")
    if each.requested_quantity:
        sentences.append(f"{requested} are requested, but not ordered yet.")
    if each.to_request_quantity:
        sentences.append(f"{wanted} should still be requested, which restores the safety stock too.")
    return sentences


def _shortage_sentence(each: ShortageOut) -> str:
    if not each.shortage:
        return f"{each.material_code} is enough for the plans, but cuts into the safety stock."
    short = words.quantity(each.shortage, each.unit)
    plans = ", ".join(plan.number for plan in each.plans)
    return f"{each.material_code} is short by {short} from {words.day(each.short_from)}, for {plans}."


# Stock that nobody needs


def find_slow_stock(session: Session, user: CurrentUser, asked: Asked) -> Found:
    found, days = _idle(session, user, asked, "slow")
    facts = [("Slow materials", words.number(len(found)))]
    if found and found[0].stock_value is not None:
        facts.append(("They are worth", worth(sum(each.stock_value for each in found))))
    have = "has" if len(found) == 1 else "have"
    return Found(
        f"{words.count(len(found), 'material')} {have} not been used for {days} days or longer."
        if found
        else f"No stock{asked.of_material} has been unused for {days} days.",
        link("/analytics/idle-stock", show="slow"),
        facts=facts,
        columns=("Material", "Name", "#In stock", "In stock since", "Last used", "#Worth"),
        rows=[
            (
                each.material_code,
                each.material_name,
                words.quantity(each.on_hand_quantity, each.unit),
                words.day(each.oldest_on),
                words.day(each.last_used_on) if each.last_used_on else "never",
                worth(each.stock_value),
            )
            for each in found
        ],
        sentences=[_slow_sentence(each) for each in found[:RECORDS_TOLD]],
    )


def _slow_sentence(each: IdleStock) -> str:
    used = f"was last used on {words.day(each.last_used_on)}" if each.last_used_on else "has never been used"
    left = words.quantity(each.on_hand_quantity, each.unit)
    value = f" It is worth {worth(each.stock_value)}." if each.stock_value is not None else ""
    return f"{each.material_code} {used}. In stock: {left}.{value}"


def find_excess_stock(session: Session, user: CurrentUser, asked: Asked) -> Found:
    found, _ = _idle(session, user, asked, "excess")
    facts = [("Materials in excess", words.number(len(found)))]
    if found and found[0].excess_value is not None:
        facts.append(("The excess is worth", worth(sum(each.excess_value for each in found))))
    return Found(
        f"There is more than needed of {words.count(len(found), 'material')}."
        if found
        else f"There is no more than needed{asked.of_material}.",
        link("/analytics/idle-stock", show="excess"),
        facts=facts,
        columns=("Material", "Name", "#In stock", "#Needed", "#Too much", "#Excess worth"),
        rows=[
            (
                each.material_code,
                each.material_name,
                words.quantity(each.on_hand_quantity, each.unit),
                words.quantity(each.kept_quantity, each.unit),
                words.quantity(each.excess_quantity, each.unit),
                worth(each.excess_value),
            )
            for each in found
        ],
        sentences=[_excess_sentence(each) for each in found[:RECORDS_TOLD]],
    )


def _excess_sentence(each: IdleStock) -> str:
    in_stock, excess = (
        words.quantity(value, each.unit) for value in (each.on_hand_quantity, each.excess_quantity)
    )
    value = f", worth {worth(each.excess_value)}" if each.excess_value is not None else ""
    return f"Of {in_stock} of {each.material_code}, {excess} are more than needed{value}."


def _idle(session: Session, user: CurrentUser, asked: Asked, show: str) -> tuple[list[IdleStock], int]:
    report = slow_stock.get_report(session, user, IdleFilter(show=show), EVERYTHING)
    return [each for each in report.items if asked.has_material(each.material_id)], report.slow_days


# What it is worth


def find_stock_value(session: Session, _user: CurrentUser, asked: Asked) -> Found:
    if asked.materials is not None:
        return _value_of_materials(session, asked)
    period = asked.period
    report = analytics.get_inventory_report(session, period)
    return Found(
        f"The stock was worth {words.rupees(report.stock_value)} at the end of {words.day(period.to_date)}.",
        link("/analytics/stock", period),
        facts=[
            ("Stock value", words.rupees(report.stock_value)),
            (f"When {words.day(period.from_date)} began", words.rupees(report.opening_value)),
            ("Used in this time", words.rupees(report.used_value)),
        ],
        columns=("Category", "#Worth", "#Share"),
        rows=[
            (each.name, words.rupees(each.amount), words.percent(percent(each.amount, report.stock_value)))
            for each in report.by_category
            if each.amount
        ],
        sentences=_value_sentences(report),
    )


def _value_sentences(report: InventoryReport) -> list[str]:
    change = report.stock_value - report.opening_value
    more = "more" if change >= 0 else "less"
    since = words.day(report.from_date)
    sentences = [f"The stock was worth {words.rupees(abs(change))} {more} than when {since} began."]
    for each in sorted(report.by_category, key=lambda each: -each.amount)[:3]:
        share = words.percent(percent(each.amount, report.stock_value))
        amount = words.rupees(each.amount)
        sentences.append(f"The category {each.name} was worth {amount}, which is {share} of the stock value.")
    if report.days_of_stock is not None:
        days = words.number(report.days_of_stock)
        sentences.append(f"At the use between these dates, the average stock would last {days} days.")
    return sentences


def _value_of_materials(session: Session, asked: Asked) -> Found:
    listed = analytics.list_stocked_materials(session, asked.period, None, EVERYTHING).items
    found = [each for each in listed if asked.has_material(each.material_id)]
    value = words.rupees(sum((each.value for each in found), NOTHING))
    on = words.day(asked.period.to_date)
    return Found(
        f"The stock{asked.of_material} was worth {value} at the end of {on}."
        if found
        else f"There was no stock{asked.of_material} at the end of {on}.",
        link("/analytics/stock", asked.period),
        facts=[("Stock value", value)],
        columns=("Material", "Name", "#Quantity", "#Worth"),
        rows=[
            (
                each.material_code,
                each.material_name,
                words.quantity(each.quantity, each.unit),
                words.rupees(each.value),
            )
            for each in found
        ],
        sentences=[
            f"{words.quantity(each.quantity, each.unit)} of {each.material_code} were worth "
            f"{words.rupees(each.value)}, at a standard cost of {words.price(each.standard_cost)}."
            for each in found[:RECORDS_TOLD]
        ],
    )
