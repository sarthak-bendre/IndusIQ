from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models import Material
from app.repositories import inventory as inventory_repository
from app.services import boms as bom_service
from app.services import production_plans as plan_service
from tests.integration.conftest import error_of, fields_of, ok, refusal, together, unique

pytestmark = pytest.mark.integration

PRODUCTS = "/api/products"
BOMS = "/api/production/boms"
PLANS = "/api/production/plans"
SHORTAGES = "/api/production/shortages"


def day(days):
    return str(date.today() + timedelta(days=days))


START, DUE = day(21), day(30)


@pytest.fixture
def new_product(planner):
    def create():
        data = {"product_code": unique("PMP"), "product_name": "Krishna monoblock pump, 50 mm"}
        return ok(planner.post(PRODUCTS, json=data))

    return create


@pytest.fixture
def draft_bom(planner):
    """The next version for a product. Each line is a material ID, a quantity and perhaps a scrap percent."""

    def create(product_id, *lines, effective_from=None):
        data = {
            "product_id": product_id,
            "effective_from": effective_from or day(0),
            "items": [
                {"material_id": material_id, "quantity_per_unit": quantity, "scrap_percent": (*scrap, "0")[0]}
                for material_id, quantity, *scrap in lines
            ],
        }
        return ok(planner.post(BOMS, json=data))

    return create


@pytest.fixture
def product_of(planner, new_product, draft_bom):
    """The ID of a product with an active BOM of these lines."""

    def create(*lines):
        product_id = new_product()["product_id"]
        ok(activate(planner, draft_bom(product_id, *lines)))
        return product_id

    return create


@pytest.fixture
def draft_plan(planner):
    def create(product_id, quantity=100, start_date=START, due_date=None):
        data = {
            "product_id": product_id,
            "planned_quantity": quantity,
            "start_date": start_date,
            "due_date": due_date or max(start_date, DUE),
        }
        return ok(planner.post(PLANS, json=data))

    return create


@pytest.fixture
def confirmed_plan(planner, draft_plan):
    def create(*args, **changes):
        return ok(confirm(planner, draft_plan(*args, **changes)))

    return create


@pytest.fixture
def stock_of(new_material, new_warehouse, act):
    """A material with these quantities, each in a warehouse of its own. Returns its ID."""

    def create(*quantities, **material):
        material_id = new_material(**material)["material_id"]
        for quantity in quantities:
            ok(act("receipts", material_id, warehouse_id=new_warehouse(), quantity=quantity))
        return material_id

    return create


@pytest.fixture
def order(officer, approve, new_supplier, new_warehouse):
    """A purchase order for one material. Returns the order."""

    def create(material_id, quantity, expected_date, is_sent=True):
        requisition = ok(
            officer.post(
                "/api/procurement/requisitions",
                json={
                    "justification": "For the pumps",
                    "items": [
                        {
                            "material_id": material_id,
                            "quantity": quantity,
                            "estimated_unit_price": "180",
                            "preferred_supplier_id": new_supplier(),
                        }
                    ],
                },
            )
        )
        (line,) = approve(requisition)["items"]
        data = {
            "requisition_id": requisition["requisition_id"],
            "supplier_id": line["preferred_supplier_id"],
            "warehouse_id": new_warehouse(),
            "expected_date": expected_date,
            "items": [{"req_item_id": line["req_item_id"], "quantity": quantity, "unit_price": "180"}],
        }
        created = ok(officer.post("/api/procurement/purchase-orders", json=data))
        if not is_sent:
            return created
        path = f"/api/procurement/purchase-orders/{created['po_id']}/send"
        return ok(officer.post(path, json={"version": created["version"]}))

    return create


@pytest.fixture
def issue(store):
    """Issue these quantities by material and warehouse ID. Without any: everything reserved."""

    def run(plan, quantities=None, key=None, browser=store):
        if quantities is None:
            quantities = {
                (material["material_id"], held["warehouse_id"]): held["quantity"]
                for material in read(store, plan)["materials"]
                for held in material["reservations"]
            }
        items = [
            {"material_id": material_id, "warehouse_id": warehouse_id, "quantity": quantity}
            for (material_id, warehouse_id), quantity in quantities.items()
        ]
        path = f"{PLANS}/{plan['plan_id']}/issues"
        return browser.post(path, json={"items": items}, headers={"Idempotency-Key": key or uuid4().hex})

    return run


@pytest.fixture(autouse=True)
def reservations_add_up(db):
    """After every test: the balances agree with the movements and with what plans hold."""
    yield
    with db() as session:
        assert inventory_repository.find_mismatches(session) == []
        assert inventory_repository.find_wrong_reservations(session) == []


def activate(browser, bom):
    return browser.post(f"{BOMS}/{bom['bom_id']}/activate", json={"revision": bom["revision"]})


def confirm(browser, plan):
    return browser.post(f"{PLANS}/{plan['plan_id']}/confirm", json={"version": plan["version"]})


def do(browser, action, plan, **data):
    return browser.post(f"{PLANS}/{plan['plan_id']}/{action}", json=data or None)


def cancel(browser, plan, reason=None):
    return browser.post(f"{PLANS}/{plan['plan_id']}/cancel", json={"reason": reason})


def read(browser, plan):
    return ok(browser.get(f"{PLANS}/{plan['plan_id']}"))


def requirements(browser, plan):
    return ok(browser.get(f"{PLANS}/{plan['plan_id']}/requirements"))


def stock_check(browser, plan):
    """For a plan that needs one material."""
    (item,) = requirements(browser, plan)["items"]
    return item["stock"]


def shortages_of(browser, material_id):
    """The rows of this material in the list of all shortages: one or none."""
    found = ok(browser.get(SHORTAGES, params={"page_size": 100}))
    assert found["total"] <= 100
    return [row for row in found["items"] if row["material_id"] == material_id]


def stock(browser, material_id):
    found = ok(browser.get(f"/api/materials/{material_id}/stock"))
    return found["quantity_on_hand"], found["quantity_available"]


# The gate: 100 pumps need 200 bearings; with 120 usable, shortage is 80


def test_a_hundred_pumps_are_short_of_eighty_bearings(
    planner, officer, manager, admin, stock_of, product_of, draft_plan
):
    bearing = stock_of("80", "40", safety_stock="30")
    plan = draft_plan(product_of((bearing, "2")), 100)

    def check(browser):
        found = requirements(browser, plan)
        (item,) = found["items"]
        assert found["bom_version"] == 1
        assert item["gross_quantity"] == "200"
        assert item["stock"]["usable_quantity"] == "120"
        assert item["stock"]["incoming_quantity"] == "0"
        assert item["stock"]["shortage"] == "80"
        assert item["stock"]["safety_stock"] == "30"
        assert item["stock"]["shortage_with_safety_stock"] == "110"

    check(planner)  # A draft already shows it.
    assert shortages_of(officer, bearing) == []  # But nobody has to buy for a draft.

    assert ok(confirm(planner, plan))["short_materials"] == 1
    for browser in (planner, officer, manager, admin):
        check(browser)
    (row,) = shortages_of(officer, bearing)
    assert (row["needed_quantity"], row["usable_quantity"]) == ("200", "120")
    assert (row["shortage"], row["shortage_with_safety_stock"]) == ("80", "110")
    assert row["short_from"] == START
    assert [each["plan_id"] for each in row["plans"]] == [plan["plan_id"]]


# From the shortage to finished pumps


def test_a_plan_runs_from_shortage_to_completed(
    planner, store, stock_of, new_warehouse, product_of, confirmed_plan, issue, act
):
    bearing, grease = stock_of("80", "40"), stock_of("12.5", unit="kg", category="Lubricants")
    plan = confirmed_plan(product_of((bearing, "2"), (grease, "0.05")), 100)
    assert plan["number"] == f"PP-{plan['plan_id']:04d}"
    assert plan["actions"] == ["reserve", "cancel"]

    held = ok(do(planner, "reserve", plan))
    assert [each["reserved_quantity"] for each in held["materials"]] == ["120", "5"]
    assert [each["quantity"] for each in held["materials"][0]["reservations"]] == ["80", "40"]
    assert stock(store, bearing) == ("120", "0")
    assert stock(store, grease) == ("12.5", "7.5")
    # What it holds itself is still usable for it, so the shortage stays the same.
    assert requirements(planner, plan)["items"][0]["stock"]["shortage"] == "80"

    refused = do(planner, "start", plan)
    assert refusal(refused) == (409, "not_reserved")
    assert error_of(refused)["message"].startswith("Not reserved yet: 80 pcs ")

    ok(act("receipts", bearing, warehouse_id=new_warehouse(), quantity="100"))
    ready = ok(do(planner, "reserve", plan))
    assert ready["materials"][0]["reserved_quantity"] == "200"
    assert ready["short_materials"] == 0
    assert ready["actions"] == ["start", "release", "cancel"]
    assert stock(store, bearing) == ("220", "20")

    started = ok(do(planner, "start", plan))
    assert (started["status"], started["actions"]) == ("in_progress", ["cancel"])
    assert read(store, plan)["actions"] == ["issue"]
    assert refusal(do(planner, "complete", plan)) == (409, "nothing_issued")

    grease_held = held["materials"][1]["reservations"][0]["warehouse_id"]
    part = ok(issue(plan, {(grease, grease_held): "3.5"}))
    assert part["materials"][1]["issued_quantity"] == "3.5"
    assert part["materials"][1]["reserved_quantity"] == "1.5"
    assert stock(store, grease) == ("9", "7.5")

    issued = ok(issue(plan))
    assert [each["issued_quantity"] for each in issued["materials"]] == ["200", "5"]
    assert [each["reservations"] for each in issued["materials"]] == [[], []]
    assert issued["actions"] == []
    assert stock(store, bearing) == ("20", "20")
    assert [each["stock"] for each in requirements(planner, plan)["items"]] == [None, None]

    movement = ok(store.get("/api/inventory/movements", params={"material_id": grease}))["items"][0]
    assert (movement["movement_type"], movement["quantity"]) == ("issue", "-1.5")
    assert (movement["reference_type"], movement["reference_id"]) == ("production_plan", plan["number"])

    done = ok(do(planner, "complete", plan))
    assert (done["status"], done["actions"]) == ("completed", [])
    assert refusal(cancel(planner, plan, "Too late")) == (409, "wrong_status")


def test_completing_frees_what_was_not_used(planner, store, stock_of, product_of, confirmed_plan, issue):
    bearing = stock_of("50")
    plan = confirmed_plan(product_of((bearing, "2", "10")), 20)
    assert plan["materials"][0]["gross_quantity"] == "44"
    ((held,),) = [each["reservations"] for each in ok(do(planner, "reserve", plan))["materials"]]
    ok(do(planner, "start", plan))
    ok(issue(plan, {(bearing, held["warehouse_id"]): "41"}))
    done = ok(do(planner, "complete", plan))
    assert done["materials"][0]["issued_quantity"] == "41"
    assert done["materials"][0]["reserved_quantity"] == "0"
    assert stock(store, bearing) == ("9", "9")


def test_cancelling_frees_the_stock_and_needs_a_reason(planner, store, stock_of, product_of, confirmed_plan):
    bearing = stock_of("50")
    plan = confirmed_plan(product_of((bearing, "2")), 20)
    ok(do(planner, "reserve", plan))
    assert "reason" in fields_of(cancel(planner, plan))
    assert stock(store, bearing) == ("50", "10")
    ended = ok(cancel(planner, plan, "The customer cancelled"))
    assert (ended["status"], ended["end_reason"]) == ("cancelled", "The customer cancelled")
    assert stock(store, bearing) == ("50", "50")
    assert refusal(do(planner, "reserve", plan)) == (409, "wrong_status")


def test_released_stock_can_go_to_a_more_urgent_plan(planner, stock_of, product_of, confirmed_plan):
    product_id = product_of((stock_of("40"), "2"))
    first, urgent = confirmed_plan(product_id, 20), confirmed_plan(product_id, 20, start_date=day(3))
    ok(do(planner, "reserve", first))
    assert refusal(do(planner, "reserve", urgent)) == (409, "nothing_available")
    assert refusal(do(planner, "release", urgent)) == (409, "nothing_reserved")
    ok(do(planner, "release", first))
    ok(do(planner, "reserve", urgent))
    assert refusal(do(planner, "reserve", urgent)) == (409, "nothing_to_reserve")
    assert ok(do(planner, "start", urgent))["status"] == "in_progress"


# Two people at the same moment


def test_two_plans_cannot_reserve_the_same_stock(
    planner, store, stock_of, product_of, confirmed_plan, pause_after
):
    bearing = stock_of("60", "40")
    product_id = product_of((bearing, "1"))
    first, second = confirmed_plan(product_id, 70), confirmed_plan(product_id, 70)
    pause_after(inventory_repository, "lock_balances_of_material")
    responses = together(lambda: do(planner, "reserve", first), lambda: do(planner, "reserve", second))
    held = sorted(int(ok(each)["materials"][0]["reserved_quantity"]) for each in responses)
    assert held == [30, 70]
    assert stock(store, bearing) == ("100", "0")


def test_stock_cannot_be_reserved_and_issued_at_once(
    planner, store, stock_of, product_of, confirmed_plan, act, pause_after
):
    bearing = stock_of("10")
    plan = confirmed_plan(product_of((bearing, "1")), 7)
    (balance,) = ok(store.get(f"/api/materials/{bearing}/stock"))["warehouses"]
    pause_after(inventory_repository, "lock_balance")
    reserved, issued = together(
        lambda: do(planner, "reserve", plan),
        lambda: act("issues", bearing, warehouse_id=balance["warehouse_id"], quantity="7"),
    )
    held = int(ok(reserved)["materials"][0]["reserved_quantity"])
    assert (held, issued.status_code) in [(7, 409), (3, 201)]


def test_reserving_twice_at_once_holds_it_once(
    planner, store, stock_of, product_of, confirmed_plan, pause_after
):
    bearing = stock_of("100")
    plan = confirmed_plan(product_of((bearing, "1")), 30)
    pause_after(plan_service, "find")
    responses = together(*[lambda: do(planner, "reserve", plan)] * 2)
    assert sorted(each.status_code for each in responses) == [200, 409]
    assert stock(store, bearing) == ("100", "70")


def test_a_double_click_issues_once(planner, store, stock_of, product_of, confirmed_plan, issue, pause_after):
    bearing = stock_of("100")
    plan = confirmed_plan(product_of((bearing, "1")), 30)
    ((held,),) = [each["reservations"] for each in ok(do(planner, "reserve", plan))["materials"]]
    ok(do(planner, "start", plan))
    pause_after(plan_service, "find")
    key, half = uuid4().hex, {(bearing, held["warehouse_id"]): "15"}
    first, second = together(*[lambda: issue(plan, half, key=key)] * 2)
    assert ok(first) == ok(second)
    assert first.json()["materials"][0]["issued_quantity"] == "15"
    assert stock(store, bearing) == ("85", "70")


def test_two_people_cannot_start_the_same_version_at_once(
    planner, new_product, draft_bom, new_material, pause_after
):
    product_id, material_id = new_product()["product_id"], new_material()["material_id"]
    pause_after(bom_service.boms, "last_version")
    data = {
        "product_id": product_id,
        "effective_from": day(0),
        "items": [{"material_id": material_id, "quantity_per_unit": "1"}],
    }
    responses = together(*[lambda: planner.post(BOMS, json=data)] * 2)
    assert sorted(each.status_code for each in responses) == [201, 409]
    assert error_of(max(responses, key=lambda each: each.status_code))["code"] == "draft_exists"


# Which stock counts


def test_only_sent_orders_expected_before_the_start_count(
    planner, officer, stock_of, product_of, confirmed_plan, order
):
    bearing = stock_of("120")
    plan = confirmed_plan(product_of((bearing, "2")), 100)
    order(bearing, "10", START)  # On the day itself is too late.
    order(bearing, "20", day(5), is_sent=False)
    found = stock_check(planner, plan)
    assert (found["incoming_quantity"], found["shortage"]) == ("0", "80")
    # The late one was sent, so only the draft still waits to be ordered.
    assert (found["requested_quantity"], found["to_request_quantity"]) == ("20", "60")

    in_time = order(bearing, "50", day(20))
    found = stock_check(planner, plan)
    assert (found["incoming_quantity"], found["shortage"]) == ("50", "30")
    (incoming,) = found["incoming_orders"]
    assert (incoming["number"], incoming["quantity"], incoming["is_late"]) == (in_time["number"], "50", False)

    path = f"/api/procurement/purchase-orders/{in_time['po_id']}/cancel"
    ok(officer.post(path, json={"reason": "The supplier closed"}))
    assert stock_check(planner, plan)["shortage"] == "80"


def test_a_delivery_is_never_counted_twice_or_forgotten(
    planner, store, stock_of, product_of, confirmed_plan, order
):
    bearing = stock_of("120")
    plan = confirmed_plan(product_of((bearing, "2")), 100)
    sent = order(bearing, "60", day(7))

    def figures():
        found = stock_check(planner, plan)
        return found["usable_quantity"], found["incoming_quantity"], found["shortage"]

    assert figures() == ("120", "60", "20")
    delivery = {
        "warehouse_id": sent["warehouse_id"],
        "received_on": day(0),
        "items": [{"po_item_id": sent["items"][0]["po_item_id"], "quantity": "50"}],
    }
    path = f"/api/procurement/purchase-orders/{sent['po_id']}/receipts"
    receipt = ok(store.post(path, json=delivery, headers={"Idempotency-Key": uuid4().hex}))
    assert figures() == ("120", "60", "20")  # It arrived, but nobody has inspected it.
    result = {"receipt_item_id": receipt["items"][0]["receipt_item_id"], "accepted_quantity": "45"}
    ok(
        store.post(
            f"/api/procurement/receipts/{receipt['receipt_id']}/inspect",
            json={"items": [{**result, "reason": "Rust"}]},
            headers={"Idempotency-Key": uuid4().hex},
        )
    )
    assert figures() == ("165", "15", "20")


def test_stock_held_for_another_plan_is_not_usable(planner, stock_of, product_of, confirmed_plan):
    bearing = stock_of("120")
    product_id = product_of((bearing, "2"))
    other, plan = confirmed_plan(product_id, 25), confirmed_plan(product_id, 50)
    found = stock_check(planner, plan)
    assert (found["usable_quantity"], found["shortage"], found["wanted_by_others"]) == ("120", "0", "50")

    ok(do(planner, "reserve", other))
    found = stock_check(planner, plan)
    assert (found["on_hand_quantity"], found["reserved_for_others"]) == ("120", "50")
    assert (found["usable_quantity"], found["shortage"], found["wanted_by_others"]) == ("70", "30", "0")


def test_the_list_of_shortages_adds_all_plans_up(planner, officer, stock_of, product_of, confirmed_plan, order):
    bearing = stock_of("120", safety_stock="30")
    product_id = product_of((bearing, "2"))
    later = confirmed_plan(product_id, 40, start_date=day(25))
    assert shortages_of(officer, bearing) == []  # 80 of 120, which leaves the safety stock whole.

    first = confirmed_plan(product_id, 40, start_date=day(10))
    for plan in (first, later):
        assert stock_check(planner, plan)["shortage"] == "0"  # Each alone has enough. Together they have not.
    (row,) = shortages_of(officer, bearing)
    assert (row["needed_quantity"], row["shortage"], row["shortage_with_safety_stock"]) == ("160", "40", "70")
    assert row["short_from"] == day(25)
    assert [each["number"] for each in row["plans"]] == [first["number"], later["number"]]

    order(bearing, "40", day(15))
    (row,) = shortages_of(officer, bearing)
    assert (row["shortage"], row["shortage_with_safety_stock"], row["short_from"]) == ("0", "30", None)
    assert (row["requested_quantity"], row["to_request_quantity"]) == ("0", "30")


def test_reserved_stock_cannot_leave_another_way(
    planner, stock_of, product_of, confirmed_plan, new_warehouse, store, act
):
    bearing = stock_of("50")
    plan = confirmed_plan(product_of((bearing, "2")), 20)
    ok(do(planner, "reserve", plan))
    found = ok(store.get(f"/api/materials/{bearing}/stock"))
    warehouse_id = found["warehouses"][0]["warehouse_id"]
    (held,) = found["reservations"]
    assert (held["plan_number"], held["quantity"]) == (plan["number"], "40")

    message = "40 pcs are reserved for production plans"
    issued = act("issues", bearing, warehouse_id=warehouse_id, quantity="11")
    assert refusal(issued) == (409, "not_enough_stock")
    assert message in error_of(issued)["message"]
    moved = act(
        "transfers", bearing, from_warehouse_id=warehouse_id, to_warehouse_id=new_warehouse(), quantity="11"
    )
    assert refusal(moved) == (409, "not_enough_stock")
    counted = act(
        "adjustments", bearing, warehouse_id=warehouse_id, counted_quantity="39", expected_quantity="50"
    )
    assert refusal(counted) == (409, "reserved_stock")
    assert message in error_of(counted)["fields"]["counted_quantity"]
    ok(act("adjustments", bearing, warehouse_id=warehouse_id, counted_quantity="40", expected_quantity="50"))


# BOM versions


def versions(browser, product_id):
    found = ok(browser.get(BOMS, params={"product_id": product_id}))["items"]
    return [(bom["version"], bom["status"], bom["effective_from"], bom["effective_to"]) for bom in found]


def test_a_new_version_ends_the_one_before_it(
    planner, new_product, draft_bom, new_material, draft_plan, confirmed_plan
):
    product_id, bearing = new_product()["product_id"], new_material()["material_id"]
    ok(activate(planner, draft_bom(product_id, (bearing, "2"))))
    started = confirmed_plan(product_id, 10, start_date=day(20))
    waiting = draft_plan(product_id, 10, start_date=day(20))

    second = draft_bom(product_id, (bearing, "3"), effective_from=day(20))
    assert (second["version"], second["status"], second["actions"]) == (2, "draft", ["edit", "activate"])
    assert requirements(planner, waiting)["items"][0]["gross_quantity"] == "20"
    ok(activate(planner, second))
    assert versions(planner, product_id) == [
        (2, "active", day(20), None),
        (1, "active", day(0), day(19)),
    ]
    product = ok(planner.get(f"{PRODUCTS}/{product_id}"))
    assert product["current_bom_version"] == 1  # Today is still before the change.

    # A confirmed plan keeps its version. The others use what applies on their first day.
    assert requirements(planner, started)["items"][0]["gross_quantity"] == "20"
    assert requirements(planner, waiting)["items"][0]["gross_quantity"] == "30"
    assert confirmed_plan(product_id, 10, start_date=day(19))["bom_version"] == 1
    assert ok(confirm(planner, waiting))["bom_version"] == 2


def test_versions_never_overlap(planner, new_product, draft_bom, new_material):
    product_id, bearing = new_product()["product_id"], new_material()["material_id"]
    line = (bearing, "2")
    ok(activate(planner, draft_bom(product_id, line)))
    second = ok(activate(planner, draft_bom(product_id, line, effective_from=day(20))))

    too_early = draft_bom(product_id, line, effective_from=day(10))
    assert refusal(activate(planner, too_early)) == (409, "not_ready")
    ok(planner.post(f"{BOMS}/{second['bom_id']}/retire"))
    # Version 1 ended on day 19, because of version 2. Now it must end earlier.
    ok(activate(planner, too_early))
    ok(activate(planner, draft_bom(product_id, line, effective_from=day(10))))
    assert versions(planner, product_id) == [
        (4, "active", day(10), None),
        (3, "retired", day(10), None),
        (2, "retired", day(20), None),
        (1, "active", day(0), day(9)),
    ]


def test_an_active_version_cannot_change(planner, new_product, draft_bom, new_material):
    product_id, bearing = new_product()["product_id"], new_material()["material_id"]
    bom = draft_bom(product_id, (bearing, "2"))

    def save(quantity, revision):
        data = {
            "revision": revision,
            "effective_from": day(0),
            "items": [{"material_id": bearing, "quantity_per_unit": quantity, "scrap_percent": "2.5"}],
        }
        return planner.put(f"{BOMS}/{bom['bom_id']}", json=data)

    changed = ok(save("4", 1))
    assert (changed["revision"], changed["items"][0]["scrap_percent"]) == (2, "2.5")
    assert refusal(save("5", 1)) == (409, "changed_meanwhile")
    assert refusal(activate(planner, bom)) == (409, "changed_meanwhile")
    ok(activate(planner, changed))
    assert refusal(save("5", 2)) == (409, "wrong_status")
    path = f"{BOMS}/{bom['bom_id']}/retire"
    assert ok(planner.post(path))["status"] == "retired"
    assert refusal(planner.post(path)) == (409, "wrong_status")


# What is refused


def test_a_bom_needs_sensible_lines(admin, planner, new_product, new_material):
    product_id = new_product()["product_id"]
    bearing, cable = new_material()["material_id"], new_material(unit="m")["material_id"]
    retired = new_material()["material_id"]
    ok(admin.post(f"/api/materials/{retired}/deactivate"))

    def errors(*lines, product_id=product_id):
        items = [{"material_id": line[0], "quantity_per_unit": line[1]} for line in lines]
        data = {"product_id": product_id, "effective_from": day(0), "items": items}
        return fields_of(planner.post(BOMS, json=data))

    assert list(errors()) == ["items"]
    assert errors((bearing, "1"), (bearing, "2")) == {"items": "List each material once"}
    assert list(errors((cable, "1.5"), (bearing, "1.5"))) == ["items.1.quantity_per_unit"]
    assert list(errors((bearing, "0"))) == ["items.0.quantity_per_unit"]
    assert list(errors((retired, "1"))) == ["items.0.material_id"]
    assert list(errors((0, "1"))) == ["items.0.material_id"]
    assert list(errors((bearing, "1"), product_id=0)) == ["product_id"]
    ok(planner.post(f"{PRODUCTS}/{product_id}/deactivate"))
    assert list(errors((bearing, "1"))) == ["product_id"]


def test_a_plan_needs_sensible_values(planner, product_of, new_material, new_product):
    product_id = product_of((new_material()["material_id"], "1"))

    def errors(**changes):
        data = {"product_id": product_id, "planned_quantity": 5, "start_date": START, "due_date": DUE}
        return list(fields_of(planner.post(PLANS, json={**data, **changes})))

    assert errors(planned_quantity=0) == ["planned_quantity"]
    assert errors(planned_quantity="2.5") == ["planned_quantity"]
    assert errors(start_date=day(-3)) == ["start_date"]
    assert errors(due_date=day(1)) == ["body"]
    assert errors(product_id=0) == ["product_id"]
    inactive = new_product()["product_id"]
    ok(planner.post(f"{PRODUCTS}/{inactive}/deactivate"))
    assert errors(product_id=inactive) == ["product_id"]
    assert planner.get(f"{PLANS}/0").status_code == 404
    assert planner.get(f"{BOMS}/0").status_code == 404


def test_a_plan_is_checked_again_when_it_is_confirmed(
    admin, planner, new_product, draft_bom, new_material, draft_plan
):
    product_id, bearing = new_product()["product_id"], new_material()["material_id"]
    plan = draft_plan(product_id)
    found = requirements(planner, plan)
    assert "has no active BOM on" in found["problem"]
    assert found["items"] == []
    assert refusal(confirm(planner, plan)) == (409, "no_active_bom")

    bom = draft_bom(product_id, (bearing, "1"))
    ok(admin.post(f"/api/materials/{bearing}/deactivate"))
    assert refusal(activate(planner, bom)) == (409, "not_ready")
    ok(admin.post(f"/api/materials/{bearing}/activate"))
    ok(activate(planner, bom))

    ok(admin.post(f"/api/materials/{bearing}/deactivate"))
    assert refusal(confirm(planner, plan)) == (409, "not_ready")
    ok(admin.post(f"/api/materials/{bearing}/activate"))
    ok(planner.post(f"{PRODUCTS}/{product_id}/deactivate"))
    assert refusal(confirm(planner, plan)) == (409, "not_ready")
    ok(planner.post(f"{PRODUCTS}/{product_id}/activate"))

    data = {"product_id": product_id, "planned_quantity": 120, "start_date": START, "due_date": DUE}
    path = f"{PLANS}/{plan['plan_id']}"
    changed = ok(planner.put(path, json={**data, "version": 1}))
    assert (changed["planned_quantity"], changed["version"]) == (120, 2)
    assert refusal(confirm(planner, plan)) == (409, "changed_meanwhile")
    ok(confirm(planner, changed))
    assert refusal(planner.put(path, json={**data, "version": 2})) == (409, "wrong_status")


def test_only_what_is_reserved_can_be_issued(
    planner, store, stock_of, product_of, confirmed_plan, issue, new_warehouse
):
    bearing = stock_of("100")
    plan = confirmed_plan(product_of((bearing, "2")), 20)
    ((held,),) = [each["reservations"] for each in ok(do(planner, "reserve", plan))["materials"]]
    place = (bearing, held["warehouse_id"])
    assert refusal(issue(plan, {place: "10"})) == (409, "wrong_status")  # Not started.
    ok(do(planner, "start", plan))
    for quantities in ({place: "41"}, {place: "1.5"}, {(bearing, new_warehouse()): "1"}, {(0, 0): "1"}):
        assert list(fields_of(issue(plan, quantities))) == ["items.0.quantity"]
    assert issue(plan, {}).status_code == 422
    assert stock(store, bearing) == ("100", "60")


def test_the_unit_of_a_material_in_a_bom_cannot_change(admin, product_of, new_material):
    material_id = new_material()["material_id"]
    product_of((material_id, "2"))
    response = admin.patch(f"/api/materials/{material_id}", json={"unit": "kg"})
    assert refusal(response) == (409, "unit_in_use")


# Who may do what


def test_each_role_sees_and_does_its_part(as_role, planner, stock_of, product_of, confirmed_plan, issue):
    product_id = product_of((stock_of("100"), "2"))
    plan = confirmed_plan(product_id, 10)
    ok(do(planner, "reserve", plan))
    paths = {
        "product": f"{PRODUCTS}/{product_id}",
        "plan": f"{PLANS}/{plan['plan_id']}",
        "requirements": f"{PLANS}/{plan['plan_id']}/requirements",
        "shortages": SHORTAGES,
    }
    everything = {"product", "plan", "requirements", "shortages"}
    sees = {
        "Administrator": everything,
        "Production Planner": everything,
        "Procurement Officer": everything,
        "Procurement Manager": everything,
        "Store/Warehouse Executive": {"product", "plan"},
        "Finance Manager": set(),
        "Management Viewer": set(),
    }
    for role, expected in sees.items():
        browser = as_role(role)
        assert {name for name, path in paths.items() if browser.get(path).status_code == 200} == expected, role
        if role != "Production Planner":
            assert browser.post(PRODUCTS, json={}).status_code == 403
            assert browser.post(BOMS, json={}).status_code == 403
            assert browser.post(PLANS, json={}).status_code == 403
            assert do(browser, "start", plan).status_code == 403
    assert read(as_role("Store/Warehouse Executive"), plan)["short_materials"] is None

    ok(do(planner, "start", plan))
    assert issue(plan, browser=planner).status_code == 403


# Finding and tracing


def test_products_and_plans_can_be_found(planner, product_of, new_product, new_material, draft_plan):
    product_id = product_of((new_material()["material_id"], "1"))
    product = ok(planner.get(f"{PRODUCTS}/{product_id}"))
    without_bom = new_product()
    assert (product["current_bom_version"], without_bom["current_bom_version"]) == (1, None)
    taken = planner.post(PRODUCTS, json={"product_code": product["product_code"].lower(), "product_name": "X"})
    assert refusal(taken) == (409, "code_taken")
    renamed = ok(planner.patch(f"{PRODUCTS}/{product_id}", json={"product_name": "Koyna pump, 80 mm"}))
    assert (renamed["product_name"], renamed["current_bom_version"]) == ("Koyna pump, 80 mm", 1)

    def codes(**params):
        return [each["product_code"] for each in ok(planner.get(PRODUCTS, params=params))["items"]]

    assert codes(search=product["product_code"].lower()) == [product["product_code"]]
    ok(planner.post(f"{PRODUCTS}/{product_id}/deactivate"))
    assert codes(search=product["product_code"], is_active=True) == []
    ok(planner.post(f"{PRODUCTS}/{product_id}/activate"))

    late, early = draft_plan(product_id, 5, start_date=day(9)), draft_plan(product_id, 5, start_date=day(4))

    def plans(**params):
        found = ok(planner.get(PLANS, params={"product_id": product_id, **params}))["items"]
        return [each["plan_id"] for each in found]

    assert plans() == [early["plan_id"], late["plan_id"]]
    assert plans(sort="-start_date") == [late["plan_id"], early["plan_id"]]
    assert plans(search=late["number"].lower()) == [late["plan_id"]]
    assert plans(search=product["product_code"]) == [early["plan_id"], late["plan_id"]]
    ok(cancel(planner, late))  # A draft needs no reason.
    assert plans(status="cancelled") == [late["plan_id"]]
    assert plans(status="confirmed") == []


def test_a_plan_past_its_due_date_is_late(db, planner, product_of, new_material, confirmed_plan):
    plan = confirmed_plan(product_of((new_material()["material_id"], "1")), 5)
    assert plan["is_late"] is False
    with db() as session:
        record = plan_service.find(session, plan["plan_id"])
        record.start_date, record.due_date = date.today() - timedelta(9), date.today() - timedelta(2)
        session.commit()
    assert read(planner, plan)["is_late"] is True
    assert ok(cancel(planner, plan, "Too late"))["is_late"] is False


def test_each_step_is_in_the_audit_log(
    admin, planner, db, stock_of, product_of, confirmed_plan, issue, new_product
):
    bearing = stock_of("100")
    product_id = product_of((bearing, "2", "5"))
    plan = confirmed_plan(product_id, 10)
    ok(do(planner, "reserve", plan))
    ok(do(planner, "release", plan))
    ok(do(planner, "reserve", plan))
    ok(do(planner, "start", plan))
    ok(issue(plan))
    ok(do(planner, "complete", plan))

    def log(entity_type, **params):
        params = {"entity_type": entity_type, "page_size": 100, **params}
        return ok(admin.get("/api/audit-logs", params=params))["items"]

    entries = [entry for entry in log("production_plan") if entry["entity_id"] == str(plan["plan_id"])]
    assert [entry["action"] for entry in reversed(entries)] == [
        "created",
        "confirmed",
        "reserved",
        "released",
        "reserved",
        "started",
        "issued",
        "completed",
    ]
    with db() as session:
        code = session.get(Material, bearing).material_code
    confirmed, issued = entries[-2], entries[1]
    assert confirmed["after_data"] == {"bom": "version 1", "materials": [f"{code} 21 pcs"]}
    assert issued["after_data"]["materials"][0].startswith(f"{code} 21 pcs in WH-")

    product = ok(planner.get(f"{PRODUCTS}/{product_id}"))
    title = f"{product['product_code']} version 1"
    actions = [(entry["action"], entry["after_data"]) for entry in log("bom") if entry["entity_name"] == title]
    assert actions[0] == ("activated", {"effective_from": day(0)})
    assert actions[1][1]["items"] == [f"{code} 2 pcs, 5% scrap"]
    assert log("product")[0]["entity_name"].startswith(product["product_code"])


def test_gross_quantities_that_the_column_can_hold(planner, product_of, new_material, draft_plan):
    """The largest plan with the largest BOM line still fits."""
    product_id = product_of((new_material(unit="kg")["material_id"], "100000", "100"))
    plan = ok(confirm(planner, draft_plan(product_id, 1_000_000)))
    assert Decimal(plan["materials"][0]["gross_quantity"]) == 200_000_000_000
    ok(cancel(planner, plan, "Only a test"))
