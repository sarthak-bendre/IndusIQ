"""What the assistant finds about buying and suppliers. Every figure comes from the service of the page."""

from collections.abc import Callable, Sequence
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import words
from app.core.dates import company_today
from app.repositories import analytics as analytics_repository
from app.schemas.analytics import ProcurementReport, SupplierScore
from app.schemas.auth import CurrentUser
from app.schemas.orders import OrderFilter, OrderSummary
from app.schemas.planning import PriceIncrease
from app.schemas.requisitions import RequisitionFilter, RequisitionSummary
from app.services import analytics, price_changes, purchase_orders, requisitions, supplier_scores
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
from app.services.supplier_scores import ORDERS_NEEDED, percent

# Spending


def find_spending(session: Session, _user: CurrentUser, asked: Asked) -> Found:
    if asked.suppliers is not None or asked.materials is not None:
        return _spending_on(session, asked)
    report = analytics.get_procurement_report(session, asked.period)
    return Found(
        f"{words.rupees(report.spend)} was spent on goods from {words.count(report.order_count, 'order')}."
        if report.by_supplier
        else "Nothing was spent in this time.",
        link("/analytics/spending", asked.period),
        facts=[("Spent", words.rupees(report.spend)), ("Orders", words.number(report.order_count))],
        columns=("Supplier", "#Spent", "#Share"),
        rows=[
            (each.name, words.rupees(each.amount), words.percent(percent(each.amount, report.spend)))
            for each in report.by_supplier
        ],
        sentences=_spending_sentences(report),
    )


def _spending_sentences(report: ProcurementReport) -> list[str]:
    sentences = []
    for each in report.by_supplier[:3]:
        share = words.percent(percent(each.amount, report.spend))
        sentences.append(f"{words.rupees(each.amount)} went to {each.name}, which is {share} of the spending.")
    for each in report.by_category[:2]:
        share = words.percent(percent(each.amount, report.spend))
        amount = words.rupees(each.amount)
        sentences.append(f"{amount} was for the category {each.name}, which is {share} of the spending.")
    if len(report.by_month) > 1:
        most = max(report.by_month, key=lambda each: each.amount)
        month = f"{words.MONTHS[most.month.month - 1]} {most.month.year}"
        sentences.append(f"The month with the most spending was {month}, with {words.rupees(most.amount)}.")
    if report.price_variance:
        side = "above" if report.price_variance > 0 else "below"
        variance = words.rupees(abs(report.price_variance))
        sentences.append(f"The prices paid were {variance} {side} standard cost.")
    return sentences


def _spending_on(session: Session, asked: Asked) -> Found:
    goods = analytics_repository.spend_by_goods(
        session, asked.period, asked.supplier_ids, asked.material_ids
    )
    # Whoever names a supplier wants to see the materials, and the other way round.
    by_material = asked.suppliers is not None
    amounts: dict[tuple[str, ...], Decimal] = {}
    for each in goods:
        name = (each.material_code, each.material_name) if by_material else (each.supplier_name,)
        amounts[name] = amounts.get(name, NOTHING) + each.amount
    spent = sum(amounts.values(), NOTHING)
    ranked = sorted(amounts.items(), key=lambda item: (-item[1], item[0]))
    shares = [(name, words.rupees(amount), words.percent(percent(amount, spent))) for name, amount in ranked]
    was_for = "was for" if by_material else "went to"
    return Found(
        f"{words.rupees(spent) if amounts else 'Nothing'} was spent {_on_what(asked)} in this time.",
        link("/analytics/spending", asked.period),
        facts=[("Spent", words.rupees(spent))],
        columns=(*(("Material", "Name") if by_material else ("Supplier",)), "#Spent", "#Share"),
        rows=[(*name, amount, share) for name, amount, share in shares],
        sentences=[
            f"{amount} {was_for} {name[0]}, which is {share} of this spending."
            for name, amount, share in shares[:RECORDS_TOLD]
        ],
    )


def _on_what(asked: Asked) -> str:
    """ "on BRG-6205 at Shivneri Seals", or as much of it as the question names."""
    parts = []
    if asked.materials is not None:
        one = asked.one_material
        parts.append(f"on {one.material_code if one else words.count(len(asked.materials), 'material')}")
    if asked.suppliers is not None:
        count = len(asked.suppliers)
        parts.append(f"at {asked.suppliers[0].name if count == 1 else words.count(count, 'supplier')}")
    return " ".join(parts)


# Prices


def find_price_increases(session: Session, _user: CurrentUser, asked: Asked) -> Found:
    report = price_changes.list_increases(session, asked.period, EVERYTHING)
    found = [
        each
        for each in report.items
        if asked.has_material(each.material_id) and asked.has_supplier(each.supplier_id)
    ]
    rose = f"rose by {words.percent(report.limit_percent)} or more since the order before"
    extra = words.rupees(sum((each.extra_cost for each in found), NOTHING))
    return Found(
        f"{words.count(len(found), 'price')} {rose}." if found else f"No price{asked.of_material} {rose}.",
        link("/analytics/prices", asked.period),
        facts=[("Prices that rose", words.number(len(found))), ("Extra cost", extra)],
        columns=("Material", "Name", "Supplier", "Order", "#Before", "#Now", "#Increase", "#Extra cost"),
        rows=[
            (
                each.material_code,
                each.material_name,
                each.supplier_name,
                each.number,
                words.price(each.last_order.unit_price),
                words.price(each.unit_price),
                words.percent(each.increase_percent),
                words.rupees(each.extra_cost),
            )
            for each in found
        ],
        sentences=[sentence for each in found[:3] for sentence in _increase_sentences(each)],
    )


def _increase_sentences(each: PriceIncrease) -> list[str]:
    before, now = words.price(each.last_order.unit_price), words.price(each.unit_price)
    more = words.percent(each.increase_percent)
    return [
        f"{each.material_code} from {each.supplier_name} went from {before} to {now}, which is {more} more.",
        f"On {each.number}, the increase for {each.material_code} costs {words.rupees(each.extra_cost)} extra.",
    ]


# Orders and approvals


def find_late_orders(session: Session, user: CurrentUser, asked: Asked) -> Found:
    found = _orders(session, user, asked, OrderFilter(late=True, sort="expected_date"))
    return Found(
        f"{count_are(len(found), 'order')} late." if found else "No such order is late.",
        link("/procurement/orders", late="true"),
        facts=[("Late orders", words.number(len(found)))],
        columns=("Order", "Supplier", "Materials", "Expected", "#Late by"),
        rows=[
            (
                each.number,
                each.supplier_name,
                ", ".join(each.materials),
                words.day(each.expected_date),
                _late_by(each),
            )
            for each in found
        ],
        sentences=[_order_sentence(each) for each in found[:RECORDS_TOLD]],
    )


def find_open_orders(session: Session, user: CurrentUser, asked: Asked) -> Found:
    found = _orders(session, user, asked, OrderFilter(status="open", sort="expected_date"))
    late = sum(each.is_late for each in found)
    return Found(
        f"{count_are(len(found), 'order')} still open. Late: {words.number(late)}."
        if found
        else "No such order is open.",
        link("/procurement/orders", status="open"),
        facts=[("Open orders", words.number(len(found))), ("Late", words.number(late))],
        columns=("Order", "Supplier", "Materials", "Expected", "Late"),
        rows=[
            (
                each.number,
                each.supplier_name,
                ", ".join(each.materials),
                words.day(each.expected_date),
                "yes" if each.is_late else "no",
            )
            for each in found
        ],
        sentences=[_order_sentence(each) for each in found[:RECORDS_TOLD]],
    )


def _orders(session: Session, user: CurrentUser, asked: Asked, filters: OrderFilter) -> list[OrderSummary]:
    codes = None if asked.materials is None else {each.material_code for each in asked.materials}
    return [
        each
        for each in purchase_orders.list_orders(session, user, EVERYTHING, filters).items
        if asked.has_supplier(each.supplier_id) and (codes is None or codes & set(each.materials))
    ]


def _order_sentence(each: OrderSummary) -> str:
    order = f"{each.number} from {each.supplier_name}, with {', '.join(each.materials)},"
    if each.is_late:
        return f"{order} is {_late_by(each)} late. It was expected on {words.day(each.expected_date)}."
    return f"{order} is expected on {words.day(each.expected_date)}."


def _late_by(each: OrderSummary) -> str:
    return words.count((company_today() - each.expected_date).days, "day")


def find_approvals(session: Session, user: CurrentUser, _asked: Asked) -> Found:
    waiting = RequisitionFilter(waiting_for_me=True, sort="created_at")
    found = requisitions.list_requisitions(session, user, EVERYTHING, waiting).items
    return Found(
        f"{words.count(len(found), 'requisition')} {'waits' if len(found) == 1 else 'wait'} for your approval."
        if found
        else "Nothing waits for your approval.",
        "/procurement/approvals",
        facts=[("Waiting for you", words.number(len(found)))],
        columns=("Requisition", "Reason", "Requested by", "#Value"),
        rows=[
            (each.number, each.justification, each.requested_by_name, worth(each.total_value))
            for each in found
        ],
        sentences=[_approval_sentence(each) for each in found[:RECORDS_TOLD]],
    )


def _approval_sentence(each: RequisitionSummary) -> str:
    value = f" for {worth(each.total_value)}" if each.total_value is not None else ""
    return f"{each.requested_by_name} asks{value} with {each.number}, for {', '.join(each.materials)}."


# Suppliers. The order of the rows is the answer, so it is worked out here.


def rank_suppliers(part: str, tell: Callable[[SupplierScore], str]) -> Callable[..., Found]:
    """part: score, delivery or quality. tell: what one supplier did, without its name."""

    def find(session: Session, _user: CurrentUser, asked: Asked) -> Found:
        report = supplier_scores.list_scores(session, asked.period)
        found = [each for each in report.suppliers if asked.has_supplier(each.supplier_id)]
        # With one or two orders, luck would decide who is best.
        ranked = [
            each
            for each in found
            if getattr(each, part) is not None and each.orders_due >= ORDERS_NEEDED
        ]
        ranked.sort(key=lambda each: (-getattr(each, part), -each.orders_due, each.supplier_name.lower()))
        return Found(
            _first_and_last(ranked, part, tell) if ranked else _too_few(found),
            link("/analytics/suppliers", asked.period),
            facts=[("Suppliers with enough orders", words.number(len(ranked)))],
            columns=("Supplier", "#Score", "#On time", "#Quality", "#Cost", "#Reliability", "#Orders due"),
            rows=[_supplier_row(each) for each in [*ranked, *(each for each in found if each not in ranked)]],
            sentences=_other_parts(ranked[0], tell) if len(ranked) == 1 else _ranking(ranked, part, tell),
        )

    return find


def _supplier_row(each: SupplierScore) -> tuple[str, ...]:
    return (
        each.supplier_name,
        "too few orders" if each.score is None else words.number(each.score),
        words.percent(each.delivery),
        words.percent(each.quality),
        words.percent(each.cost),
        words.percent(each.reliability),
        words.number(each.orders_due),
    )


def _too_few(found: Sequence[SupplierScore]) -> str:
    if len(found) == 1:
        name, due = found[0].supplier_name, words.count(found[0].orders_due, "order")
        return f"{name} had only {due} due in this time. It takes {ORDERS_NEEDED} to judge a supplier."
    return f"No supplier had {ORDERS_NEEDED} orders due in this time, which it takes to judge one."


def _first_and_last(ranked: Sequence[SupplierScore], part: str, tell: Callable[..., str]) -> str:
    best, last = ranked[0], ranked[-1]
    if len(ranked) == 1:
        return f"{best.supplier_name} {tell(best)}."
    equal = sum(getattr(each, part) == getattr(best, part) for each in ranked)
    if equal == len(ranked):
        return f"All {words.number(equal)} suppliers are equal. {best.supplier_name} {tell(best)}."
    first = f"Best: {best.supplier_name} {tell(best)}"
    if equal > 1:
        first += f", and {words.count(equal - 1, 'other')} did equally well"
    text = f"{first}. Last: {last.supplier_name} {tell(last)}"
    equal = sum(getattr(each, part) == getattr(last, part) for each in ranked)
    return f"{text}, and {words.count(equal - 1, 'other')} did no better." if equal > 1 else f"{text}."


def _ranking(ranked: Sequence[SupplierScore], part: str, tell: Callable[..., str]) -> list[str]:
    """Those that follow the best and those before the last, each with its place. Equals share one."""
    values = [getattr(each, part) for each in ranked]
    between = ranked[1:-1]
    shown = between if len(between) <= RECORDS_TOLD else [*between[:3], *between[-3:]]
    sentences = []
    for each in shown:
        value = getattr(each, part)
        place = f"{1 + sum(other > value for other in values)} of {len(ranked)}"
        has = "shares" if values.count(value) > 1 else "has"
        sentences.append(f"{each.supplier_name} {has} place {place}: it {tell(each)}.")
    return sentences


def _other_parts(each: SupplierScore, told: Callable[..., str]) -> list[str]:
    """What the answer does not say yet about this supplier."""
    parts = [tell for tell in (score_words, delivery_words, quality_words) if tell is not told]
    sentences = [f"{each.supplier_name} {tell(each)}." for tell in parts]
    if each.reliability is not None:
        share = words.percent(each.reliability)
        sentences.append(f"{each.supplier_name} has delivered {share} of what was ordered, by value.")
    if each.cost is not None:
        sentences.append(f"{each.supplier_name} scores {words.number(each.cost)} out of 100 for cost.")
    return sentences


def score_words(each: SupplierScore) -> str:
    return f"has a score of {words.number(each.score)} out of 100"


def delivery_words(each: SupplierScore) -> str:
    on_time, due = words.number(each.orders_on_time), words.count(each.orders_due, "order")
    return f"delivered {on_time} of {due} on time ({words.percent(each.delivery)})"


def quality_words(each: SupplierScore) -> str:
    if each.quality is None:
        return "delivered nothing that was inspected"
    return f"had {words.percent(each.quality)} of the inspected goods accepted"
