"""Every failure must use the same error format."""

import oracledb
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.core.config import Settings
from app.core.errors import REQUEST_ID_HEADER, AppError
from app.main import create_app


class Line(BaseModel):
    quantity: int


class Order(BaseModel):
    lines: list[Line]


@pytest.fixture
def client():
    app = create_app(
        Settings(
            _env_file=None,
            db_dsn="localhost:1/NONE",
            db_app_user="nobody",
            db_app_password="unused",
            db_owner_user="nobody",
        )
    )

    @app.post("/orders")
    def create_order(order: Order):
        return order

    def add_failing_route(path, error):
        @app.get(path)
        def fail():
            raise error

    add_failing_route("/conflict", AppError("not_enough_stock", "Only 5 left.", fields={"quantity": "Too high"}))
    add_failing_route("/bug", RuntimeError("secret detail"))
    add_failing_route("/lost", OperationalError("SELECT 1", {}, oracledb.OperationalError("DPY-6005")))
    add_failing_route("/pool", PoolTimeoutError("pool is full"))
    add_failing_route("/duplicate", IntegrityError("INSERT", {}, oracledb.IntegrityError("ORA-00001")))
    return TestClient(app, raise_server_exceptions=False)


def read_error(response):
    assert set(response.json()) == {"error"}
    error = response.json()["error"]
    assert set(error) == {"code", "message", "fields", "request_id"}
    assert error["request_id"] == response.headers[REQUEST_ID_HEADER]
    return error


def test_broken_business_rule(client):
    response = client.get("/conflict")
    error = read_error(response)
    assert response.status_code == 409
    assert (error["code"], error["message"]) == ("not_enough_stock", "Only 5 left.")
    assert error["fields"] == {"quantity": "Too high"}


def test_invalid_field_is_named_by_its_path(client):
    response = client.post("/orders", json={"lines": [{"quantity": 1}, {"quantity": "many"}]})
    assert response.status_code == 422
    assert list(read_error(response)["fields"]) == ["lines.1.quantity"]


def test_broken_json(client):
    response = client.post("/orders", content="{", headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert read_error(response)["code"] == "malformed_request"


def test_unknown_address_and_wrong_method(client):
    assert read_error(client.get("/api/nothing-here"))["code"] == "not_found"
    response = client.post("/api/health")
    assert read_error(response)["code"] == "method_not_allowed"
    assert "GET" in response.headers["Allow"]


@pytest.mark.parametrize("path", ["/lost", "/pool"])
def test_lost_database(client, path):
    response = client.get(path)
    assert response.status_code == 503
    assert read_error(response)["code"] == "database_unavailable"


@pytest.mark.parametrize("path", ["/bug", "/duplicate"])
def test_unexpected_errors_reveal_nothing(client, path):
    response = client.get(path)
    assert response.status_code == 500
    assert read_error(response)["code"] == "internal_error"
    assert "secret detail" not in response.text and "ORA-" not in response.text


def test_each_request_gets_its_own_id(client):
    ids = {client.get("/bug").headers[REQUEST_ID_HEADER] for _ in range(3)}
    assert len(ids) == 3


def test_health_reports_a_stopped_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == {"status": "down", "response_ms": None}
