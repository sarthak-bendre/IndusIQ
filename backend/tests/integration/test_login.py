from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.auth import COOKIE
from app.db.types import utc_now
from app.models import AuditLog, RefreshToken
from app.services import auth
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration


def log_in(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def refresh_with(client, token):
    """Send this refresh token, whatever the browser currently holds."""
    browser = TestClient(client.app, base_url="https://testserver")
    return browser.post("/api/auth/refresh", headers={"Cookie": f"{COOKIE}={token}"})


def test_wrong_password_unknown_email_and_inactive_user_look_the_same(client, sign_in, add_user):
    active, inactive = add_user(), add_user()
    sign_in("Administrator").post(f"/api/users/{inactive.user_id}/deactivate")

    answers = [
        log_in(client, active.email, "wrong password"),
        log_in(client, f"{uuid4().hex}@example.com"),
        log_in(client, inactive.email),
    ]
    assert [answer.status_code for answer in answers] == [401, 401, 401]
    assert {(a.json()["error"]["code"], a.json()["error"]["message"]) for a in answers} == {
        ("wrong_credentials", "The email or password is not correct.")
    }
    assert not any("set-cookie" in answer.headers for answer in answers)


def test_login_returns_the_user_and_a_protected_cookie(client, add_user):
    user = add_user("Finance Manager")
    response = log_in(client, user.email.upper())
    body = response.json()
    assert body["user"]["role_name"] == "Finance Manager"
    assert "spend.view" in body["user"]["permissions"]
    assert body["expires_in"] == 15 * 60

    cookie = response.headers["set-cookie"]
    for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/auth", f"Max-Age={7 * 24 * 3600}"):
        assert part in cookie
    assert "password" not in response.text


def test_access_token_holds_only_the_user_id_and_expiry(client, add_user):
    user = add_user()
    token = log_in(client, user.email).json()["access_token"]
    payload = jwt.decode(token, options={"verify_signature": False})
    assert set(payload) == {"sub", "exp"}
    assert payload["sub"] == str(user.user_id)
    assert 14 * 60 < payload["exp"] - utc_now().timestamp() <= 15 * 60


def test_only_our_unexpired_tokens_are_accepted(client, app_settings, add_user):
    user = add_user()
    secret = app_settings.jwt_secret.get_secret_value()
    soon, past = utc_now() + timedelta(minutes=5), utc_now() - timedelta(seconds=1)
    sub = str(user.user_id)
    bad_tokens = {
        "expired": jwt.encode({"sub": sub, "exp": past}, secret, algorithm="HS256"),
        "other key": jwt.encode({"sub": sub, "exp": soon}, "y" * 64, algorithm="HS256"),
        "unsigned": jwt.encode({"sub": sub, "exp": soon}, None, algorithm="none"),
        "no expiry": jwt.encode({"sub": sub}, secret, algorithm="HS256"),
        "no such user": jwt.encode({"sub": "999999999", "exp": soon}, secret, algorithm="HS256"),
        "nonsense": "abc",
    }
    for name, token in bad_tokens.items():
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401, name
    good = jwt.encode({"sub": sub, "exp": soon}, secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {good}"}).status_code == 200


def test_refresh_token_is_stored_only_as_a_hash(client, db, add_user):
    user = add_user()
    token = log_in(client, user.email).cookies[COOKIE]
    with db() as session:
        stored = session.scalar(select(RefreshToken).where(RefreshToken.user_id == user.user_id))
    assert len(stored.token_hash) == 64 and stored.token_hash != token


def test_refresh_gives_a_new_pair_and_reusing_the_old_token_ends_the_session(client, db, add_user):
    user = add_user()
    first = log_in(client, user.email).cookies[COOKIE]
    answer = refresh_with(client, first)
    second = answer.cookies[COOKIE]
    assert answer.status_code == 200 and second != first
    assert answer.json()["user"]["user_id"] == user.user_id

    other_session = log_in(client, user.email).cookies[COOKIE]
    assert refresh_with(client, first).status_code == 401
    assert refresh_with(client, second).status_code == 401, "the whole session must end"
    assert refresh_with(client, other_session).status_code == 200, "other sessions must not"

    with db() as session:
        actions = session.scalars(
            select(AuditLog.action).where(AuditLog.user_id == user.user_id, AuditLog.entity_type == "user")
        ).all()
    assert actions.count("session_ended") == 1


def test_one_refresh_token_sent_several_times_at_once_works_once(client, add_user, pause_after):
    token = log_in(client, add_user().email).cookies[COOKIE]
    pause_after(auth.users, "get_with_permissions")  # After reading the token, before marking it used.
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda _: refresh_with(client, token).status_code, range(4)))
    assert codes == [200, 401, 401, 401]


def test_expired_refresh_token_is_refused(client, db, add_user):
    user = add_user()
    token = log_in(client, user.email).cookies[COOKIE]
    with db() as session:
        stored = session.scalar(select(RefreshToken).where(RefreshToken.user_id == user.user_id))
        stored.expires_at = utc_now() - timedelta(seconds=1)
        session.commit()
    assert refresh_with(client, token).status_code == 401


def test_logout_ends_the_session_and_clears_the_cookie(client, sign_in):
    browser = sign_in()
    token = browser.cookies[COOKIE]
    response = browser.post("/api/auth/logout")
    assert response.status_code == 204
    assert COOKIE not in browser.cookies
    assert refresh_with(client, token).status_code == 401
    assert browser.post("/api/auth/logout").status_code == 204


def test_five_failures_in_a_row_block_the_email_even_with_the_right_password(client, add_user):
    user, neighbour = add_user(), add_user()
    unknown = f"{uuid4().hex}@example.com"
    for email in (user.email, unknown):
        assert [log_in(client, email, "wrong").status_code for _ in range(5)] == [401] * 5
        blocked = log_in(client, email)
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "too_many_attempts"
        assert 0 < int(blocked.headers["Retry-After"]) <= 15 * 60
    assert log_in(client, neighbour.email).status_code == 200


def test_a_successful_login_starts_the_count_again(client, add_user):
    email = add_user().email
    for _ in range(2):
        assert [log_in(client, email, "wrong").status_code for _ in range(4)] == [401] * 4
        assert log_in(client, email).status_code == 200


def test_the_block_ends_after_the_time_limit(client, db, app_settings, add_user):
    email = add_user().email
    for _ in range(5):
        log_in(client, email, "wrong")
    later = app_settings.model_copy(update={"login_attempt_minutes": 0})
    with db() as session:
        assert auth.log_in(session, later, email, PASSWORD).access_token


def test_many_guesses_at_once_cannot_pass_the_limit(client, add_user):
    email = add_user().email
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: log_in(client, email, "wrong").status_code, range(16)))
    assert codes.count(401) == 5
    assert codes.count(429) == 11
