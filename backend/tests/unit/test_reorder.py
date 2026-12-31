"""When to reorder, what lies still and what became more expensive, with numbers to check by hand."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Material, Supplier, SupplierMaterial
from app.services.price_changes import increase_percent
from app.services.reorder import advise, order_quantity
from app.services.slow_stock import excess_quantity, is_slow, kept_quantity
from app.services.stock_facts import StockFacts, days_to_count

TODAY = date(2027, 1, 15)


def days_ago(days):
    return TODAY - timedelta(days=days)


def facts(on_hand="0", *, used="0", days=90, incoming="0", needed="0", first=400, last=None, **material):
    values = {"material_id": 1, "material_code": "BRG-6004", "material_name": "Bearing", "unit": "pcs"}
    values |= {"safety_stock": Decimal(0), "standard_cost": Decimal(10), "is_active": True}
    for name, value in material.items():
        values[name] = Decimal(value) if isinstance(value, str) and name != "unit" else value
    return StockFacts(
        material=Material(**values),
        on_hand=Decimal(on_hand),
        incoming=Decimal(incoming),
        needed=Decimal(needed),
        used=Decimal(used),
        days_counted=days,
        first_moved_on=None if first is None else days_ago(first),
        last_used_on=None if last is None else days_ago(last),
    )


def offer(lead_time=5, minimum="1", pack_size="1", price="12.50"):
    return SupplierMaterial(
        supplier_id=7,
        supplier=Supplier(name="Sahyadri Bearings"),
        lead_time_days=lead_time,
        min_order_quantity=Decimal(minimum),
        pack_size=Decimal(pack_size),
        unit_price=Decimal(price),
    )


def advice(stock, supplier=None, requested="0"):
    return advise(stock, supplier, Decimal(requested), order_days=30)


# When to reorder


@pytest.mark.parametrize(("on_hand", "is_due"), [("131", False), ("130", True), ("129", True)])
def test_20_a_day_for_5_days_and_30_safety_stock_give_130(on_hand, is_due):
    found = advice(facts(on_hand, used="1800", safety_stock="30"), offer(lead_time=5))
    assert (found.daily_use, found.reorder_point) == (20, 130)
    assert found.is_due is is_due


def test_what_comes_and_what_plans_need_count_too():
    stock = {"used": "1800", "safety_stock": "30"}
    assert not advice(facts("100", incoming="31", **stock), offer()).is_due
    assert advice(facts("100", incoming="30", **stock), offer()).is_due
    short = advice(facts("100", needed="150", **stock), offer())
    assert (short.projected_quantity, short.days_left) == (-50, 0)
    assert short.suggested_quantity == 780  # Up to 130 + 30 x 20.


def test_a_typed_in_level_replaces_the_calculation():
    found = advice(facts("200", used="1800", safety_stock="30", reorder_level="200"), offer())
    assert found.is_manual and found.is_due
    assert (found.reorder_point, found.suggested_quantity) == (200, 600)


def test_without_a_supplier_only_the_safety_stock_protects():
    found = advice(facts("30", used="1800", safety_stock="30"))
    assert (found.lead_time_days, found.reorder_point, found.suggested_quantity) == (None, 30, 600)
    assert found.supplier_name is None and found.value is None


@pytest.mark.parametrize(
    ("on_hand", "safety_stock", "needed", "suggested"),
    [
        ("2", "2", "0", None),  # A spare part that is there for an emergency, and complete.
        ("1", "2", "0", 1),
        ("0", "0", "0", None),
        ("5", "0", "8", 3),
    ],
)
def test_a_material_without_any_use(on_hand, safety_stock, needed, suggested):
    found = advice(facts(on_hand, needed=needed, safety_stock=safety_stock), offer())
    assert found.is_due is (suggested is not None)
    assert found.suggested_quantity == (suggested or 0)


def test_a_deactivated_material_is_never_reordered():
    found = advice(facts("0", used="1800", safety_stock="30", is_active=False), offer())
    assert not found.is_due and found.suggested_quantity == 0


# How much


@pytest.mark.parametrize(
    ("missing", "minimum", "pack_size", "expected"),
    [
        ("600", "1", "1", "600"),
        ("600", "100", "250", "750"),
        ("40", "100", "25", "100"),
        ("40", "100", "30", "120"),
        ("0.4", "0.5", "0.25", "0.5"),
        ("0", "100", "25", "0"),
        ("-5", "100", "25", "0"),
    ],
)
def test_an_order_has_full_packs_and_at_least_the_minimum(missing, minimum, pack_size, expected):
    assert order_quantity(Decimal(missing), Decimal(minimum), Decimal(pack_size)) == Decimal(expected)


def test_what_is_requested_already_is_not_suggested_again():
    stock = facts("130", used="1800", safety_stock="30")
    assert advice(stock, offer(minimum="100", pack_size="50"), requested="510").suggested_quantity == 100
    enough = advice(stock, offer(minimum="100", pack_size="50"), requested="600")
    assert enough.is_due and enough.suggested_quantity == 0


def test_pieces_are_rounded_up_and_weights_are_exact():
    pieces = advice(facts("0", used="100", safety_stock="3"), offer(lead_time=4))
    assert (pieces.reorder_point, pieces.target_quantity) == (8, 42)  # 4.44 + 3, and 33.33 more.
    weight = advice(facts("0", used="100", unit="kg"), offer(lead_time=4))
    assert weight.reorder_point == Decimal("4.445")


@pytest.mark.parametrize(("age", "days"), [(400, 90), (90, 90), (60, 60), (30, 30), (3, 30), (None, 90)])
def test_a_new_material_is_averaged_over_the_days_it_exists(age, days):
    assert days_to_count(None if age is None else days_ago(age), TODAY, 90) == days


def test_how_long_the_stock_lasts():
    assert advice(facts("130", used="1800"), offer()).days_left == 6
    assert advice(facts("130"), offer()).days_left is None


# Slow and excess


def test_a_spare_part_is_slow_but_not_too_much():
    spare = facts("2", last=300, safety_stock="2")
    assert is_slow(spare.last_used_on, days_ago(400), 90, TODAY)
    assert excess_quantity(spare, 180, TODAY) == 0


def test_excess_is_more_than_the_safety_stock_the_plans_and_180_days_need():
    stock = facts("5000", used="900", needed="200", last=5, safety_stock="100")
    assert kept_quantity(stock, 180) == 2100  # 100 + 200 + 180 x 10.
    assert excess_quantity(stock, 180, TODAY) == 2900
    assert not is_slow(stock.last_used_on, days_ago(400), 90, TODAY)


def test_a_typed_in_reorder_level_is_kept_on_purpose():
    assert kept_quantity(facts("900", safety_stock="100", reorder_level="500"), 180) == 500
    assert kept_quantity(facts("900", safety_stock="100", reorder_level="50"), 180) == 100


@pytest.mark.parametrize(
    ("arrived", "last", "slow"),
    [
        (400, 90, True),
        (400, 89, False),
        (90, None, True),
        (89, None, False),
        (5, 300, False),  # The last use was long ago, but these goods have just come.
    ],
)
def test_slow_means_in_stock_and_unused_for_90_days(arrived, last, slow):
    assert is_slow(last and days_ago(last), days_ago(arrived), 90, TODAY) is slow


def test_nothing_in_stock_is_not_too_much():
    assert excess_quantity(facts("0", last=300), 180, TODAY) == 0


def test_new_stock_is_not_judged_yet():
    assert excess_quantity(facts("500", first=29), 180, TODAY) == 0
    assert excess_quantity(facts("500", first=30), 180, TODAY) == 500


def test_of_a_deactivated_material_only_the_plans_keep_something():
    stock = facts("500", needed="40", used="900", safety_stock="100", is_active=False)
    assert excess_quantity(stock, 180, TODAY) == 460


# Prices


@pytest.mark.parametrize(
    ("last", "new", "percent"),
    [
        ("2000", "2450", "22.5"),  # The gate.
        ("2000", "2000", "0"),
        ("2000", "1900", "-5"),
        ("3", "3.3", "10"),
        ("7", "7.69", "9.9"),
    ],
)
def test_from_2000_to_2450_is_22_5_percent_more(last, new, percent):
    assert increase_percent(Decimal(new), Decimal(last)) == Decimal(percent)
