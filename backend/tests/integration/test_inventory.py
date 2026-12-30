import random
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DatabaseError

from app.models import Inventory, StockMovement
from app.repositories import inventory as repository
from app.services import inventory as service
from tests.integration.conftest import error_of, unique

pytestmark = pytest.mark.integration


@pytest.fixture
def store(as_role):
    return as_role("Store/Warehouse Executive")


@pytest.fixture
def new_warehouse(admin):
    def create():
        response = admin.post("/api/warehouses", json={"warehouse_code": unique("WH"), "warehouse_name": "Test"})
        return response.json()["warehouse_id"]

    return create


@pytest.fixture
def act(store):
    """Send one stock action: act("issues", material, warehouse_id=1, quantity="5")"""

    def send(action, material_id, key=None, browser=store, **data):
        return browser.post(
            f"/api/inventory/{action}",
            json={"material_id": material_id, "reason": "Test", **data},
            headers={"Idempotency-Key": key or uuid4().hex},
        )

    return send


@pytest.fixture
def stocked(new_material, new_warehouse, act):
    """A material with stock in one warehouse. Returns both IDs."""

    def create(quantity="10", **material):
        material_id, warehouse_id = new_material(**material)["material_id"], new_warehouse()
        response = act("receipts", material_id, warehouse_id=warehouse_id, quantity=quantity)
        assert response.status_code == 201, response.text
        return material_id, warehouse_id

    return create


@pytest.fixture
def on_hand(store):
    """The balance of a material by warehouse ID."""

    def read(material_id):
        rows = store.get(f"/api/materials/{material_id}/stock").json()["warehouses"]
        return {row["warehouse_id"]: row["quantity_on_hand"] for row in rows}

    return read


def together(*calls):
    """Run the calls at the same time and return their responses."""
    with ThreadPoolExecutor(len(calls)) as pool:
        return [future.result() for future in [pool.submit(call) for call in calls]]


# The phase gate: simultaneous issues cannot make stock negative; movements equal the balance


def test_two_simultaneous_issues_cannot_take_the_same_stock(stocked, act, on_hand, pause_after):
    material_id, warehouse_id = stocked("10")
    pause_after(repository, "lock_balance")  # So the second really arrives while the first is working.

    def take_seven():
        return act("issues", material_id, warehouse_id=warehouse_id, quantity="7")

    responses = together(take_seven, take_seven)
    assert sorted(response.status_code for response in responses) == [201, 409]
    refused = next(response for response in responses if response.status_code == 409)
    assert error_of(refused)["code"] == "not_enough_stock"
    assert error_of(refused)["message"].startswith("Only 3 pcs available in WH-")
    assert on_hand(material_id) == {warehouse_id: "3"}


def test_a_crowd_takes_exactly_what_is_there(stocked, act, on_hand):
    material_id, warehouse_id = stocked("20")
    issue = lambda: act("issues", material_id, warehouse_id=warehouse_id, quantity="3")  # noqa: E731
    codes = [response.status_code for response in together(*[issue] * 8)]
    assert (codes.count(201), codes.count(409)) == (6, 2)
    assert on_hand(material_id) == {warehouse_id: "2"}


def test_movements_add_up_after_many_mixed_actions(db, stocked, new_warehouse, act):
    """Transfers run in both directions at once, which would deadlock without a fixed lock order."""
    material_id, first = stocked("50", unit="kg")
    second = new_warehouse()
    choose = random.Random(4)

    def random_action():
        quantity = str(Decimal(choose.randint(1, 20_000)) / 1000)
        source, target = choose.sample([first, second], 2)
        action = choose.choice(["receipts", "issues", "transfers", "transfers"])
        if action == "transfers":
            places = {"from_warehouse_id": source, "to_warehouse_id": target}
        else:
            places = {"warehouse_id": source}
        return lambda: act(action, material_id, quantity=quantity, **places)

    responses = together(*[random_action() for _ in range(40)])
    codes = {response.status_code for response in responses}
    assert codes <= {201, 409}, [response.text for response in responses if response.status_code >= 500]
    assert sum(response.status_code == 201 for response in responses) > 10

    with db() as session:
        assert repository.find_mismatches(session) == []
        for balance in repository.balances_of_material(session, material_id):
            last = session.scalar(
                select(StockMovement.balance_after)
                .where(
                    StockMovement.material_id == material_id,
                    StockMovement.warehouse_id == balance.warehouse_id,
                )
                .order_by(StockMovement.movement_id.desc())
                .limit(1)
            )
            assert last == balance.quantity_on_hand


def test_the_check_notices_a_balance_changed_behind_its_back(db, stocked):
    material_id, warehouse_id = stocked()
    with db() as session:
        session.execute(
            update(Inventory).where(Inventory.material_id == material_id).values(quantity_on_hand=11)
        )
        assert repository.find_mismatches(session) == [(material_id, warehouse_id)]


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE stock_movements SET quantity = 1",
        "DELETE FROM stock_movements",
        "DELETE FROM inventory",
        "DELETE FROM idempotency_keys",
    ],
)
def test_the_database_refuses_to_rewrite_history(db, statement):
    with db() as session, pytest.raises(DatabaseError, match="missing (UPDATE|DELETE) privilege"):
        session.execute(text(statement))


def test_the_database_itself_refuses_negative_stock(db, stocked):
    material_id, _ = stocked()
    with db() as session, pytest.raises(DatabaseError, match="CK_INVENTORY_QUANTITY"):
        session.execute(
            update(Inventory).where(Inventory.material_id == material_id).values(quantity_on_hand=-1)
        )


# First stock of a material


def test_two_first_receipts_at_once_share_one_balance(new_material, new_warehouse, act, on_hand, pause_after):
    material_id, warehouse_id = new_material()["material_id"], new_warehouse()
    pause_after(repository, "warehouses_with_balance", seconds=0.2)
    receive = lambda: act("receipts", material_id, warehouse_id=warehouse_id, quantity="5")  # noqa: E731
    assert [response.status_code for response in together(receive, receive)] == [201, 201]
    assert on_hand(material_id) == {warehouse_id: "10"}


def test_the_unit_cannot_change_once_there_is_stock(admin, stocked):
    material_id, _ = stocked()
    response = admin.patch(f"/api/materials/{material_id}", json={"unit": "kg"})
    assert (response.status_code, error_of(response)["code"]) == (409, "unit_in_use")


def test_the_unit_cannot_change_while_the_first_stock_arrives(
    admin, new_material, new_warehouse, act, pause_after
):
    material_id, warehouse_id = new_material()["material_id"], new_warehouse()
    pause_after(service, "check_whole", seconds=0.6)
    with ThreadPoolExecutor() as pool:
        receiving = pool.submit(act, "receipts", material_id, warehouse_id=warehouse_id, quantity="5")
        time.sleep(0.3)
        changed = admin.patch(f"/api/materials/{material_id}", json={"unit": "kg"})
    assert (receiving.result().status_code, changed.status_code) == (201, 409)


# The same request twice


def test_a_repeated_request_changes_nothing_and_returns_the_first_result(stocked, act, on_hand):
    material_id, warehouse_id = stocked("10")
    key = uuid4().hex
    first = act("issues", material_id, key, warehouse_id=warehouse_id, quantity="6")
    # Written differently, and no longer possible as a new request: only 4 are left.
    again = act("issues", material_id, key, warehouse_id=warehouse_id, quantity="6.0")
    assert (first.status_code, again.status_code) == (201, 201)
    assert first.json() == again.json()
    assert on_hand(material_id) == {warehouse_id: "4"}


def test_a_double_click_counts_once(stocked, act, on_hand, pause_after):
    material_id, warehouse_id = stocked("10")
    pause_after(repository, "lock_balance")
    key = uuid4().hex
    click = lambda: act("issues", material_id, key, warehouse_id=warehouse_id, quantity="3")  # noqa: E731
    first, second = together(click, click)
    assert first.status_code == 201, first.text
    assert first.json() == second.json()
    assert on_hand(material_id) == {warehouse_id: "7"}


def test_a_used_key_with_other_values_is_refused(stocked, act, on_hand):
    material_id, warehouse_id = stocked("10")
    key = uuid4().hex
    act("issues", material_id, key, warehouse_id=warehouse_id, quantity="1")
    for action, quantity in (("issues", "2"), ("receipts", "1")):
        response = act(action, material_id, key, warehouse_id=warehouse_id, quantity=quantity)
        assert (response.status_code, error_of(response)["code"]) == (409, "key_reused")
    assert on_hand(material_id) == {warehouse_id: "9"}


def test_a_refused_request_can_be_corrected_and_sent_with_the_same_key(stocked, act):
    material_id, warehouse_id = stocked("10")
    key = uuid4().hex
    assert act("issues", material_id, key, warehouse_id=warehouse_id, quantity="11").status_code == 409
    assert act("issues", material_id, key, warehouse_id=warehouse_id, quantity="10").status_code == 201


def test_a_key_is_required(store):
    response = store.post("/api/inventory/issues", json={})
    assert response.status_code == 422
    assert "Idempotency-Key" in error_of(response)["fields"]


# Each action


def test_a_transfer_writes_two_linked_movements(store, stocked, new_warehouse, act, on_hand):
    material_id, source = stocked("10")
    target = new_warehouse()
    response = act(
        "transfers", material_id, from_warehouse_id=source, to_warehouse_id=target, quantity="4", reference="Slip 7"
    )
    out, into = response.json()["movements"]
    assert (out["movement_type"], out["quantity"], out["balance_after"]) == ("transfer_out", "-4", "6")
    assert (into["movement_type"], into["quantity"], into["balance_after"]) == ("transfer_in", "4", "4")
    assert out["other_warehouse_code"] == into["warehouse_code"]
    assert into["other_warehouse_code"] == out["warehouse_code"]
    assert on_hand(material_id) == {source: "6", target: "4"}

    listed = store.get("/api/inventory/movements", params={"material_id": material_id}).json()["items"]
    assert listed[:2] == [into, out]


def test_a_refused_transfer_changes_neither_warehouse(stocked, new_warehouse, act, on_hand):
    material_id, source = stocked("10")
    places = {"from_warehouse_id": source, "to_warehouse_id": new_warehouse()}
    assert act("transfers", material_id, quantity="11", **places).status_code == 409
    places["to_warehouse_id"] = source
    response = act("transfers", material_id, quantity="1", **places)
    assert (response.status_code, list(error_of(response)["fields"])) == (422, ["to_warehouse_id"])
    assert on_hand(material_id) == {source: "10"}


def test_a_count_sets_the_balance_and_records_the_difference(stocked, act, on_hand):
    material_id, warehouse_id = stocked("10")

    def count(counted, expected):
        return act(
            "adjustments",
            material_id,
            warehouse_id=warehouse_id,
            counted_quantity=counted,
            expected_quantity=expected,
        )

    (movement,) = count("8", expected="10").json()["movements"]
    assert (movement["movement_type"], movement["quantity"], movement["balance_after"]) == ("adjustment", "-2", "8")
    assert error_of(count("8", expected="8"))["code"] == "no_difference"

    response = count("9", expected="10")
    assert (response.status_code, error_of(response)["code"]) == (409, "stock_changed")
    assert "It is now 8 pcs" in error_of(response)["message"]
    assert count("0", expected="8").status_code == 201
    assert on_hand(material_id) == {warehouse_id: "0"}


@pytest.mark.parametrize(
    ("quantity", "unit", "accepted"),
    [
        ("2.5", "kg", True),
        ("0.001", "kg", True),
        ("2.5", "pcs", False),
        ("0.0001", "kg", False),
        ("0", "pcs", False),
        ("-1", "pcs", False),
        ("1000000000", "pcs", False),
        ("NaN", "kg", False),
    ],
)
def test_which_quantities_are_accepted(new_material, new_warehouse, act, quantity, unit, accepted):
    material_id, warehouse_id = new_material(unit=unit)["material_id"], new_warehouse()
    response = act("receipts", material_id, warehouse_id=warehouse_id, quantity=quantity)
    assert response.status_code == (201 if accepted else 422), response.text
    if not accepted:
        assert list(error_of(response)["fields"]) == ["quantity"]


def test_unknown_records_and_a_missing_reason_are_named(stocked, act):
    material_id, warehouse_id = stocked()
    good = {"warehouse_id": warehouse_id, "quantity": "1"}
    for changes, field in (
        ({"warehouse_id": 999_999}, "warehouse_id"),
        ({"reason": "  "}, "reason"),
        ({"material_id": 999_999}, "material_id"),
    ):
        response = act("receipts", **{"material_id": material_id, **good, **changes})
        assert (response.status_code, list(error_of(response)["fields"])) == (422, [field])


def test_deactivated_records_can_be_emptied_but_not_filled(admin, stocked, new_warehouse, act):
    material_id, closing = stocked("10")
    target = new_warehouse()
    into = {"from_warehouse_id": target, "to_warehouse_id": closing}
    out = {"from_warehouse_id": closing, "to_warehouse_id": target}
    act("transfers", material_id, quantity="2", **out)

    admin.post(f"/api/warehouses/{closing}/deactivate")
    for response in (
        act("receipts", material_id, warehouse_id=closing, quantity="1"),
        act("transfers", material_id, quantity="1", **into),
    ):
        assert (response.status_code, error_of(response)["code"]) == (409, "inactive")

    admin.post(f"/api/materials/{material_id}/deactivate")
    assert act("transfers", material_id, quantity="3", **out).status_code == 201
    assert act("issues", material_id, warehouse_id=closing, quantity="5").status_code == 201
    response = act("receipts", material_id, warehouse_id=target, quantity="1")
    assert list(error_of(response)["fields"]) == ["material_id"]


# Reading


def test_lists_can_be_searched_and_filtered(store, stocked, act):
    code = unique("FIND")
    material_id, warehouse_id = stocked("10", material_code=code)
    act("issues", material_id, warehouse_id=warehouse_id, quantity="10", reference=f"Job {code}")
    other_id, _ = stocked("5")

    def balances(**params):
        body = store.get("/api/inventory", params=params).json()
        return [(row["material_id"], row["quantity_available"]) for row in body["items"]]

    assert balances(search=code.lower()) == [(material_id, "0")]
    assert balances(search=code, in_stock=True) == []
    assert balances(warehouse_id=warehouse_id, in_stock=False) == [(material_id, "0")]

    def movements(**params):
        body = store.get("/api/inventory/movements", params=params).json()
        return [(row["movement_type"], row["quantity"]) for row in body["items"]]

    assert movements(search=code) == [("issue", "-10"), ("receipt", "10")]
    assert movements(search=f"job {code}") == [("issue", "-10")]
    assert movements(material_id=other_id) == [("receipt", "5")]
    assert movements(warehouse_id=warehouse_id, movement_type="receipt") == [("receipt", "10")]
    assert movements(material_id=other_id, created_from="2099-01-01T00:00:00Z") == []
    assert movements(material_id=other_id, created_before="2099-01-01T00:00:00Z") == [("receipt", "5")]


def test_a_material_shows_its_total_and_whether_it_is_low(store, stocked, new_material, new_warehouse, act):
    material_id, first = stocked("20", safety_stock="25")
    stock = store.get(f"/api/materials/{material_id}/stock").json()
    assert (stock["quantity_on_hand"], stock["is_below_safety_stock"]) == ("20", True)
    act("receipts", material_id, warehouse_id=new_warehouse(), quantity="5")
    stock = store.get(f"/api/materials/{material_id}/stock").json()
    assert (stock["quantity_on_hand"], stock["quantity_available"]) == ("25", "25")
    assert (stock["is_below_safety_stock"], len(stock["warehouses"])) == (False, 2)

    unused = new_material()["material_id"]
    stock = store.get(f"/api/materials/{unused}/stock").json()
    assert (stock["quantity_on_hand"], stock["warehouses"]) == ("0", [])
    assert store.get("/api/materials/999999/stock").status_code == 404


def test_only_warehouse_staff_move_stock(as_role, stocked, act):
    material_id, warehouse_id = stocked()
    for role in (
        "Administrator",
        "Production Planner",
        "Procurement Officer",
        "Procurement Manager",
        "Finance Manager",
    ):
        browser = as_role(role)
        assert browser.get("/api/inventory").status_code == 200, role
        response = act("issues", material_id, browser=browser, warehouse_id=warehouse_id, quantity="1")
        assert response.status_code == 403, role


def test_each_action_is_in_the_audit_log(admin, store, stocked, new_warehouse, act):
    code = unique("LOG")
    material_id, source = stocked("10", material_code=code)
    act("transfers", material_id, from_warehouse_id=source, to_warehouse_id=new_warehouse(), quantity="4")
    act("issues", material_id, warehouse_id=source, quantity="1", reason="Used in production")

    params = {"entity_type": "stock", "user_id": store.user.user_id, "page_size": 3}
    issued, moved, received = admin.get("/api/audit-logs", params=params).json()["items"]
    assert [entry["action"] for entry in (received, moved, issued)] == ["received", "transferred", "issued"]
    assert issued["entity_name"].startswith(f"{code} in WH-")
    assert issued["after_data"] == {"quantity": "-1 pcs", "reason": "Used in production"}
    assert moved["entity_name"].startswith(f"{code} from WH-") and " to WH-" in moved["entity_name"]
    assert moved["after_data"]["quantity"] == "4 pcs"
