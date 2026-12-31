import pytest

from app.core.errors import AppError
from app.main import create_app
from app.services import login_limit
from app.services.login_limit import WRONG_CREDENTIALS, FailedLogins

OFFICE, HOME = "203.0.113.7", "198.51.100.9"


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(login_limit, "monotonic", lambda: now[0])
    return now


def fail(limit, address, code=WRONG_CREDENTIALS):
    with pytest.raises(AppError) as caught, limit.attempt(address):
        raise AppError(code, "No")
    return caught.value


def test_an_address_is_blocked_until_its_oldest_failure_is_old_enough(clock):
    limit = FailedLogins(limit=3, minutes=15)
    for _ in range(3):
        assert fail(limit, OFFICE).code == WRONG_CREDENTIALS
        clock[0] += 60
    blocked = fail(limit, OFFICE)
    assert (blocked.status_code, blocked.code) == (429, "too_many_attempts")
    assert blocked.headers["Retry-After"] == str(12 * 60)
    assert "12 min" in blocked.message
    assert fail(limit, HOME).code == WRONG_CREDENTIALS, "other addresses are not affected"

    clock[0] += 12 * 60
    with limit.attempt(OFFICE):
        pass


def test_only_wrong_passwords_count(clock):
    limit = FailedLogins(limit=1, minutes=15)
    for _ in range(5):
        with limit.attempt(OFFICE):
            pass
        fail(limit, OFFICE, code="too_many_attempts")
        with pytest.raises(RuntimeError), limit.attempt(OFFICE):
            raise RuntimeError("The database is off")
    assert fail(limit, OFFICE).code == WRONG_CREDENTIALS


def test_attempts_at_the_same_moment_cannot_pass_the_limit(clock):
    limit = FailedLogins(limit=1, minutes=15)
    with limit.attempt(OFFICE):
        assert fail(limit, OFFICE).code == "too_many_attempts"


def test_old_addresses_are_forgotten(clock):
    limit = FailedLogins(limit=3, minutes=15)
    for number in range(100):
        fail(limit, f"10.0.0.{number}")
    clock[0] += 15 * 60
    fail(limit, HOME)
    assert list(limit._times) == [HOME]


def test_several_processes_share_the_limit(make_settings):
    """Each counts for itself, so each allows its part. Together that is the limit, rounded up."""
    app = create_app(make_settings(login_address_limit=50, web_concurrency=3))
    assert app.state.failed_logins.limit == 17
