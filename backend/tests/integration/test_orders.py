from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.models import PurchaseOrder
from app.repositories import goods_receipts as receipt_repository
from app.repositories import purchase_orders as order_repository
from app.repositories.inventory import find_mismatches
from tests.integration.conftest import error_of, together, unique

pytestmark = pytest.mark.integration

REQUISITIONS = "/api/procurement/requisitions"
ORDERS = "/api/procurement/purchase-orders"
RECEIPTS = "/api/procurement/receipts"
NEXT_WEEK = str(date.today() + timedelta(days=7))
TODAY = str(date.today())


@pytest.fixture
def officer(as_role):
    return as_role("Procurement Officer")


@pytest.fixture
def planner(as_role):
    return as_role("Production Planner")


@pytest.fixture
def manager(as_role):
    return as_role("Procurement Manager")


@pytest.fixture
def finance(as_role):
    return as_role("Finance Manager")


@pytest.fixture
def store(as_role):
    return as_role("Store/Warehouse Executive")


@pytest.fixture(scope="module")
def shared():
    """Records that many tests use but none of them changes."""
    return {}


@pytest.fixture
def warehouse_id(shared, admin):
    if "warehouse_id" not in shared:
        data = {"warehouse_code": unique("WH"), "warehouse_name": "Chakan store", "location": "Chakan"}
        shared["warehouse_id"] = ok(admin.post("/api/warehouses", json=data))["warehouse_id"]
    return shared["warehouse_id"]


@pytest.fixture
def new_supplier(officer):
    def create(**details):
        data = {"name": f"{unique('Shivneri')} Seals", **details}
        return ok(officer.post("/api/suppliers", json=data))["supplier_id"]

    return create


@pytest.fixture
def supplier_id(shared, new_supplier):
    if "supplier_id" not in shared:
        shared["supplier_id"] = new_supplier()
    return shared["supplier_id"]


@pytest.fixture
def approve(officer, manager, finance):
    """Submit a draft requisition and approve every step."""

    def run(requisition):
        path = f"{REQUISITIONS}/{requisition['requisition_id']}"
        current = ok(officer.post(f"{path}/submit", json={"version": requisition["version"]}))
        for browser in (manager, finance):
            if current["waiting_for"]:
                current = ok(browser.post(f"{path}/approve", json={"version": current["version"]}))
        return current

    return run


@pytest.fixture
def approved(officer, approve, new_material, supplier_id):
    """An approved requisition. Each line is a quantity and a price, and perhaps a unit."""

    def create(*lines, supplier_id=supplier_id):
        items = [
            {
                "material_id": new_material(unit=unit[0] if unit else "pcs")["material_id"],
                "quantity": quantity,
                "estimated_unit_price": price,
                "preferred_supplier_id": supplier_id,
            }
            for quantity, price, *unit in lines or [("60", "310")]
        ]
        data = {"justification": "Below the safety stock", "items": items}
        return approve(ok(officer.post(REQUISITIONS, json=data)))

    return create


@pytest.fixture
def order_data(supplier_id, warehouse_id):
    """An order for everything that is approved, unless changed."""

    def build(requisition, quantities=None, price=None, **changes):
        lines = zip(requisition["items"], quantities or [None] * len(requisition["items"]), strict=True)
        return {
            "requisition_id": requisition["requisition_id"],
            "supplier_id": supplier_id,
            "warehouse_id": warehouse_id,
            "expected_date": NEXT_WEEK,
            "items": [
                {
                    "req_item_id": item["req_item_id"],
                    "quantity": quantity or item["quantity"],
                    "unit_price": price or item["estimated_unit_price"],
                }
                for item, quantity in lines
                if quantity != "0"
            ],
            **changes,
        }

    return build


@pytest.fixture
def draft_order(officer, order_data):
    def create(requisition, *args, **changes):
        return ok(officer.post(ORDERS, json=order_data(requisition, *args, **changes)))

    return create


@pytest.fixture
def sent_order(officer, approved, draft_order):
    """A sent order for one new requisition with these lines."""

    def create(*lines):
        return send(officer, draft_order(approved(*lines)))

    return create


@pytest.fixture
def receive(store, warehouse_id):
    """Record a delivery of these quantities, line by line. Returns the response."""

    def run(order, *quantities, browser=store, key=None, **changes):
        items = [
            {"po_item_id": item["po_item_id"], "quantity": quantity}
            for item, quantity in zip(order["items"], quantities, strict=False)
            if quantity != "0"
        ]
        data = {"warehouse_id": warehouse_id, "received_on": TODAY, "items": items, **changes}
        path = f"{ORDERS}/{order['po_id']}/receipts"
        return browser.post(path, json=data, headers={"Idempotency-Key": key or uuid4().hex})

    return run


@pytest.fixture
def inspect(store):
    """Accept these quantities, line by line. Returns the response."""

    def run(receipt, *accepted, reason="Rust on the races", browser=store, key=None):
        items = [
            {"receipt_item_id": item["receipt_item_id"], "accepted_quantity": quantity, "reason": reason}
            for item, quantity in zip(receipt["items"], accepted, strict=False)
        ]
        path = f"{RECEIPTS}/{receipt['receipt_id']}/inspect"
        return browser.post(path, json={"items": items}, headers={"Idempotency-Key": key or uuid4().hex})

    return run


@pytest.fixture
def set_over_receipt(admin):
    """Restores 0 afterwards, because every other test expects it."""

    def change(percent):
        current = ok(admin.get("/api/settings"))
        ok(admin.put("/api/settings", json={**current, "over_receipt_percent": percent}))

    yield change
    change("0")


def ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def refusal(response):
    return response.status_code, error_of(response)["code"]


def fields_of(response):
    assert response.status_code == 422, response.text
    return error_of(response)["fields"]


def send(browser, order):
    return ok(browser.post(f"{ORDERS}/{order['po_id']}/send", json={"version": order["version"]}))


def end(browser, action, order, reason=None):
    return browser.post(f"{ORDERS}/{order['po_id']}/{action}", json={"reason": reason})


def read(browser, order):
    return ok(browser.get(f"{ORDERS}/{order['po_id']}"))


def read_requisition(browser, requisition):
    return ok(browser.get(f"{REQUISITIONS}/{requisition['requisition_id']}"))


def on_hand(browser, material_id):
    return ok(browser.get(f"/api/materials/{material_id}/stock"))["quantity_on_hand"]


def line(order, index=0):
    fields = ("accepted_quantity", "rejected_quantity", "waiting_quantity", "due_quantity")
    return tuple(order["items"][index][field] for field in fields)


# The gate: 50 received, 45 accepted. Stock rises by 45 and the order shows the balance due.


def test_fifty_received_and_forty_five_accepted(
    sent_order, receive, inspect, officer, store, warehouse_id, db
):
    order = sent_order(("60", "310"))
    material_id = order["items"][0]["material_id"]
    earlier = {"material_id": material_id, "warehouse_id": warehouse_id, "quantity": "8", "reason": "Opening"}
    ok(store.post("/api/inventory/receipts", json=earlier, headers={"Idempotency-Key": uuid4().hex}))

    receipt = ok(receive(order, "50", delivery_note="Challan 118"))
    assert receipt["status"] == "pending_inspection"
    waiting = read(officer, order)
    assert waiting["status"] == "partially_received"
    assert line(waiting) == ("0", "0", "50", "10")
    assert on_hand(store, material_id) == "8"  # Nothing is usable before the inspection.

    inspected = ok(inspect(receipt, "45"))
    assert inspected["status"] == "completed"
    assert [(item["accepted_quantity"], item["rejected_quantity"]) for item in inspected["items"]] == [
        ("45", "5")
    ]
    assert on_hand(store, material_id) == "53"
    after = read(officer, order)
    assert after["status"] == "partially_received"
    assert line(after) == ("45", "5", "0", "15")  # The 5 rejected ones are still due.
    assert after["receipts"][0]["items"][0]["reason"] == "Rust on the races"

    movement = ok(store.get("/api/inventory/movements", params={"material_id": material_id}))["items"][0]
    assert (movement["movement_type"], movement["quantity"], movement["balance_after"]) == ("receipt", "45", "53")
    assert (movement["reference_type"], movement["reference_id"]) == ("goods_receipt", receipt["number"])
    assert movement["reason"] == f"Delivered for {order['number']}"
    with db() as session:
        assert find_mismatches(session) == []


def test_replacements_complete_the_order(sent_order, receive, inspect, officer, store):
    order = sent_order(("50", "310"))
    ok(inspect(ok(receive(order, "50")), "45"))
    assert line(read(officer, order)) == ("45", "5", "0", "5")
    assert fields_of(receive(order, "6")) == {"items.0.quantity": "At most 5 pcs can be received."}
    ok(inspect(ok(receive(order, "5")), "5", reason=None))
    complete = read(officer, order)
    assert (complete["status"], line(complete)) == ("received", ("50", "5", "0", "0"))
    assert len(complete["receipts"]) == 2
    assert refusal(receive(order, "1")) == (409, "wrong_status")
    # Everything came, so closing needs no reason.
    closed = ok(end(officer, "close", order))
    assert (closed["status"], closed["actions"]) == ("closed", [])
    assert on_hand(store, order["items"][0]["material_id"]) == "50"


def test_a_delivery_can_bring_part_of_the_lines(sent_order, receive, inspect, officer, store):
    order = sent_order(("40", "10"), ("30.5", "70", "kg"), ("20", "5"))
    receipt = ok(receive(order, "40", "12.25", "0"))
    assert [item["quantity"] for item in receipt["items"]] == ["40", "12.25"]
    incomplete = inspect(receipt, "40")
    assert fields_of(incomplete) == {"items": "Give one result for each line of this delivery."}
    # A line where everything is rejected writes no movement.
    ok(inspect(receipt, "0", "12.25"))
    after = read(officer, order)
    assert [line(after, index) for index in range(3)] == [
        ("0", "40", "0", "40"),
        ("12.25", "0", "0", "18.25"),
        ("0", "0", "0", "20"),
    ]
    materials = [item["material_id"] for item in order["items"]]
    assert [on_hand(store, material_id) for material_id in materials] == ["0", "12.25", "0"]


# Nothing counts twice


def test_a_repeated_request_changes_nothing(sent_order, receive, inspect, officer, store):
    order = sent_order(("50", "310"))
    key = uuid4().hex
    first, again = ok(receive(order, "20", key=key)), ok(receive(order, "20", key=key))
    assert first == again
    assert line(read(officer, order)) == ("0", "0", "20", "30")
    assert refusal(receive(order, "21", key=key)) == (409, "key_reused")
    # The same key and quantities for another order are a different request.
    other = sent_order(("50", "310"))
    assert refusal(receive(other, "20", key=key))[0] in (409, 422)
    assert read(officer, other)["receipts"] == []

    key = uuid4().hex
    assert ok(inspect(first, "20", key=key)) == ok(inspect(first, "20", key=key))
    assert refusal(inspect(first, "20")) == (409, "already_inspected")
    assert on_hand(store, order["items"][0]["material_id"]) == "20"


def test_two_people_recording_the_same_delivery(sent_order, receive, officer, sign_in, pause_after):
    order = sent_order(("50", "310"))
    colleague = sign_in("Store/Warehouse Executive")
    pause_after(order_repository, "get")
    responses = together(lambda: receive(order, "50"), lambda: receive(order, "50", browser=colleague))
    assert sorted(response.status_code for response in responses) == [201, 422]
    refused = max(responses, key=lambda response: response.status_code)
    assert fields_of(refused) == {"items.0.quantity": "Nothing more is due."}
    assert line(read(officer, order)) == ("0", "0", "50", "0")


def test_two_inspections_at_once_add_stock_once(sent_order, receive, inspect, store, sign_in, pause_after, db):
    order = sent_order(("50", "310"))
    receipt = ok(receive(order, "50"))
    colleague = sign_in("Store/Warehouse Executive")
    pause_after(receipt_repository, "get")
    responses = together(lambda: inspect(receipt, "45"), lambda: inspect(receipt, "50", browser=colleague))
    assert sorted(response.status_code for response in responses) == [200, 409]
    accepted = min(responses, key=lambda response: response.status_code).json()["items"][0]
    assert on_hand(store, order["items"][0]["material_id"]) == accepted["accepted_quantity"]
    with db() as session:
        assert find_mismatches(session) == []


def test_two_orders_at_once_share_the_approved_quantity(
    approved, order_data, officer, sign_in, pause_after
):
    requisition = approved(("60", "310"))
    colleague = sign_in("Procurement Officer")
    data = order_data(requisition, ["40"])
    pause_after(order_repository, "ordered_by_line")
    responses = together(
        lambda: officer.post(ORDERS, json=data), lambda: colleague.post(ORDERS, json=data)
    )
    assert sorted(response.status_code for response in responses) == [201, 422]
    refused = max(responses, key=lambda response: response.status_code)
    assert fields_of(refused) == {"items.0.quantity": "Only 20 pcs are left to order."}


def test_a_delivery_and_a_cancellation_at_once(sent_order, receive, officer, pause_after):
    order = sent_order(("50", "310"))
    pause_after(order_repository, "get")
    delivery, cancellation = together(
        lambda: receive(order, "50"), lambda: end(officer, "cancel", order, "Found it cheaper")
    )
    outcome = (delivery.status_code, cancellation.status_code, read(officer, order)["status"])
    assert outcome in [(201, 409, "partially_received"), (409, 200, "cancelled")]


# Only what was approved


def test_an_order_stays_within_the_approval(approved, order_data, officer, new_supplier):
    requisition = approved(("60", "310"))
    too_many = officer.post(ORDERS, json=order_data(requisition, ["61"]))
    assert fields_of(too_many) == {"items.0.quantity": "Only 60 pcs are left to order."}
    too_expensive = officer.post(ORDERS, json=order_data(requisition, price="310.01"))
    assert "At most 310 was approved." in fields_of(too_expensive)["items.0.unit_price"]
    someone_else = officer.post(ORDERS, json=order_data(requisition, supplier_id=new_supplier()))
    assert "was approved from" in fields_of(someone_else)["items.0.quantity"]
    foreign = order_data(requisition)
    foreign["items"][0]["req_item_id"] = approved()["items"][0]["req_item_id"]
    assert fields_of(officer.post(ORDERS, json=foreign)) == {
        "items": "Choose lines of this requisition only."
    }
    twice = order_data(requisition, ["1"])
    twice["items"] *= 2
    assert fields_of(officer.post(ORDERS, json=twice)) == {"items": "List each line once"}
    # Cheaper is fine.
    order = ok(officer.post(ORDERS, json=order_data(requisition, price="300")))
    assert (order["total_value"], order["status"], order["version"]) == ("18000", "draft", 1)
    assert set(order["actions"]) == {"edit", "send", "cancel"}


def test_only_an_approved_requisition_can_be_ordered(
    approved, order_data, officer, new_material, supplier_id
):
    item = {"material_id": new_material()["material_id"], "quantity": "5", "estimated_unit_price": "10"}
    draft = ok(officer.post(REQUISITIONS, json={"justification": "Test", "items": [item]}))
    refused = officer.post(ORDERS, json=order_data(draft))
    assert refusal(refused) == (409, "not_approved")
    assert error_of(refused)["message"] == f"{draft['number']} is a draft, so nothing can be ordered."
    assert "order" not in draft["actions"]
    assert "order" in read_requisition(officer, approved())["actions"]


def test_a_line_without_a_supplier_may_go_to_anyone(approved, draft_order, new_supplier):
    requisition = approved(("10", "50"), supplier_id=None)
    chosen = new_supplier()
    assert draft_order(requisition, supplier_id=chosen)["supplier_id"] == chosen


def test_an_order_and_its_requisition_move_together(approved, draft_order, officer, order_data):
    requisition = approved(("60", "310"), ("10", "20"))
    assert [item["remaining_quantity"] for item in requisition["items"]] == ["60", "10"]
    first = draft_order(requisition, ["40", "0"])

    # A draft holds its quantity, but it is not an order yet.
    held = read_requisition(officer, requisition)
    assert (held["status"], [item["remaining_quantity"] for item in held["items"]]) == (
        "approved",
        ["20", "10"],
    )
    send(officer, first)
    assert read_requisition(officer, requisition)["status"] == "partly_ordered"
    second = send(officer, draft_order(held, ["20", "10"]))
    full = read_requisition(officer, requisition)
    assert (full["status"], "order" in full["actions"]) == ("ordered", False)
    assert refusal(officer.post(ORDERS, json=order_data(requisition, ["1", "0"]))) == (409, "not_approved")

    ok(end(officer, "cancel", second, "The supplier cannot deliver in time"))
    freed = read_requisition(officer, requisition)
    assert (freed["status"], [item["remaining_quantity"] for item in freed["items"]]) == (
        "partly_ordered",
        ["20", "10"],
    )
    found = ok(officer.get(ORDERS, params={"requisition_id": requisition["requisition_id"]}))["items"]
    assert [(each["number"], each["status"]) for each in found] == [
        (second["number"], "cancelled"),
        (first["number"], "sent"),
    ]


def test_a_higher_price_needs_a_new_approval(approved, approve, draft_order, officer):
    requisition = approved(("60", "310"))
    path = f"{REQUISITIONS}/{requisition['requisition_id']}"
    order = draft_order(requisition)
    reopened = ok(officer.post(f"{path}/revise"))
    assert reopened["status"] == "draft"
    # The old draft order may not slip through while the new price waits for approval.
    blocked = officer.post(f"{ORDERS}/{order['po_id']}/send", json={"version": order["version"]})
    assert refusal(blocked) == (409, "not_approved")

    item = {**requisition["items"][0], "estimated_unit_price": "340"}
    data = {"version": reopened["version"], "justification": "The price went up", "items": [item]}
    again = approve(ok(officer.put(path, json=data)))
    assert (again["status"], again["total_value"]) == ("approved", "20400")
    data = {**order, "expected_date": NEXT_WEEK}
    data["items"] = [{**order["items"][0], "unit_price": "340"}]
    changed = ok(officer.put(f"{ORDERS}/{order['po_id']}", json=data))
    assert (changed["version"], send(officer, changed)["status"]) == (2, "sent")


def test_a_draft_order_is_checked_again_when_it_is_sent(approved, approve, draft_order, officer):
    requisition = approved(("60", "310"))
    path = f"{REQUISITIONS}/{requisition['requisition_id']}"
    order = draft_order(requisition)
    reopened = ok(officer.post(f"{path}/revise"))
    item = {**requisition["items"][0], "quantity": "50"}
    data = {"version": reopened["version"], "justification": "Fewer are enough", "items": [item]}
    approve(ok(officer.put(path, json=data)))
    refused = officer.post(f"{ORDERS}/{order['po_id']}/send", json={"version": order["version"]})
    assert refusal(refused) == (409, "not_ready")
    code = order["items"][0]["material_code"]
    assert error_of(refused)["message"] == f"{code}: Only 50 pcs are left to order."


def test_revising_keeps_what_is_already_ordered(approved, approve, draft_order, officer):
    requisition = approved(("60", "310"), ("10", "20"))
    path = f"{REQUISITIONS}/{requisition['requisition_id']}"
    order = send(officer, draft_order(requisition, ["40", "0"]))
    reopened = ok(officer.post(f"{path}/revise"))

    def save(*items):
        data = {"version": reopened["version"], "justification": "Changed", "items": items}
        return officer.put(path, json=data)

    ordered, other = requisition["items"]
    code = ordered["material_code"]
    message = f"{code} is on an order, so its line has to stay. Lower its quantity instead."
    assert fields_of(save(other)) == {"items": message}
    message = "40 pcs are already ordered, so enter at least that."
    assert fields_of(save({**ordered, "quantity": "39"}, other)) == {"items.0.quantity": message}

    # The order goes on while the requisition waits, and does not pull it out of its draft.
    ok(end(officer, "cancel", order, "Wrong delivery address"))
    assert read_requisition(officer, requisition)["status"] == "draft"
    second = approve(ok(save({**ordered, "quantity": "40"})))
    assert (second["status"], second["items"][0]["remaining_quantity"]) == ("approved", "40")


@pytest.mark.parametrize("is_cancelled", [False, True])
def test_a_line_stays_even_if_its_order_was_never_sent(
    approved, draft_order, officer, is_cancelled
):
    requisition = approved(("60", "310"), ("10", "20"))
    order = draft_order(requisition, ["40", "0"])
    if is_cancelled:
        ok(end(officer, "cancel", order))
    path = f"{REQUISITIONS}/{requisition['requisition_id']}"
    reopened = ok(officer.post(f"{path}/revise"))
    data = {"version": reopened["version"], "justification": "Changed"}
    ordered, other = requisition["items"]
    message = f"{ordered['material_code']} is on an order, so its line has to stay. Lower its quantity instead."
    assert fields_of(officer.put(path, json={**data, "items": [other]})) == {"items": message}
    # Nothing was sent, so any quantity will do.
    changed = ok(officer.put(path, json={**data, "items": [{**ordered, "quantity": "1"}, other]}))
    assert changed["items"][0]["quantity"] == "1"


def test_approval_knows_what_was_ordered_before(approved, approve, draft_order, officer):
    requisition = approved(("60", "310"))
    send(officer, draft_order(requisition, ["40"]))
    path = f"{REQUISITIONS}/{requisition['requisition_id']}"
    reopened = ok(officer.post(f"{path}/revise"))
    data = {"version": reopened["version"], "justification": "40 are enough"}
    item = {**requisition["items"][0], "quantity": "40"}
    changed = ok(officer.put(path, json={**data, "items": [item]}))
    assert approve(changed)["status"] == "ordered"


# Stages


def test_an_order_is_cancelled_only_before_the_first_delivery(sent_order, receive, inspect, officer):
    order = sent_order(("50", "310"))
    assert "Cancel this order instead" in error_of(end(officer, "close", order, "x"))["message"]
    message = "Say why, so that others understand it later."
    assert fields_of(end(officer, "cancel", order)) == {"reason": message}
    receipt = ok(receive(order, "30"))
    assert refusal(end(officer, "cancel", order, "Too late")) == (409, "wrong_status")

    waiting = end(officer, "close", order, "They stopped making it")
    assert refusal(waiting) == (409, "not_inspected")
    assert "close" not in read(officer, order)["actions"]
    ok(inspect(receipt, "25"))
    assert fields_of(end(officer, "close", order)) == {"reason": message}
    closed = ok(end(officer, "close", order, "They stopped making it"))
    assert (closed["status"], closed["end_reason"]) == ("closed", "They stopped making it")
    assert refusal(receive(order, "5")) == (409, "wrong_status")
    assert refusal(end(officer, "cancel", order, "Again")) == (409, "wrong_status")

    # What did not come may be ordered again.
    requisition = read_requisition(officer, order)
    assert (requisition["status"], requisition["items"][0]["remaining_quantity"]) == ("partly_ordered", "25")


def test_a_draft_can_be_changed_and_dropped(approved, draft_order, order_data, officer, receive):
    requisition = approved(("60", "310"), ("10", "20"))
    order = draft_order(requisition)
    assert refusal(receive(order, "1")) == (409, "wrong_status")
    data = {**order_data(requisition, ["30", "0"]), "version": 1, "note": "Deliver before noon"}
    path = f"{ORDERS}/{order['po_id']}"
    changed = ok(officer.put(path, json=data))
    assert (changed["version"], changed["note"], changed["total_value"]) == (2, "Deliver before noon", "9300")
    # The line that stayed is the same row.
    assert changed["items"][0]["po_item_id"] == order["items"][0]["po_item_id"]
    assert refusal(officer.put(path, json=data)) == (409, "changed_meanwhile")
    assert refusal(officer.post(f"{path}/send", json={"version": 1})) == (409, "changed_meanwhile")
    # Saving the same again is not a change.
    assert ok(officer.put(path, json={**data, "version": 2}))["version"] == 2
    assert ok(end(officer, "cancel", order))["status"] == "cancelled"
    assert refusal(officer.put(path, json={**data, "version": 2})) == (409, "wrong_status")


def test_dates_must_make_sense(approved, order_data, draft_order, officer, receive, db):
    requisition = approved()
    past = str(date.today() - timedelta(days=2))
    refused = officer.post(ORDERS, json=order_data(requisition, expected_date=past))
    assert fields_of(refused) == {"expected_date": "This date has passed."}
    order = draft_order(requisition)
    with db() as session:
        session.get(PurchaseOrder, order["po_id"]).expected_date = date.today() - timedelta(days=2)
        session.commit()
    assert refusal(officer.post(f"{ORDERS}/{order['po_id']}/send", json={"version": 1})) == (409, "not_ready")
    with db() as session:
        session.get(PurchaseOrder, order["po_id"]).expected_date = date.today()
        session.commit()
    send(officer, order)
    future = str(date.today() + timedelta(days=2))
    assert fields_of(receive(order, "5", received_on=future)) == {"received_on": "This date is in the future."}
    ok(receive(order, "5", received_on=past))


def test_late_orders_can_be_listed(sent_order, officer, db):
    order, on_time = sent_order(), sent_order()
    assert not order["is_late"]
    with db() as session:
        session.get(PurchaseOrder, order["po_id"]).expected_date = date.today() - timedelta(days=3)
        session.commit()
    late = ok(officer.get(ORDERS, params={"late": True, "sort": "expected_date", "page_size": 100}))["items"]
    numbers = [each["number"] for each in late]
    assert order["number"] in numbers and on_time["number"] not in numbers
    assert all(each["is_late"] for each in late)
    ok(end(officer, "cancel", order, "Too late"))
    assert not read(officer, order)["is_late"]


# Deliveries


def test_a_delivery_is_checked(sent_order, receive, inspect, store, admin, warehouse_id):
    order = sent_order(("50", "310"))
    path = f"{ORDERS}/{order['po_id']}/receipts"
    assert fields_of(receive(order, "2.5")) == {
        "items.0.quantity": "Use a whole number, because this material is counted in pcs."
    }
    assert "items.0.quantity" in fields_of(receive(order, "-1"))
    assert "items" in fields_of(receive(order))
    elsewhere = sent_order()
    assert fields_of(receive({**elsewhere, "po_id": order["po_id"]}, "1")) == {
        "items": "Choose lines of this order only."
    }
    data = {"warehouse_id": warehouse_id, "received_on": TODAY, "items": []}
    assert fields_of(store.post(path, json=data)).keys() >= {"Idempotency-Key"}
    closed = ok(admin.post("/api/warehouses", json={"warehouse_code": unique("WH"), "warehouse_name": "Old"}))
    ok(admin.post(f"/api/warehouses/{closed['warehouse_id']}/deactivate"))
    assert "is deactivated" in fields_of(receive(order, "1", warehouse_id=closed["warehouse_id"]))["warehouse_id"]

    receipt = ok(receive(order, "50"))
    assert fields_of(inspect(receipt, "51")) == {"items.0.accepted_quantity": "Only 50 pcs arrived."}
    assert "items.0.accepted_quantity" in fields_of(inspect(receipt, "2.5"))
    assert fields_of(inspect(receipt, "45", reason=" ")) == {
        "items.0.reason": "Say what is wrong with the rejected goods."
    }
    assert refusal(store.get(f"{RECEIPTS}/999999999")) == (404, "not_found")
    assert refusal(store.get(f"{ORDERS}/999999999")) == (404, "not_found")


def test_a_small_over_delivery_is_allowed_only_by_the_setting(
    sent_order, receive, inspect, officer, store, set_over_receipt
):
    order = sent_order(("50", "310"), ("10.5", "70", "kg"))
    assert "items.0.quantity" in fields_of(receive(order, "51"))
    set_over_receipt("5")
    limits = [item["receivable_quantity"] for item in read(officer, order)["items"]]
    assert limits == ["52", "11.025"]  # 52.5 pieces do not exist.
    assert fields_of(receive(order, "53")) == {"items.0.quantity": "At most 52 pcs can be received."}
    ok(inspect(ok(receive(order, "52", "11")), "52", "11"))
    after = read(officer, order)
    assert (after["status"], line(after)) == ("received", ("52", "0", "0", "0"))
    assert on_hand(store, order["items"][0]["material_id"]) == "52"
    ok(end(officer, "close", order))
    # The extra 2 do not reduce what may still be ordered.
    requisition = read_requisition(officer, order)
    assert (requisition["status"], requisition["items"][0]["remaining_quantity"]) == ("ordered", "0")


def test_goods_are_accepted_even_if_the_material_was_deactivated_meanwhile(
    sent_order, receive, inspect, admin, store
):
    order = sent_order(("10", "310"))
    material_id = order["items"][0]["material_id"]
    receipt = ok(receive(order, "10"))
    ok(admin.post(f"/api/materials/{material_id}/deactivate"))
    ok(inspect(receipt, "10"))
    assert on_hand(store, material_id) == "10"


def test_history_cannot_be_rewritten(sent_order, receive, inspect, db):
    ok(inspect(ok(receive(sent_order(), "10")), "9"))
    for statement in (
        "UPDATE quality_inspections SET accepted_quantity = 10",
        "DELETE FROM quality_inspections",
        "UPDATE goods_receipt_items SET quantity = 1",
        "DELETE FROM goods_receipts",
        "DELETE FROM purchase_orders",
    ):
        with db() as session, pytest.raises(DatabaseError, match="ORA-(01031|41900)"):
            session.execute(text(statement))


# Who may do and see what


@pytest.mark.parametrize("role", ["Administrator", "Management Viewer"])
def test_some_roles_have_nothing_to_do_with_orders(as_role, sent_order, role):
    order, browser = sent_order(), as_role(role)
    for path in (ORDERS, f"{ORDERS}/{order['po_id']}", RECEIPTS):
        assert browser.get(path).status_code == 403


def test_each_role_does_its_own_part(
    sent_order, approved, order_data, receive, inspect, officer, store, planner, manager, finance
):
    order = sent_order(("50", "310"))
    data = order_data(approved())
    for browser in (store, planner, manager, finance):
        assert browser.post(ORDERS, json=data).status_code == 403
        assert end(browser, "cancel", order, "No").status_code == 403
        assert end(browser, "close", order, "No").status_code == 403
    for browser in (officer, planner, manager, finance):
        assert receive(order, "1", browser=browser).status_code == 403
        assert "receive" not in read(browser, order)["actions"]
    assert read(store, order)["actions"] == ["receive"]
    receipt = ok(receive(order, "10"))
    assert inspect(receipt, "10", browser=officer).status_code == 403


def test_prices_stay_hidden_from_store_and_planner(
    sent_order, officer, store, planner, manager, finance, admin
):
    order = sent_order(("50", "310"))
    for browser in (officer, manager, finance):
        seen = read(browser, order)
        assert (seen["total_value"], seen["items"][0]["unit_price"]) == ("15500", "310")
        assert ok(browser.get(f"{ORDERS}/{order['po_id']}/document"))["order"]["total_value"] == "15500"
    for browser in (store, planner):
        seen = read(browser, order)
        assert (seen["total_value"], seen["items"][0]["unit_price"], seen["items"][0]["value"]) == (None,) * 3
        listed = ok(browser.get(ORDERS, params={"search": order["number"]}))["items"]
        assert [(each["number"], each["total_value"]) for each in listed] == [(order["number"], None)]
        assert browser.get(f"{ORDERS}/{order['po_id']}/document").status_code == 403
    entries = ok(admin.get("/api/audit-logs", params={"entity_type": "purchase_order"}))["items"]
    created = next(
        entry for entry in entries if (entry["entity_name"], entry["action"]) == (order["number"], "created")
    )
    assert (created["after_data"]["unit_prices"], created["after_data"]["total_value"]) == ("hidden",) * 2


def test_the_audit_log_tells_the_story_of_an_order(sent_order, receive, inspect, officer, admin):
    order = sent_order(("50", "310"))
    receipt = ok(receive(order, "50"))
    ok(inspect(receipt, "45"))
    ok(end(officer, "close", order, "Enough for this year"))
    entries = ok(admin.get("/api/audit-logs", params={"page_size": 5}))["items"]
    story = [(entry["entity_type"], entry["action"], entry["entity_name"]) for entry in reversed(entries)]
    delivery = f"{receipt['number']} for {order['number']}"
    assert story == [
        ("purchase_order", "created", order["number"]),
        ("purchase_order", "sent", order["number"]),
        ("goods_receipt", "received", delivery),
        ("goods_receipt", "inspected", delivery),
        ("purchase_order", "closed", order["number"]),
    ]
    code = order["items"][0]["material_code"]
    assert entries[1]["after_data"] == {"items": [f"{code} 45 accepted, 5 rejected: Rust on the races"]}


def test_searching_orders_and_deliveries(sent_order, receive, store):
    order = sent_order()
    receipt = ok(receive(order, "5", delivery_note=unique("CH")))
    code, digits = order["items"][0]["material_code"], order["number"].removeprefix("PO-").lstrip("0")

    def found(path, **params):
        return [each["number"] for each in ok(store.get(path, params=params))["items"]]

    for search in (order["number"], f"po {digits}", code.lower()):
        assert found(ORDERS, search=search) == [order["number"]]
        assert found(RECEIPTS, search=search) == [receipt["number"]]
    assert order["number"] in found(ORDERS, search=order["supplier_name"][:16])
    assert found(RECEIPTS, search=receipt["delivery_note"].lower()) == [receipt["number"]]
    assert receipt["number"] in found(RECEIPTS, status="pending_inspection")
    assert receipt["number"] not in found(RECEIPTS, status="completed")
    assert found(ORDERS, search="No such supplier") == []


# The printed order and the settings


def test_the_printed_order_names_both_companies(admin, officer, new_supplier, approved, draft_order):
    before = ok(admin.get("/api/settings"))
    company = {"company_name": "Shivneri Pumps", "company_address": "MIDC Chakan, Pune"}
    ok(admin.put("/api/settings", json={**before, **company}))
    details = {
        "address": "MIDC Bhosari, Pune",
        "contact_person": "Anita Kale",
        "payment_terms": "30 days from invoice",
    }
    supplier = new_supplier(**details)
    order = draft_order(approved(supplier_id=supplier), supplier_id=supplier)
    document = ok(officer.get(f"{ORDERS}/{order['po_id']}/document"))
    assert (document["buyer"]["name"], document["buyer"]["address"]) == tuple(company.values())
    assert document["supplier"]["contact_person"] == "Anita Kale"
    assert document["payment_terms"] == "30 days from invoice"
    assert document["deliver_to"]["address"] == "Chakan"
    assert document["order"]["items"][0]["value"] == "18600"
    # Blank means not set.
    cleared = ok(admin.put("/api/settings", json={**company, "company_name": " "}))
    assert cleared == {"company_name": None, "company_address": "MIDC Chakan, Pune", "over_receipt_percent": "0"}
    ok(admin.put("/api/settings", json=before))


def test_only_the_administrator_changes_settings(admin, officer, store):
    current = ok(admin.get("/api/settings"))
    assert Decimal(current["over_receipt_percent"]) == 0
    for browser in (officer, store):
        assert browser.get("/api/settings").status_code == 403
        assert browser.put("/api/settings", json=current).status_code == 403
    for wrong in ("-1", "51", "a lot"):
        refused = admin.put("/api/settings", json={**current, "over_receipt_percent": wrong})
        assert "over_receipt_percent" in fields_of(refused)
