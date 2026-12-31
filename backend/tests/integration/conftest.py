"""Point the app and the migrations at the test schema, never at development data."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import BACKEND, MigrationSettings, Settings
from app.main import create_app
from app.models import Role
from app.schemas.users import UserCreate
from app.services.users import create_user
from scripts.setup_database import TEST_APP, TEST_OWNER

PASSWORD = "correct horse battery"
REQUISITIONS = "/api/procurement/requisitions"
ORDERS = "/api/procurement/purchase-orders"
RECEIPTS = "/api/procurement/receipts"
NEXT_WEEK = str(date.today() + timedelta(days=7))
TODAY = str(date.today())


def unique(prefix):
    return f"{prefix}-{uuid4().hex[:10]}".upper()


def error_of(response):
    return response.json()["error"]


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


def together(*calls):
    """Run the calls at the same time and return their responses."""
    with ThreadPoolExecutor(len(calls)) as pool:
        return [future.result() for future in [pool.submit(call) for call in calls]]


@pytest.fixture(scope="session")
def app_settings():
    return Settings(db_app_user=TEST_APP, db_owner_user=TEST_OWNER)


@pytest.fixture(scope="session")
def alembic_config():
    config = Config(BACKEND / "alembic.ini")
    config.attributes["settings"] = MigrationSettings(db_owner_user=TEST_OWNER, db_app_user=TEST_APP)
    return config


@pytest.fixture(scope="session")
def migrated_schema(alembic_config):
    """Start every run with empty tables."""
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


@pytest.fixture(scope="session")
def client(app_settings, migrated_schema):
    # https, because the refresh cookie is only sent over a secure connection.
    with TestClient(create_app(app_settings), base_url="https://testserver") as client:
        yield client


@pytest.fixture(scope="session")
def db(client):
    """Open a database session as the app user: with db() as session"""
    return client.app.state.session_factory


@pytest.fixture
def pause_after(monkeypatch):
    """Make a function wait before it returns, so requests sent together really do overlap.

    Without this, a missing row lock can go unnoticed because one request finishes first.
    """

    def slow_down(module, name, seconds=0.3):
        original = getattr(module, name)

        def slow(*args, **kwargs):
            result = original(*args, **kwargs)
            time.sleep(seconds)
            return result

        monkeypatch.setattr(module, name, slow)

    return slow_down


@pytest.fixture(scope="session")
def role_ids(db):
    with db() as session:
        return {role.role_name: role.role_id for role in session.scalars(select(Role))}


@pytest.fixture
def add_user(db, role_ids):
    """Create a user with an unused email. Returns the email and the user."""

    def add(role_name="Management Viewer", name="Test User"):
        data = UserCreate(
            name=name,
            email=f"{uuid4().hex}@example.com",
            role_id=role_ids[role_name],
            password=PASSWORD,
        )
        with db() as session:
            return create_user(session, actor_id=None, data=data)

    return add


@pytest.fixture
def sign_in(client, add_user):
    """Create a user with this role, sign in, and return a browser that sends the token."""

    def sign_in_as(role_name="Management Viewer"):
        user = add_user(role_name)
        # Not entered as a context manager: that would close the shared connection pool.
        browser = TestClient(client.app, base_url="https://testserver")
        response = browser.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
        assert response.status_code == 200, response.text
        browser.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        browser.user = user
        return browser

    return sign_in_as


@pytest.fixture(scope="module")
def browsers(client):
    """Signed-in users by role, created once for this file."""
    return {}


@pytest.fixture
def as_role(browsers, sign_in):
    def get(role):
        if role not in browsers:
            browsers[role] = sign_in(role)
        return browsers[role]

    return get


@pytest.fixture
def admin(as_role):
    return as_role("Administrator")


@pytest.fixture
def planner(as_role):
    return as_role("Production Planner")


@pytest.fixture
def officer(as_role):
    return as_role("Procurement Officer")


@pytest.fixture
def manager(as_role):
    return as_role("Procurement Manager")


@pytest.fixture
def finance(as_role):
    return as_role("Finance Manager")


@pytest.fixture
def store(as_role):
    return as_role("Store/Warehouse Executive")


@pytest.fixture
def new_material(admin):
    def create(**changes):
        data = {
            "material_code": unique("MAT"),
            "material_name": "Test bearing",
            "category": "Bearings",
            "unit": "pcs",
            "standard_cost": "180.50",
            **changes,
        }
        response = admin.post("/api/materials", json=data)
        assert response.status_code == 201, response.text
        return response.json()

    return create


@pytest.fixture
def new_warehouse(admin):
    def create():
        data = {"warehouse_code": unique("WH"), "warehouse_name": "Test"}
        return ok(admin.post("/api/warehouses", json=data))["warehouse_id"]

    return create


@pytest.fixture
def new_supplier(officer):
    def create(**details):
        data = {"name": f"{unique('Shivneri')} Seals", **details}
        return ok(officer.post("/api/suppliers", json=data))["supplier_id"]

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
def approve(officer, manager, finance):
    """Submit a draft requisition and approve every step."""

    def run(requisition):
        path = f"/api/procurement/requisitions/{requisition['requisition_id']}"
        current = ok(officer.post(f"{path}/submit", json={"version": requisition["version"]}))
        for browser in (manager, finance):
            if current["waiting_for"]:
                current = ok(browser.post(f"{path}/approve", json={"version": current["version"]}))
        return current

    return run


# From an approved requisition to inspected goods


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
def supplier_id(shared, new_supplier):
    if "supplier_id" not in shared:
        shared["supplier_id"] = new_supplier()
    return shared["supplier_id"]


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
