import re
from threading import Barrier, Thread

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DatabaseError

from app.core.permissions import PermissionCode
from app.models import AuditLog, Permission, User
from app.services import users
from scripts.create_admin import create_admin
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration

PUBLIC = {"/api/health", "/api/auth/login", "/api/auth/refresh", "/api/auth/logout"}
# Every role starts with the permission to ask the assistant. test_assistant.py checks what each may ask.
ANY_USER = {
    "/api/auth/me",
    "/api/analytics/dashboard",
    "/api/assistant",
    "/api/assistant/ask",
    "/api/settings/company",
}


def is_report(path):
    """What a Management Viewer is there for: the reports and the supplier scores."""
    is_for_buyers = path.startswith(("/api/analytics/reorder", "/api/analytics/price-increases"))
    return (path.startswith("/api/analytics/") and not is_for_buyers) or "/performance" in path


@pytest.fixture
def admin(sign_in):
    return sign_in("Administrator")


@pytest.fixture
def only_active_administrators(db, role_ids):
    """Deactivate every administrator except these."""

    def keep(*users):
        with db() as session:
            session.execute(
                update(User)
                .where(User.role_id == role_ids["Administrator"])
                .where(User.user_id.not_in([user.user_id for user in users]))
                .values(is_active=False)
            )
            session.commit()

    return keep


def endpoints(client):
    for path, methods in client.app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def fill_in(path):
    return re.sub(r"\{\w+\}", "1", path)


def error_of(response):
    return response.json()["error"]


def latest_audit(admin, **filters):
    return admin.get("/api/audit-logs", params={"page_size": 1, **filters}).json()["items"][0]


# Who may call what


def test_every_endpoint_except_the_public_ones_needs_a_login(client):
    protected = [(method, path) for method, path in endpoints(client) if path not in PUBLIC]
    assert protected
    for method, path in protected:
        response = client.request(method, fill_in(path))
        assert response.status_code == 401, (method, path)
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_viewer_gets_403_from_every_protected_endpoint_and_it_is_recorded(client, sign_in, admin):
    viewer = sign_in("Management Viewer")
    assert viewer.get("/api/auth/me").status_code == 200
    for method, path in endpoints(client):
        if path in PUBLIC | ANY_USER:
            continue
        response = viewer.request(method, fill_in(path))
        if is_report(path):
            assert (method, response.status_code) in {("GET", 200), ("GET", 404)}, path
            continue
        assert response.status_code == 403, (method, path)
        assert error_of(response)["code"] == "not_allowed"

    entry = latest_audit(admin, user_id=viewer.user.user_id, action="denied")
    assert set(entry["entity_id"].split(" or ")) <= set(PermissionCode)
    assert entry["after_data"]["request"].split()[0] in {"GET", "POST", "PATCH", "PUT"}


def test_deactivating_a_user_takes_effect_on_their_next_request(admin, sign_in):
    user = sign_in("Production Planner")
    assert user.get("/api/auth/me").status_code == 200
    assert admin.post(f"/api/users/{user.user.user_id}/deactivate").json()["is_active"] is False
    assert user.get("/api/auth/me").status_code == 401
    assert user.post("/api/auth/refresh").status_code == 401

    admin.post(f"/api/users/{user.user.user_id}/activate")
    assert user.post("/api/auth/refresh").status_code == 401, "old sessions must stay ended"


# Users


def test_create_find_and_page_through_users(admin, role_ids):
    for name in ("Asha Patil 100%", "asha patil 200", "Vikram Shinde"):
        response = admin.post(
            "/api/users",
            json={
                "name": f"  {name} ",
                "email": f"{name.split()[-1].strip('%').lower()}.{admin.user.user_id}@Example.com",
                "role_id": role_ids["Production Planner"],
                "password": PASSWORD,
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["name"] == name
        assert response.json()["email"].endswith("@example.com")
        assert PASSWORD not in response.text and "hash" not in response.text

    def names(**params):
        body = admin.get("/api/users", params=params).json()
        return [user["name"] for user in body["items"]], body["total"]

    assert names(search="ASHA") == (["Asha Patil 100%", "asha patil 200"], 2)
    assert names(search="asha", sort="-name", page_size=1, page=2) == (["Asha Patil 100%"], 2)
    assert names(search="100%") == (["Asha Patil 100%"], 1), "% must not act as a wildcard"
    assert names(search="asha", role_id=role_ids["Finance Manager"]) == ([], 0)
    assert names(search="asha", is_active=False) == ([], 0)


def test_an_email_can_be_used_once(admin, role_ids, add_user):
    taken = add_user()
    new = {"name": "B", "email": taken.email.upper(), "role_id": role_ids["Finance Manager"], "password": PASSWORD}
    other = add_user()
    for response in (
        admin.post("/api/users", json=new),
        admin.patch(f"/api/users/{other.user_id}", json={"email": taken.email}),
    ):
        assert response.status_code == 409
        assert error_of(response)["code"] == "email_taken"
        assert "email" in error_of(response)["fields"]


def test_invalid_fields_are_named(admin, role_ids):
    good = {"name": "A", "email": "a@b.co", "role_id": role_ids["Finance Manager"], "password": PASSWORD}
    for field, value in (("name", "   "), ("email", "not-an-email"), ("password", "short"), ("role_id", 999999)):
        response = admin.post("/api/users", json={**good, field: value})
        assert response.status_code == 422, field
        assert list(error_of(response)["fields"]) == [field]
    assert admin.patch(f"/api/users/{admin.user.user_id}", json={}).status_code == 422
    assert admin.patch("/api/users/999999", json={"name": "X"}).status_code == 404


def test_an_update_records_only_what_changed(admin, add_user, role_ids):
    user = add_user("Production Planner", name="Old Name")
    response = admin.patch(
        f"/api/users/{user.user_id}",
        json={"name": "New Name", "email": user.email, "role_id": role_ids["Procurement Officer"]},
    )
    assert response.json()["role_name"] == "Procurement Officer"
    entry = latest_audit(admin, entity_type="user")
    assert (entry["action"], entry["entity_name"]) == ("updated", "New Name")
    assert entry["user_id"] == admin.user.user_id
    assert entry["before_data"] == {"name": "Old Name", "role": "Production Planner"}
    assert entry["after_data"] == {"name": "New Name", "role": "Procurement Officer"}


def test_password_reset_replaces_the_password_and_ends_sessions(client, admin, sign_in):
    user = sign_in()
    new_password = "a brand new password"
    path = f"/api/users/{user.user.user_id}/password"
    assert admin.post(path, json={"password": new_password}).status_code == 204
    assert user.post("/api/auth/refresh").status_code == 401

    def log_in(password):
        return client.post("/api/auth/login", json={"email": user.user.email, "password": password}).status_code

    assert (log_in(PASSWORD), log_in(new_password)) == (401, 200)


def test_administrators_cannot_lock_themselves_out(admin, role_ids, only_active_administrators):
    me = f"/api/users/{admin.user.user_id}"
    assert error_of(admin.post(f"{me}/deactivate"))["code"] == "own_account"
    assert error_of(admin.patch(me, json={"role_id": role_ids["Finance Manager"]}))["code"] == "own_account"
    assert admin.patch(me, json={"role_id": role_ids["Administrator"], "name": "Same role"}).status_code == 200

    only_active_administrators(admin.user)
    path = f"/api/roles/{role_ids['Administrator']}/permissions"
    response = admin.put(path, json={"permissions": ["stock.view"]})
    assert (response.status_code, error_of(response)["code"]) == (409, "last_administrator")
    assert admin.get("/api/users").status_code == 200, "nothing may have changed"


def test_two_administrators_cannot_deactivate_each_other_at_once(
    sign_in, only_active_administrators, pause_after
):
    one, two = sign_in("Administrator"), sign_in("Administrator")
    only_active_administrators(one.user, two.user)
    pause_after(users, "require_an_administrator")  # After counting administrators, before saving.
    start, codes = Barrier(2), []

    def deactivate(actor, target):
        start.wait()
        codes.append(actor.post(f"/api/users/{target.user.user_id}/deactivate").status_code)

    threads = [Thread(target=deactivate, args=pair) for pair in ((one, two), (two, one))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [200, 409]
    assert sorted(b.get("/api/auth/me").status_code for b in (one, two)) == [200, 401]


# Roles


def test_permission_names_in_code_and_database_match(db):
    with db() as session:
        assert set(session.scalars(select(Permission.code))) == set(PermissionCode)


def test_starting_permissions_keep_system_and_business_control_apart(admin):
    roles = {role["role_name"]: set(role["permissions"]) for role in admin.get("/api/roles").json()}
    assert len(roles) == 7
    assert roles["Management Viewer"] == {"supplier.view_scores", "spend.view", "assistant.ask"}
    assert not roles["Administrator"] & {
        "stock.move",
        "requisition.approve",
        "requisition.approve_high_value",
        "purchase_order.manage",
    }
    assert not roles["Procurement Officer"] & {"requisition.approve", "requisition.approve_high_value"}
    assert len(admin.get("/api/permissions").json()) == len(PermissionCode)


def test_changing_a_role_takes_effect_at_once_and_is_recorded(admin, sign_in, role_ids):
    finance = sign_in("Finance Manager")
    path = f"/api/roles/{role_ids['Finance Manager']}/permissions"
    original = finance.get("/api/auth/me").json()["permissions"]
    assert finance.get("/api/audit-logs").status_code == 403

    changed = [code for code in original if code != "assistant.ask"] + ["audit.view"]
    assert admin.put(path, json={"permissions": changed}).status_code == 200
    assert finance.get("/api/audit-logs").status_code == 200
    entry = latest_audit(admin, entity_type="role")
    assert entry["entity_name"] == "Finance Manager"
    assert entry["before_data"] == {"removed": ["assistant.ask"]}
    assert entry["after_data"] == {"added": ["audit.view"]}

    admin.put(path, json={"permissions": original})
    assert finance.get("/api/audit-logs").status_code == 403
    assert admin.put(path, json={"permissions": ["make.coffee"]}).status_code == 422
    assert admin.put("/api/roles/999/permissions", json={"permissions": []}).status_code == 404


# Audit log


@pytest.mark.parametrize(
    ("privilege", "sql"),
    [("UPDATE", "UPDATE audit_logs SET action = 'x'"), ("DELETE", "DELETE FROM audit_logs")],
)
def test_the_api_cannot_rewrite_the_audit_log(db, privilege, sql):
    with db() as session, pytest.raises(DatabaseError, match=f"missing {privilege} privilege"):
        session.execute(text(sql))


def test_the_audit_log_never_holds_passwords(db, admin, add_user):
    user = add_user()
    admin.post(f"/api/users/{user.user_id}/password", json={"password": "a brand new password"})
    with db() as session:
        entries = session.scalars(select(AuditLog)).all()
    everything = " ".join(str((entry.before_data, entry.after_data)) for entry in entries)
    assert PASSWORD not in everything and "brand new" not in everything and "$argon2" not in everything


def test_audit_entries_can_be_filtered_by_time(admin):
    now = latest_audit(admin)["created_at"]
    assert now.endswith("Z")
    ahead = admin.get("/api/audit-logs", params={"created_from": "2999-01-01T00:00:00Z"}).json()
    assert (ahead["items"], ahead["total"]) == ([], 0)
    before = admin.get("/api/audit-logs", params={"created_before": now, "page_size": 100}).json()
    assert all(entry["created_at"] < now for entry in before["items"])
    assert admin.get("/api/audit-logs", params={"created_from": "2999-01-01T00:00:00"}).status_code == 422


# First administrator


def test_the_script_creates_an_administrator_who_can_sign_in(client, db, admin):
    email = f"first.{admin.user.user_id}@example.com"
    with db() as session:
        create_admin(session, "First Admin", email.upper(), PASSWORD)
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert "system.manage" in response.json()["user"]["permissions"]
