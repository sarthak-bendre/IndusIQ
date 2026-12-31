"""Alerts: who gets them, that none comes twice, and that they close when their reason is gone."""

from datetime import date, timedelta

import pytest

from app.db.types import utc_now
from app.models import Alert, AlertCheck, PurchaseOrder
from tests.integration.conftest import ORDERS, REQUISITIONS, all_items, ok, refusal, send, together

pytestmark = pytest.mark.integration

ALERTS = "/api/alerts"


def alerts_about(browser, kind, name, value):
    return [each for each in all_items(browser, ALERTS, kind=kind) if each["details"][name] == value]


def count(browser):
    return ok(browser.get(f"{ALERTS}/count"))


@pytest.fixture
def request_for(officer):
    """A requisition for so many pieces at 100 each, sent for approval."""

    def create(material_id, quantity="10"):
        items = [{"material_id": material_id, "quantity": quantity, "estimated_unit_price": "100"}]
        requisition = ok(officer.post(REQUISITIONS, json={"justification": "Test", "items": items}))
        path = f"{REQUISITIONS}/{requisition['requisition_id']}"
        return ok(officer.post(f"{path}/submit", json={"version": requisition["version"]}))

    return create


@pytest.fixture
def low(past_stock):
    """Of 50 safety stock, 20 are left."""
    return past_stock(("receipt", "20", 5), safety_stock="50")


@pytest.fixture
def plan_for(planner):
    """A confirmed plan that needs so many of a material."""

    def create(material_id, quantity):
        product = {"product_code": f"PMP-{material_id}", "product_name": "Krishna pump"}
        product_id = ok(planner.post("/api/products", json=product))["product_id"]
        bom = {
            "product_id": product_id,
            "effective_from": str(date.today()),
            "items": [{"material_id": material_id, "quantity_per_unit": "1", "scrap_percent": "0"}],
        }
        bom = ok(planner.post("/api/production/boms", json=bom))
        path = f"/api/production/boms/{bom['bom_id']}/activate"
        ok(planner.post(path, json={"revision": bom["revision"]}))
        start = date.today() + timedelta(days=20)
        plan = {"product_id": product_id, "planned_quantity": quantity}
        plan |= {"start_date": str(start), "due_date": str(start)}
        plan = ok(planner.post("/api/production/plans", json=plan))
        path = f"/api/production/plans/{plan['plan_id']}"
        return ok(planner.post(f"{path}/confirm", json={"version": plan["version"]}))

    return create


def test_a_material_to_reorder_is_reported_once_and_closes_when_requested(low, officer, planner, db):
    (alert,) = alerts_about(officer, "reorder", "material_id", low)
    assert alert["is_new"]
    assert (alert["details"]["projected"], alert["details"]["reorder_point"]) == ("20", "50")
    assert alert["details"]["suggested"] == "30"
    (again,) = alerts_about(planner, "reorder", "material_id", low)
    assert (again["alert_id"], again["raised_at"]) == (alert["alert_id"], alert["raised_at"])

    data = {"justification": "Test", "items": [{"material_id": low, "quantity": "10"}]}
    first = ok(officer.post(REQUISITIONS, json=data))
    (alert_after,) = alerts_about(officer, "reorder", "material_id", low)
    assert alert_after["alert_id"] == alert["alert_id"]
    assert alert_after["details"]["suggested"] == "20"

    change = {"justification": "Test", "items": [{"material_id": low, "quantity": "30"}]}
    path = f"{REQUISITIONS}/{first['requisition_id']}"
    more = ok(officer.put(path, json={**change, "version": first["version"]}))
    assert alerts_about(officer, "reorder", "material_id", low) == []
    with db() as session:
        assert session.get(Alert, alert["alert_id"]).closed_at is not None

    # If the reason comes back, that is news again.
    change["items"][0]["quantity"] = "5"
    ok(officer.put(path, json={**change, "version": more["version"]}))
    (new,) = alerts_about(officer, "reorder", "material_id", low)
    assert new["alert_id"] > alert["alert_id"]


def test_a_shortage_replaces_the_reminder_to_reorder(low, plan_for, planner, officer, act, new_warehouse):
    assert alerts_about(planner, "reorder", "material_id", low)
    plan = plan_for(low, 100)
    for browser in (planner, officer):
        (alert,) = alerts_about(browser, "shortage", "material_id", low)
        assert (alert["details"]["shortage"], alert["details"]["short_from"]) == ("80", plan["start_date"])
        assert alert["details"]["plans"] == [{"plan_id": plan["plan_id"], "number": plan["number"]}]
        assert alerts_about(browser, "reorder", "material_id", low) == []
    ok(act("receipts", low, warehouse_id=new_warehouse(), quantity="80"))
    assert alerts_about(planner, "shortage", "material_id", low) == []
    assert alerts_about(planner, "reorder", "material_id", low)


def test_a_late_order_is_reported_until_it_arrives(
    sent_order, officer, manager, planner, receive, inspect, db
):
    order = sent_order(("60", "310"))
    assert alerts_about(officer, "late_order", "po_id", order["po_id"]) == []
    day = utc_now().date() - timedelta(days=3)
    with db() as session:
        session.get(PurchaseOrder, order["po_id"]).expected_date = day
        session.commit()
    for browser in (officer, manager):
        (alert,) = alerts_about(browser, "late_order", "po_id", order["po_id"])
        assert (alert["details"]["number"], alert["details"]["expected_date"]) == (order["number"], str(day))
    assert alerts_about(planner, "late_order", "po_id", order["po_id"]) == []
    ok(inspect(ok(receive(order, "60")), "60"))
    assert alerts_about(officer, "late_order", "po_id", order["po_id"]) == []


def test_an_approval_goes_to_the_one_whose_turn_it_is(new_material, request_for, manager, finance, officer):
    # 200,000 is more than the first step may decide alone.
    requisition = request_for(new_material()["material_id"], "2000")
    number, path = requisition["requisition_id"], f"{REQUISITIONS}/{requisition['requisition_id']}"
    (alert,) = alerts_about(manager, "approval", "requisition_id", number)
    assert (alert["details"]["total_value"], alert["details"]["number"]) == ("200000", requisition["number"])
    assert alerts_about(finance, "approval", "requisition_id", number) == []
    assert alerts_about(officer, "approval", "requisition_id", number) == []

    total = count(manager)["total"]
    ok(manager.post(f"{path}/approve", json={"version": requisition["version"]}))
    # The number in the menu knows at once, although no check has run since.
    assert count(manager)["total"] == total - 1
    assert alerts_about(manager, "approval", "requisition_id", number) == []
    (second,) = alerts_about(finance, "approval", "requisition_id", number)
    assert second["alert_id"] > alert["alert_id"]
    ok(finance.post(f"{path}/reject", json={"version": requisition["version"], "comment": "Too much"}))
    assert alerts_about(finance, "approval", "requisition_id", number) == []


def test_a_higher_price_is_reported_while_the_order_is_open(
    new_material, supplier_id, officer, manager, finance, planner, approve, order_data, receive, inspect
):
    material_id = new_material()["material_id"]
    orders = []
    for price in ("2000", "2450"):
        item = {"material_id": material_id, "quantity": "5", "estimated_unit_price": price}
        requisition = ok(officer.post(REQUISITIONS, json={"justification": "Test", "items": [item]}))
        orders.append(send(officer, ok(officer.post(ORDERS, json=order_data(approve(requisition))))))
    for browser in (manager, finance):
        (alert,) = alerts_about(browser, "price_increase", "material_id", material_id)
        details = alert["details"]
        assert (details["last_price"], details["unit_price"]) == ("2000", "2450")
        assert (details["increase_percent"], details["po_id"]) == ("22.5", orders[1]["po_id"])
    for browser in (officer, planner):
        assert alerts_about(browser, "price_increase", "material_id", material_id) == []
    ok(inspect(ok(receive(orders[1], "5")), "5"))
    assert alerts_about(manager, "price_increase", "material_id", material_id) == []


def test_new_means_new_to_this_person(past_stock, officer, planner):
    first = past_stock(("receipt", "1", 5), safety_stock="50")
    newest = all_items(officer, ALERTS)[0]
    assert newest["is_new"] and newest["details"]["material_id"] == first
    before = count(planner)["new"]
    assert count(officer)["new"] > 0 and before > 0
    assert officer.post(f"{ALERTS}/seen", json={"alert_id": newest["alert_id"]}).status_code == 204
    assert count(officer) == {"total": count(officer)["total"], "new": 0}
    assert count(planner)["new"] == before
    assert not any(each["is_new"] for each in all_items(officer, ALERTS))

    second = past_stock(("receipt", "1", 5), safety_stock="50")
    new = [each["details"]["material_id"] for each in all_items(officer, ALERTS) if each["is_new"]]
    assert new == [second]
    # An older page that is still open somewhere cannot make seen alerts new again.
    assert officer.post(f"{ALERTS}/seen", json={"alert_id": newest["alert_id"] - 1}).status_code == 204
    assert count(officer)["new"] == 1
    assert refusal(officer.post(f"{ALERTS}/seen", json={"alert_id": 10**8})) == (404, "not_found")


def test_two_checks_at_the_same_time_raise_nothing_twice(past_stock, officer, planner):
    material_id = past_stock(("receipt", "1", 5), safety_stock="50")
    for response in together(*[lambda each=each: each.get(ALERTS) for each in (officer, planner) * 3]):
        assert response.status_code == 200, response.text
    assert len(alerts_about(officer, "reorder", "material_id", material_id)) == 1


def test_the_number_in_the_menu_checks_every_five_minutes(past_stock, officer, db):
    all_items(officer, ALERTS)
    before = count(officer)["total"]
    past_stock(("receipt", "1", 5), safety_stock="50")
    assert count(officer)["total"] == before
    with db() as session:
        session.get(AlertCheck, 1).checked_at = utc_now() - timedelta(minutes=6)
        session.commit()
    assert count(officer)["total"] == before + 1


def test_roles_that_cannot_act_get_no_alerts(as_role):
    for role in ("Administrator", "Store/Warehouse Executive", "Management Viewer"):
        for path in (ALERTS, f"{ALERTS}/count"):
            assert refusal(as_role(role).get(path)) == (403, "not_allowed"), role
    assert as_role("Finance Manager").get(ALERTS, params={"kind": "rain"}).status_code == 422
