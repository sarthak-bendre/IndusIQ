"""The calculations, with numbers that can be checked by hand."""

from datetime import date
from decimal import Decimal

import pytest

from app.repositories.production_plans import Demand
from app.repositories.purchase_orders import Incoming
from app.services.shortages import Supply, gross_quantity, net_shortage, positions

JANUARY, FEBRUARY, MARCH = date(2027, 1, 10), date(2027, 2, 10), date(2027, 3, 10)


@pytest.mark.parametrize(
    ("per_unit", "scrap", "planned", "unit", "expected"),
    [
        ("2", "0", 100, "pcs", "200"),  # The example in the blueprint.
        ("2", "5", 100, "pcs", "210"),
        ("1", "2.5", 10, "pcs", "11"),  # 10.25, and nobody can buy a quarter of a casing.
        ("4", "0.01", 100, "set", "401"),
        ("0.15", "0", 7, "kg", "1.050"),
        ("0.333", "1", 1, "l", "0.337"),  # 0.33633
    ],
)
def test_what_a_plan_needs(per_unit, scrap, planned, unit, expected):
    assert gross_quantity(Decimal(per_unit), Decimal(scrap), planned, unit) == Decimal(expected)


@pytest.mark.parametrize(
    ("usable", "incoming", "safety_stock", "expected"),
    [
        (120, 0, 0, 80),  # The gate.
        (120, 0, 30, 110),
        (120, 50, 0, 30),
        (120, 80, 0, 0),
        (120, 80, 30, 30),
        (500, 0, 30, 0),
    ],
)
def test_the_shortage_of_200(usable, incoming, safety_stock, expected):
    assert net_shortage(*map(Decimal, (200, usable, incoming, safety_stock))) == expected


def supply(on_hand, demand, incoming=()):
    return Supply(
        on_hand=Decimal(on_hand),
        demand=[
            Demand(number, day, 1, Decimal(needed), Decimal(reserved))
            for number, (day, needed, reserved) in enumerate(demand)
        ],
        incoming=[Incoming(1, 1, day, Decimal(quantity)) for day, quantity in incoming],
    )


def missing(*args, **kwargs):
    return [(position.day, position.missing) for position in positions(supply(*args, **kwargs))]


def test_two_plans_do_not_count_the_same_stock():
    assert missing(120, [(JANUARY, 100, 0), (FEBRUARY, 100, 0)]) == [(JANUARY, -20), (FEBRUARY, 80)]


def test_stock_reserved_for_a_later_plan_is_not_usable_now():
    assert missing(100, [(JANUARY, 100, 0), (FEBRUARY, 100, 100)]) == [(JANUARY, 100), (FEBRUARY, 100)]


def test_a_delivery_helps_only_the_plans_that_start_after_it():
    plans = [(JANUARY, 100, 0), (FEBRUARY, 50, 0), (MARCH, 10, 0)]
    assert missing(0, plans, [(FEBRUARY, 300)]) == [(JANUARY, 100), (FEBRUARY, 150), (MARCH, -140)]


def test_plans_that_start_together_are_one_position():
    assert missing(30, [(JANUARY, 20, 0), (JANUARY, 25, 0)]) == [(JANUARY, 15)]
