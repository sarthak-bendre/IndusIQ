"""Every failure must use the same error format."""

import oracledb
import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.core.errors import REQUEST_ID_HEADER, SAFE_HEADERS, AppError
from app.main import create_app


class Line(BaseModel):
    quantity: int


class Order(BaseModel):
    lines: list[Line]


@pytest.fixture
def client(make_settings):
    app = create_app(make_settings(request_size_limit=1000))

    @app.post("/orders")
    def create_order(order: Order):
        return order

    def add_failing_route(path, error):
        @app.get(path)
        def fail():
            raise error

    @app.post("/files")
    async def read_file(request: Request):
        return len(await request.body())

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


@pytest.mark.parametrize("path", ["/orders", "/files", "/api/auth/login"])
@pytest.mark.parametrize("announces_its_size", [True, False])
def test_a_request_that_is_too_large_is_refused_unread(client, path, announces_its_size):
    in_parts = (b"x" * 100 for _ in range(50))  # Sent without saying how much is to come.
    content = b"x" * 5000 if announces_its_size else in_parts
    response = client.post(path, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert read_error(response)["message"] == "The request is too large."
    assert client.post("/files", content=b"x" * 1000).json() == 1000


@pytest.mark.parametrize("path", ["/api/health", "/conflict", "/bug", "/lost", "/api/nothing-here"])
def test_the_browser_keeps_no_answer(client, path):
    headers = client.get(path).headers
    assert {name: headers[name] for name in SAFE_HEADERS} == SAFE_HEADERS


def test_each_request_gets_its_own_id(client):
    ids = {client.get("/bug").headers[REQUEST_ID_HEADER] for _ in range(3)}
    assert len(ids) == 3


def test_health_reports_a_stopped_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == {"status": "down", "response_ms": None}
