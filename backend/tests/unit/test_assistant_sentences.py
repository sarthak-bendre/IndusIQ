"""The ranking of suppliers. Its order is the answer, so equals must not look better or worse."""

from decimal import Decimal
from types import SimpleNamespace

from app.services.assistant_purchasing import _first_and_last, _other_parts, _ranking, delivery_words


def supplier(name, on_time, due=4):
    percent = Decimal(100 * on_time) / due
    return SimpleNamespace(
        supplier_name=name,
        orders_on_time=on_time,
        orders_due=due,
        delivery=percent,
        score=Decimal(80),
        quality=None,
        reliability=Decimal(90),
        cost=Decimal(70),
    )


SAHYADRI, KONKAN, GODAVARI, TORNA = (
    supplier("Sahyadri Bearings", 4),
    supplier("Konkan Parts", 4),
    supplier("Godavari Castings", 2),
    supplier("Torna Traders", 1),
)


def told(*suppliers):
    return _first_and_last(suppliers, "delivery", delivery_words)


def test_the_best_and_the_last():
    assert told(SAHYADRI, GODAVARI) == (
        "Best: Sahyadri Bearings delivered 4 of 4 orders on time (100%). "
        "Last: Godavari Castings delivered 2 of 4 orders on time (50%)."
    )


def test_equals_are_said_to_be_equal():
    assert "and 1 other did equally well. Last: Torna" in told(SAHYADRI, KONKAN, GODAVARI, TORNA)
    assert told(SAHYADRI, TORNA, TORNA).endswith("(25%), and 1 other did no better.")
    assert told(SAHYADRI, KONKAN).startswith("All 2 suppliers are equal.")


def test_equals_share_a_place():
    ranked = [SAHYADRI, KONKAN, GODAVARI, TORNA]
    assert _ranking(ranked, "delivery", delivery_words) == [
        "Konkan Parts shares place 1 of 4: it delivered 4 of 4 orders on time (100%).",
        "Godavari Castings has place 3 of 4: it delivered 2 of 4 orders on time (50%).",
    ]


def test_one_supplier_gets_what_was_not_said_yet():
    sentences = _other_parts(TORNA, delivery_words)
    assert len(sentences) == 4 and all(each.startswith("Torna Traders ") for each in sentences)
    assert not any("on time" in each for each in sentences)
