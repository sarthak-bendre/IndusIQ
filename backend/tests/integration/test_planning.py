"""Reorder suggestions, slow and excess stock, and prices that rose."""

import csv
from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest

from app.core.dates import company_today
from app.db.types import utc_now
from app.models import PurchaseOrder
from tests.integration.conftest import ORDERS, REQUISITIONS, all_items, ok, refusal, send

pytestmark = pytest.mark.integration

ANALYTICS = "/api/analytics"
# 1,800 in the last 90 days is 20 a day. What was used before that does not count.
REGULAR_USE = (("receipt", "2130", 200), ("issue", "-200", 120), ("issue", "-1000", 60), ("issue", "-800", 10))


def advice_for(browser, material_id):
    return ok(browser.get(f"{ANALYTICS}/reorder/{material_id}"))


def due(browser):
    return {each["material_id"]: each for each in all_items(browser, f"{ANALYTICS}/reorder")}


def idle(browser, **params):
    return {each["material_id"]: each for each in all_items(browser, f"{ANALYTICS}/excess-stock", **params)}


def read_csv(response):
    assert response.status_code == 200, response.text
    return list(csv.DictReader(StringIO(response.text.removeprefix("\ufeff"))))


def day(days_ago):
    return str(company_today() - timedelta(days=days_ago))


@pytest.fixture
def regular(past_stock, offer, new_supplier):
    """The gate: 20 a day, 5 days of delivery, 30 safety stock, and 130 left."""
    material_id = past_stock(*REGULAR_USE, safety_stock="30")
    supplier_id = new_supplier()
    offer(supplier_id, material_id)
    return material_id, supplier_id


@pytest.fixture
def with_settings(admin):
    """Change settings for one test."""
    before = ok(admin.get("/api/settings"))
    yield lambda **changes: ok(admin.put("/api/settings", json={**before, **changes}))
    ok(admin.put("/api/settings", json=before))


# When to reorder, and how much


def test_the_gate_130_left_is_time_to_reorder(regular, officer, act, new_warehouse):
    material_id, supplier_id = regular
    found = due(officer)[material_id]
    assert found["used_quantity"] == "1800" and found["daily_use"] == "20"
    assert (found["lead_time_days"], found["safety_stock"]) == (5, "30")
    assert (found["reorder_point"], found["projected_quantity"]) == ("130", "130")
    assert (found["suggested_quantity"], found["supplier_id"]) == ("600", supplier_id)
    assert (found["days_left"], found["is_manual"]) == (6, False)

    ok(act("receipts", material_id, warehouse_id=new_warehouse(), quantity="1"))
    assert material_id not in due(officer)
    assert not advice_for(officer, material_id)["is_due"]


def test_a_request_and_then_an_order_lower_the_suggestion(
    regular, officer, approve, order_data, receive, store, inspect
):
    material_id, supplier_id = regular
    items = [{"material_id": material_id, "quantity": "200", "preferred_supplier_id": supplier_id}]
    requisition = ok(officer.post(REQUISITIONS, json={"justification": "Reorder", "items": items}))
    found = advice_for(officer, material_id)
    assert (found["requested_quantity"], found["suggested_quantity"]) == ("200", "400")
    assert found["is_due"] and found["projected_quantity"] == "130"

    data = order_data(approve(requisition), supplier_id=supplier_id)
    order = send(officer, ok(officer.post(ORDERS, json=data)))
    found = advice_for(officer, material_id)
    assert (found["requested_quantity"], found["incoming_quantity"]) == ("0", "200")
    assert (found["projected_quantity"], found["is_due"]) == ("330", False)
    # Goods count once, whether they are on the way or in stock.
    ok(inspect(ok(receive(order, "200")), "200"))
    found = advice_for(officer, material_id)
    assert (found["on_hand_quantity"], found["incoming_quantity"]) == ("330", "0")


def test_the_supplier_of_the_last_order_comes_first_then_the_cheapest(
    past_stock, offer, new_supplier, officer, approve, order_data
):
    material_id = past_stock(*REGULAR_USE, safety_stock="30")
    dear, cheap = new_supplier(), new_supplier()
    offer(dear, material_id, unit_price="120", lead_time_days=8)
    offer(cheap, material_id, unit_price="100", lead_time_days=5)
    assert advice_for(officer, material_id)["supplier_id"] == cheap

    items = [{"material_id": material_id, "quantity": "50", "preferred_supplier_id": dear}]
    requisition = approve(ok(officer.post(REQUISITIONS, json={"justification": "Test", "items": items})))
    draft = ok(officer.post(ORDERS, json=order_data(requisition, supplier_id=dear)))
    assert advice_for(officer, material_id)["supplier_id"] == cheap
    order = send(officer, draft)
    found = advice_for(officer, material_id)
    assert (found["supplier_id"], found["reorder_point"]) == (dear, "190")  # 20 x 8 + 30.

    ok(officer.post(f"{ORDERS}/{order['po_id']}/cancel", json={"reason": "Not needed"}))
    assert advice_for(officer, material_id)["supplier_id"] == cheap
    ok(officer.post(f"/api/suppliers/{cheap}/deactivate"))
    assert advice_for(officer, material_id)["supplier_id"] == dear
    ok(officer.post(f"/api/suppliers/{dear}/deactivate"))
    found = advice_for(officer, material_id)
    assert (found["supplier_name"], found["lead_time_days"], found["reorder_point"]) == (None, None, "30")


def test_the_periods_come_from_the_settings(regular, officer, with_settings):
    material_id, _ = regular
    with_settings(order_days=10)
    assert advice_for(officer, material_id)["suggested_quantity"] == "200"
    with_settings(usage_days=30)  # Only the 800 of ten days ago: 26.67 a day.
    found = advice_for(officer, material_id)
    assert (found["days_counted"], found["used_quantity"], found["reorder_point"]) == (30, "800", "164")


def test_prices_only_for_those_who_may_see_them(regular, planner, officer):
    material_id, _ = regular
    assert (due(officer)[material_id]["unit_price"], due(officer)[material_id]["value"]) == ("100", "60000")
    for found in (due(planner)[material_id], advice_for(planner, material_id)):
        assert found["suggested_quantity"] == "600" and found["supplier_name"]
        assert found["unit_price"] is None and found["value"] is None
    code = due(officer)[material_id]["material_code"]
    for browser, price in ((officer, "100"), (planner, "")):
        response = browser.get(f"{ANALYTICS}/reorder/export")
        line = next(line for line in read_csv(response) if line["Material"] == code)
        assert (line["Reorder point"], line["Suggested"], line["Price"]) == ("130", "600", price)
    assert refusal(planner.get(f"{ANALYTICS}/reorder/999999")) == (404, "not_found")


def test_the_first_to_run_out_comes_first(regular, past_stock, officer):
    empty = past_stock(("receipt", "10", 60), ("issue", "-10", 20), safety_stock="5")
    unused = past_stock(("receipt", "1", 60), safety_stock="5")
    order = list(due(officer))
    assert order.index(empty) < order.index(regular[0]) < order.index(unused)


# Slow and excess


def test_slow_is_not_the_same_as_too_much(past_stock, officer):
    spare = past_stock(("receipt", "3", 300), ("issue", "-1", 200), safety_stock="2", standard_cost="4000")
    heap = past_stock(("receipt", "5900", 100), ("issue", "-900", 5), safety_stock="100", standard_cost="2")
    dead = past_stock(("receipt", "40", 100), standard_cost="50")
    healthy = past_stock(*REGULAR_USE)
    new = past_stock(("receipt", "500", 3))
    # Sold out long ago. What came again after that is not lying there for long yet.
    again = past_stock(("receipt", "30", 300), ("issue", "-30", 200), ("receipt", "30", 10))

    found = idle(officer)
    assert healthy not in found and new not in found
    assert (found[again]["is_slow"], found[again]["excess_quantity"]) == (False, "30")
    shown = {
        material_id: tuple(found[material_id][name] for name in ("is_slow", "excess_quantity", "last_used_on"))
        for material_id in (spare, heap, dead)
    }
    assert shown == {
        spare: (True, "0", day(200)),
        heap: (False, "3100", day(5)),  # 5,000 - 100 - 180 days x 10.
        dead: (True, "40", None),
    }
    assert (found[heap]["kept_quantity"], found[heap]["excess_value"]) == ("1900", "6200")
    assert (found[spare]["stock_value"], found[dead]["oldest_on"]) == ("8000", day(100))

    slow, excess = idle(officer, show="slow"), idle(officer, show="excess")
    assert spare in slow and heap not in slow and dead in slow
    assert spare not in excess and heap in excess and dead in excess
    code = found[heap]["material_code"]
    assert list(idle(officer, search=code.lower())) == [heap]


def test_the_totals_cover_everything_whatever_is_listed(past_stock, finance):
    past_stock(("receipt", "40", 100), standard_cost="50")
    everything = all_items(finance, f"{ANALYTICS}/excess-stock")
    report = ok(finance.get(f"{ANALYTICS}/excess-stock", params={"show": "slow", "page_size": 1}))
    slow = [each for each in everything if each["is_slow"]]
    assert (report["total"], report["slow_count"]) == (len(slow), len(slow))
    assert Decimal(report["slow_value"]) == sum(Decimal(each["stock_value"]) for each in slow)
    assert Decimal(report["excess_value"]) == sum(Decimal(each["excess_value"]) for each in everything)
    assert [group["from_days"] for group in report["by_age"]] == [0, 31, 91, 181]
    total = sum(Decimal(group["value"]) for group in report["by_age"])
    assert abs(total - Decimal(ok(finance.get(f"{ANALYTICS}/dashboard"))["stock_value"])) < Decimal("0.01")


def test_the_oldest_goods_are_used_first(past_stock, act, new_warehouse, officer, db):
    steps = (("receipt", "100", 200), ("receipt", "100", 150), ("issue", "-120", 120))
    material_id = past_stock(*steps, ("receipt", "50", 100))
    # Of the first 100 nothing is left. 80 are from the second delivery, 50 from the third.
    assert idle(officer)[material_id]["oldest_on"] == day(150)

    warehouse_id = ok(officer.get(f"/api/materials/{material_id}/stock"))["warehouses"][0]["warehouse_id"]
    move = {"from_warehouse_id": warehouse_id, "to_warehouse_id": new_warehouse()}
    ok(act("transfers", material_id, quantity="130", **move))
    assert idle(officer)[material_id]["oldest_on"] == day(150)


def test_who_sees_slow_stock_and_who_sees_its_value(past_stock, as_role):
    material_id = past_stock(("receipt", "40", 100), standard_cost="50")
    for role, sees_value in (
        ("Store/Warehouse Executive", False),
        ("Production Planner", False),
        ("Management Viewer", True),
        ("Finance Manager", True),
    ):
        browser = as_role(role)
        report = ok(browser.get(f"{ANALYTICS}/excess-stock"))
        assert (report["excess_value"] is not None) is sees_value, role
        assert (report["by_age"] is not None) is sees_value
        found = idle(browser)[material_id]
        assert (found["excess_quantity"], found["excess_value"]) == ("40", "2000" if sees_value else None)
        response = browser.get(f"{ANALYTICS}/excess-stock/export", params={"search": found["material_code"]})
        (line,) = read_csv(response)
        assert (line["Excess"], line["Excess value"]) == ("40", "2000" if sees_value else "")


# Prices


@pytest.fixture
def order_at(officer, approve, order_data, db):
    """Order a material at a price, so many days ago."""

    def run(material_id, supplier_id, price, days_ago=0, quantity="10"):
        item = {"material_id": material_id, "quantity": quantity, "estimated_unit_price": price}
        data = {"justification": "Test", "items": [{**item, "preferred_supplier_id": supplier_id}]}
        requisition = approve(ok(officer.post(REQUISITIONS, json=data)))
        order = send(officer, ok(officer.post(ORDERS, json=order_data(requisition, supplier_id=supplier_id))))
        with db() as session:
            session.get(PurchaseOrder, order["po_id"]).sent_at = utc_now() - timedelta(days=days_ago)
            session.commit()
        return order

    return run


def increases(browser, **params):
    return {each["po_id"]: each for each in all_items(browser, f"{ANALYTICS}/price-increases", **params)}


def test_the_gate_from_2000_to_2450_is_22_5_percent(new_material, new_supplier, order_at, officer, manager):
    material_id = new_material(material_name="Mechanical seal")["material_id"]
    first, second = new_supplier(), new_supplier()
    before = order_at(material_id, first, "2000", days_ago=40)
    after = order_at(material_id, second, "2450", days_ago=5, quantity="30")
    slightly = order_at(material_id, second, "2690", days_ago=1)

    found = increases(manager)
    assert before["po_id"] not in found
    assert slightly["po_id"] not in found  # 9.8% more than 2,450, and the limit is 10.
    increase = found[after["po_id"]]
    assert (increase["unit_price"], increase["increase_percent"]) == ("2450", "22.5")
    assert increase["extra_cost"] == "13500"  # 30 x 450.
    last = increase["last_order"]
    assert (last["number"], last["unit_price"]) == (before["number"], "2000")

    long_ago = {"from": day(60), "to": day(20)}
    assert after["po_id"] not in increases(manager, **long_ago)
    lines = read_csv(officer.get(f"{ANALYTICS}/price-increases/export"))
    line = next(line for line in lines if line["Order"] == after["number"])
    assert (line["Price"], line["Last price"], line["Increase %"]) == ("2450", "2000", "22.5")


def test_a_cancelled_order_sets_no_price(new_material, supplier_id, order_at, officer, manager):
    material_id = new_material()["material_id"]
    order_at(material_id, supplier_id, "100", days_ago=9)
    cancelled = order_at(material_id, supplier_id, "200", days_ago=6)
    after = order_at(material_id, supplier_id, "150", days_ago=3)
    assert cancelled["po_id"] in increases(manager)
    assert after["po_id"] not in increases(manager)
    ok(officer.post(f"{ORDERS}/{cancelled['po_id']}/cancel", json={"reason": "Too expensive"}))
    found = increases(manager)
    assert cancelled["po_id"] not in found
    assert found[after["po_id"]]["increase_percent"] == "50"


def test_the_limit_comes_from_the_settings(new_material, supplier_id, order_at, manager, with_settings):
    material_id = new_material()["material_id"]
    order_at(material_id, supplier_id, "100", days_ago=2)
    order = order_at(material_id, supplier_id, "106")
    assert order["po_id"] not in increases(manager)
    with_settings(price_increase_percent="6")
    assert order["po_id"] in increases(manager)


def test_whoever_approves_sees_the_last_price(
    new_material, supplier_id, order_at, officer, manager, finance, planner, approve
):
    material_id, other_id = new_material()["material_id"], new_material()["material_id"]
    last = order_at(material_id, supplier_id, "2000", days_ago=30)
    items = [
        {"material_id": material_id, "quantity": "5", "estimated_unit_price": "2450"},
        {"material_id": other_id, "quantity": "5", "estimated_unit_price": "90"},
    ]
    requisition = ok(officer.post(REQUISITIONS, json={"justification": "Test", "items": items}))
    path = f"{REQUISITIONS}/{requisition['requisition_id']}"
    submitted = ok(officer.post(f"{path}/submit", json={"version": requisition["version"]}))
    risen, first_time = ok(manager.get(path))["items"]
    assert (risen["price_increase_percent"], risen["is_price_increase"]) == ("22.5", True)
    assert (risen["last_order"]["po_id"], risen["last_order"]["unit_price"]) == (last["po_id"], "2000")
    assert (first_time["last_order"], first_time["is_price_increase"]) == (None, False)
    hidden = ok(planner.get(path))["items"][0]
    assert (hidden["last_order"], hidden["price_increase_percent"]) == (None, None)

    # A later order does not change what the approver was shown.
    order_at(material_id, supplier_id, "3000")
    current = ok(manager.post(f"{path}/approve", json={"version": submitted["version"]}))
    assert current["items"][0]["price_increase_percent"] == "22.5"


def test_who_may_see_price_increases(as_role):
    for role, status in (
        ("Procurement Officer", 200),
        ("Finance Manager", 200),
        ("Management Viewer", 403),
        ("Production Planner", 403),
        ("Store/Warehouse Executive", 403),
    ):
        for path in ("price-increases", "price-increases/export"):
            assert as_role(role).get(f"{ANALYTICS}/{path}").status_code == status, role


@pytest.mark.parametrize(
    "change", [{"usage_days": 6}, {"order_days": 0}, {"slow_days": 5000}, {"price_increase_percent": "0"}]
)
def test_the_new_settings_are_checked(admin, change):
    before = ok(admin.get("/api/settings"))
    assert (before["usage_days"], before["price_increase_percent"]) == (90, "10")
    response = admin.put("/api/settings", json={**before, **change})
    assert response.status_code == 422 and list(response.json()["error"]["fields"]) == list(change)
