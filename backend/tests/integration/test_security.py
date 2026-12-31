"""What the security review of phase 11 found or proved, so that it stays that way."""

import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.access import get_current_user
from app.api.assistant import get_llm
from app.core.permissions import PermissionCode
from app.schemas.auth import CurrentUser
from tests.fake_llm import FakeLlm
from tests.integration.conftest import ORDERS, PASSWORD, RECEIPTS, REQUISITIONS, error_of, ok, refusal

pytestmark = pytest.mark.integration

TOO_LARGE = "9" * 140
STRANGE = ("\0", "'; DROP TABLE users; --", "%_\\", TOO_LARGE, "-1", "0001-01-01", "9999-12-31")
MONEY = re.compile(r"price|cost|amount|value|spend|spent")


def endpoints(client, *methods):
    for path, operations in client.app.openapi()["paths"].items():
        for method, operation in operations.items():
            if not methods or method.upper() in methods:
                yield method.upper(), path, operation.get("parameters", [])


# Login


def test_one_password_cannot_be_tried_on_every_account(client, add_user, monkeypatch):
    monkeypatch.setattr(client.app.state.failed_logins, "limit", 5)
    attacker = TestClient(client.app, base_url="https://testserver", client=("203.0.113.7", 5000))

    def log_in(browser, email, password="Password@1234"):
        return browser.post("/api/auth/login", json={"email": email, "password": password})

    user = add_user()
    for _ in range(6):
        assert log_in(attacker, user.email, PASSWORD).status_code == 200, "successful logins do not count"
    for _ in range(5):
        assert log_in(attacker, f"{uuid4().hex}@example.com").status_code == 401
    blocked = log_in(attacker, user.email, PASSWORD)
    assert refusal(blocked) == (429, "too_many_attempts")
    assert 0 < int(blocked.headers["Retry-After"]) <= 15 * 60
    colleague = TestClient(client.app, base_url="https://testserver", client=("198.51.100.9", 5000))
    assert log_in(colleague, user.email, PASSWORD).status_code == 200


# Strange input


def test_strange_values_never_crash_an_endpoint(client, monkeypatch):
    """As someone who may do everything, so that no permission check hides a crash."""
    everything = CurrentUser(
        user_id=1, name="Test", email="test@example.com", role_name="All", permissions=list(PermissionCode)
    )
    monkeypatch.setitem(client.app.dependency_overrides, get_current_user, lambda: everything)
    monkeypatch.setitem(client.app.dependency_overrides, get_llm, FakeLlm)
    browser = TestClient(client.app, base_url="https://testserver", raise_server_exceptions=False)
    crashes, tried = [], 0
    for method, path, parameters in endpoints(client):
        ids = {each["name"]: "1" for each in parameters if each["in"] == "path"}
        requests = [({**ids, name: TOO_LARGE}, None) for name in ids]
        if method == "GET":
            names = [each["name"] for each in parameters if each["in"] == "query"]
            requests += [(ids, {name: strange}) for name in names for strange in STRANGE]
        for path_values, query in requests:
            tried += 1
            response = browser.request(method, path.format(**path_values), params=query)
            if response.status_code >= 500:
                crashes.append((method, path, query, error_of(response)["code"]))
    assert tried > 500
    assert not crashes


def test_a_number_beyond_oracle_is_refused_everywhere(act, warehouse_id, store):
    for response in (
        store.get(f"/api/materials/{TOO_LARGE}"),
        store.get("/api/inventory/movements", params={"material_id": TOO_LARGE}),
        act("issues", int(TOO_LARGE), warehouse_id=warehouse_id, quantity="1"),
    ):
        assert refusal(response) == (422, "validation_error")
        assert error_of(response)["message"] == "A number is too large."


@pytest.mark.parametrize("name", ["from", "to"])
def test_reports_begin_in_the_year_2000(finance, name):
    response = finance.get("/api/analytics/procurement", params={name: "0001-01-01"})
    assert response.status_code == 422
    assert error_of(response)["fields"] == {name: "Choose a day after 1999."}


# What nobody should read


def test_errors_for_the_log_do_not_contain_the_values(db):
    values = {"name": "Asha Patil", "email": "asha@example.com", "hash": "$argon2id$secret"}
    query = text("INSERT INTO users (name, email, password_hash, role_id) VALUES (:name, :email, :hash, 0)")
    with db() as session, pytest.raises(IntegrityError) as caught:
        session.execute(query, values)
    assert not [value for value in values.values() if value in str(caught.value)]


def amounts_in(value, path=""):
    """Every filled field with a name like price or amount, however deep."""
    if isinstance(value, dict):
        for name, inner in value.items():
            is_plain = not isinstance(inner, (dict, list, bool)) and inner is not None
            if is_plain and MONEY.search(name):
                yield f"{path}{name}"
            yield from amounts_in(inner, f"{path}{name}.")
    elif isinstance(value, list):
        for inner in value:
            yield from amounts_in(inner, path)


def test_store_and_planner_never_receive_an_amount(
    client, store, planner, finance, sent_order, receive, new_product_plan
):
    """Reads every page, also those that a later phase adds."""
    order = sent_order()
    receipt = ok(receive(order, "10"))
    line = order["items"][0]
    plan = new_product_plan(line["material_id"], "2", 30)
    ids = {
        "requisition_id": order["requisition_id"],
        "po_id": order["po_id"],
        "receipt_id": receipt["receipt_id"],
        "material_id": line["material_id"],
        "supplier_id": order["supplier_id"],
        "product_id": plan["product_id"],
        "plan_id": plan["plan_id"],
        "bom_id": plan["bom_id"],
    }

    def read_everything(browser):
        opened, amounts = set(), set()
        for _, path, _ in endpoints(client, "GET"):
            response = browser.get(path.format(**ids))
            if response.status_code == 200 and "json" in response.headers["Content-Type"]:
                opened.add(path)
                amounts |= {f"{path} {field}" for field in amounts_in(response.json())}
        return opened, amounts

    for browser in (store, planner):
        opened, amounts = read_everything(browser)
        assert {f"{ORDERS}/{{po_id}}", f"{RECEIPTS}/{{receipt_id}}", "/api/inventory"} <= opened
        assert not amounts
    _, amounts = read_everything(finance)
    assert f"{ORDERS}/{{po_id}} items.unit_price" in amounts, "the search must be able to find amounts"
    assert f"{REQUISITIONS}/{{requisition_id}} items.estimated_unit_price" in amounts
