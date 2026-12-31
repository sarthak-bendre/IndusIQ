"""The score and the exported files, with numbers that can be checked by hand."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.csv_file import BYTE_ORDER_MARK, to_csv
from app.core.dates import first_of_month, months_between
from app.schemas.analytics import ScoreWeights
from app.services.supplier_scores import Facts, percent, score_of

WEIGHTS = ScoreWeights(delivery=35, quality=30, cost=20, reliability=15)


def facts(**changes):
    """4 of 5 orders in time, 98% accepted, 5% above the standard cost, everything delivered."""
    values = {
        "orders_due": 5,
        "orders_on_time": 4,
        "ordered_value": 1000,
        "arrived_value": 1000,
        "lines_inspected": 5,
        "inspected_value": 1000,
        "accepted_value": 980,
        "standard_value": 950,
        "compared_spend": 1000,
        **changes,
    }
    counts = ("orders_due", "orders_on_time", "lines_inspected")
    return Facts(**{name: value if name in counts else Decimal(value) for name, value in values.items()})


def test_the_score_is_the_weighted_sum_of_its_parts():
    assert facts().parts() == {
        "delivery": Decimal(80),
        "quality": Decimal(98),
        "cost": Decimal(95),
        "reliability": Decimal(100),
    }
    # 0.35 x 80 + 0.30 x 98 + 0.20 x 95 + 0.15 x 100 = 28 + 29.4 + 19 + 15
    assert score_of(facts(), WEIGHTS) == Decimal("91.4")


def test_other_weights_give_another_score():
    only_quality = ScoreWeights(delivery=0, quality=100, cost=0, reliability=0)
    assert score_of(facts(), only_quality) == 98


def test_a_part_that_nothing_is_known_about_is_left_out():
    without_cost = facts(standard_value=0, compared_spend=0)
    assert without_cost.parts()["cost"] is None
    # (28 + 29.4 + 15) / 0.80
    assert score_of(without_cost, WEIGHTS) == Decimal("90.5")


def test_a_supplier_that_never_delivered_scores_nothing():
    never = Facts(orders_due=3, ordered_value=Decimal(500))
    assert never.parts() == {"delivery": 0, "quality": None, "cost": None, "reliability": 0}
    assert score_of(never, WEIGHTS) == 0
    # Only parts that are unknown count, so there is nothing to divide by.
    assert score_of(never, ScoreWeights(delivery=0, quality=60, cost=40, reliability=0)) is None


@pytest.mark.parametrize(("orders_due", "has_score"), [(0, False), (2, False), (3, True)])
def test_few_orders_give_no_score(orders_due, has_score):
    few = facts(orders_due=orders_due, orders_on_time=orders_due)
    assert (score_of(few, WEIGHTS) is not None) == has_score


@pytest.mark.parametrize(
    ("part", "whole", "expected"),
    [(1, 3, "33.3"), (2, 3, "66.7"), (1, 16, "6.3"), (110, 100, "100"), (0, 5, "0"), (5, 0, None)],
)
def test_percent(part, whole, expected):
    assert percent(part, whole) == (expected and Decimal(expected))


def test_months():
    assert first_of_month(date(2026, 12, 30), -5) == date(2026, 7, 1)
    assert first_of_month(date(2026, 12, 30), 1) == date(2027, 1, 1)
    assert first_of_month(date(2027, 1, 31), -1) == date(2026, 12, 1)
    assert months_between(date(2026, 11, 30), date(2027, 1, 1)) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_an_exported_file_opens_in_excel_and_runs_nothing():
    rows = [("=1+1", Decimal("180.5000"), date(2026, 12, 30), None), ("कळस, Pune", Decimal(-5), 3, "a")]
    file = to_csv(("Name", "Price", "Day", "Note"), rows)
    assert file.startswith(BYTE_ORDER_MARK)
    assert file[1:].splitlines() == [
        "Name,Price,Day,Note",
        "'=1+1,180.5,2026-12-30,",  # Without the quote, Excel would show 2.
        '"कळस, Pune",-5,3,a',
    ]
