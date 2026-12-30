"""Point the app and the migrations at the test schema, never at development data."""

import time
from concurrent.futures import ThreadPoolExecutor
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
