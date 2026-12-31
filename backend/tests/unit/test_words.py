from datetime import date
from decimal import Decimal

import pytest

from app.core import words


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ("0", "0"),
        ("999", "999"),
        ("1000", "1,000"),
        ("123456", "1,23,456"),
        ("1234567.50", "12,34,567.5"),
        ("100000000", "10,00,00,000"),
        ("-123456", "-1,23,456"),
        ("0.250", "0.25"),
    ],
)
def test_numbers_are_grouped_as_in_india(value, text):
    assert words.number(Decimal(value)) == text


def test_money():
    assert words.rupees(Decimal("918910.49")) == "₹9,18,910"
    assert words.rupees(Decimal("-1500.50")) == "-₹1,501"
    assert words.price(Decimal("2450.0000")) == "₹2,450"
    assert words.price(Decimal("180.50")) == "₹180.50"
    assert words.price(Decimal("0.1234")) == "₹0.1234"


def test_quantities_percentages_days_and_counts():
    assert words.quantity(Decimal("12.200"), "kg") == "12.2 kg"
    assert (words.percent(Decimal("33.3")), words.percent(None)) == ("33.3%", "")
    assert words.day(date(2026, 9, 5)) == "5 Sep 2026"
    assert (words.count(1, "order"), words.count(0, "order")) == ("1 order", "0 orders")
    assert words.count(1200, "delivery", "deliveries") == "1,200 deliveries"
