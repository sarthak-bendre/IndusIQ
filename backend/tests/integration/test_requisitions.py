from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.repositories import requisitions as repository
from app.services import requisitions as service
from tests.integration.conftest import error_of, together, unique

pytestmark = pytest.mark.integration

PATH = "/api/procurement/requisitions"
MANAGER = "Procurement Manager"
FINANCE = "Finance Manager"


@pytest.fixture
def planner(as_role):
    return as_role("Production Planner")


@pytest.fixture
def officer(as_role):
    return as_role("Procurement Officer")


@pytest.fixture
def manager(as_role):
    return as_role(MANAGER)


@pytest.fixture
def finance(as_role):
    return as_role(FINANCE)


@pytest.fixture
def new_supplier(officer):
    def create():
        response = officer.post("/api/suppliers", json={"name": f"{unique('Shivneri')} Seals"})
        assert response.status_code == 201, response.text
        return response.json()["supplier_id"]

    return create


@pytest.fixture
def draft(officer, new_material):
    """One line whose value is quantity times price. Returns the requisition."""

    def create(quantity="60", price="2000", browser=officer, material_id=None, **changes):
        line = {"material_id": material_id or new_material()["material_id"], "quantity": quantity}
        if price is not None:
            line["estimated_unit_price"] = price
        data = {"justification": "Below the safety stock", "items": [line], **changes}
        response = browser.post(PATH, json=data)
        assert response.status_code == 201, response.text
        return response.json()

    return create


@pytest.fixture
def submitted(draft, officer):
    def create(**values):
        return ok(act(officer, "submit", draft(**values)))

    return create


@pytest.fixture
def change_role(admin, role_ids):
    def change(user, role):
        response = admin.patch(f"/api/users/{user.user_id}", json={"role_id": role_ids[role]})
        assert response.status_code == 200, response.text

    return change


def act(browser, action, requisition, **data):
    """Send an action for the version that this requisition shows."""
    path = f"{PATH}/{requisition['requisition_id']}/{action}"
    return browser.post(path, json={"version": requisition["version"], **data})


def ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def read(browser, requisition):
    return ok(browser.get(f"{PATH}/{requisition['requisition_id']}"))


def edit(browser, requisition, **changes):
    """Send the requisition back as the page does, with these changes."""
    fields = ("material_id", "quantity", "estimated_unit_price", "preferred_supplier_id")
    data = {
        "version": requisition["version"],
        "justification": requisition["justification"],
        "needed_by": requisition["needed_by"],
        "items": [{field: item[field] for field in fields} for item in requisition["items"]],
        **changes,
    }
    return browser.put(f"{PATH}/{requisition['requisition_id']}", json=data)


def refusal(response):
    return response.status_code, error_of(response)["code"]


def steps(requisition):
    return [(step["role_name"], step["decision"]) for step in requisition["approvals"]]


def is_waiting_for(browser, requisition):
    found = ok(browser.get(PATH, params={"waiting_for_me": True, "page_size": 100}))["items"]
    return requisition["requisition_id"] in [each["requisition_id"] for each in found]


# The gate: a high-value request needs two approvals, and nobody approves their own.


def test_a_high_value_requisition_needs_two_approvals(submitted, manager, finance):
    requisition = submitted(quantity="60", price="2000")
    assert requisition["total_value"] == "120000"
    assert steps(requisition) == [(MANAGER, "pending"), (FINANCE, "waiting")]
    assert is_waiting_for(manager, requisition) and not is_waiting_for(finance, requisition)

    # Finance cannot go first.
    early = act(finance, "approve", requisition)
    assert refusal(early) == (403, "not_your_step")
    assert error_of(early)["message"] == "This requisition is waiting for the Procurement Manager."

    after_one = ok(act(manager, "approve", requisition, comment="Needed for the January orders"))
    assert after_one["status"] == "submitted"
    assert after_one["waiting_for"] == FINANCE
    assert not is_waiting_for(manager, requisition) and is_waiting_for(finance, requisition)
    assert refusal(act(manager, "approve", requisition)) == (403, "not_your_step")

    after_two = ok(act(finance, "approve", requisition))
    assert after_two["status"] == "approved"
    assert after_two["waiting_for"] is None
    assert steps(after_two) == [(MANAGER, "approved"), (FINANCE, "approved")]
    assert after_two["approvals"][0]["comment"] == "Needed for the January orders"
    assert after_two["approvals"][0]["approver_name"] == "Test User"
    assert after_two["approvals"][1]["decided_at"]
    assert refusal(act(finance, "approve", requisition)) == (409, "wrong_status")


@pytest.mark.parametrize(
    ("quantity", "price", "roles"),
    [
        ("50", "2000", [MANAGER]),
        ("1", "100000.0001", [MANAGER, FINANCE]),
        # Rounds to nothing, but still needs someone to agree.
        ("0.001", "0.0001", [MANAGER]),
    ],
)
def test_the_value_decides_how_many_approvals(draft, new_material, officer, quantity, price, roles):
    material_id = new_material(unit="kg")["material_id"]
    requisition = draft(quantity=quantity, price=price, material_id=material_id)
    assert requisition["steps_if_submitted"] == roles
    assert [role for role, _ in steps(ok(act(officer, "submit", requisition)))] == roles


def test_nobody_approves_what_they_raised(draft, sign_in, change_role, manager):
    raiser = sign_in("Procurement Officer")
    requisition = ok(act(raiser, "submit", draft(browser=raiser)))
    assert act(raiser, "approve", requisition).status_code == 403

    # Even after becoming the approver.
    change_role(raiser.user, MANAGER)
    refused = act(raiser, "approve", requisition)
    assert refusal(refused) == (403, "own_requisition")
    assert refusal(act(raiser, "reject", requisition, comment="No")) == (403, "own_requisition")
    seen = read(raiser, requisition)
    assert seen["blocked_reason"] == error_of(refused)["message"]
    assert "decide" not in seen["actions"]
    assert not is_waiting_for(raiser, requisition)

    assert "decide" in read(manager, requisition)["actions"]
    assert ok(act(manager, "approve", requisition))["waiting_for"] == FINANCE


def test_nobody_approves_what_they_sent_for_someone_else(draft, planner, sign_in, change_role):
    sender = sign_in("Procurement Officer")
    requisition = ok(act(sender, "submit", draft(browser=planner, price=None)))
    change_role(sender.user, MANAGER)
    assert refusal(act(sender, "approve", requisition)) == (403, "own_requisition")
    assert not is_waiting_for(sender, requisition)


def test_one_person_cannot_give_both_approvals(submitted, sign_in, change_role, finance):
    approver = sign_in(MANAGER)
    requisition = submitted()
    ok(act(approver, "approve", requisition))
    change_role(approver.user, FINANCE)
    assert refusal(act(approver, "approve", requisition)) == (403, "own_requisition")
    assert not is_waiting_for(approver, requisition)
    assert ok(act(finance, "approve", requisition))["status"] == "approved"


@pytest.mark.parametrize("role", ["Administrator", "Production Planner", "Store/Warehouse Executive"])
def test_other_roles_cannot_decide(as_role, submitted, role):
    requisition = submitted()
    assert refusal(act(as_role(role), "approve", requisition)) == (403, "not_allowed")
    assert refusal(act(as_role(role), "reject", requisition, comment="No")) == (403, "not_allowed")


# At the same time


def test_two_managers_at_once_count_as_one_approval(submitted, sign_in, finance, pause_after):
    first, second = sign_in(MANAGER), sign_in(MANAGER)
    requisition = submitted()
    pause_after(repository, "approvals_of")  # Between reading the step and deciding it.
    responses = together(
        lambda: act(first, "approve", requisition), lambda: act(second, "approve", requisition)
    )
    assert sorted(response.status_code for response in responses) == [200, 403]
    assert steps(read(finance, requisition)) == [(MANAGER, "approved"), (FINANCE, "pending")]


def test_approve_and_reject_at_once_give_one_decision(submitted, sign_in, officer, pause_after):
    first, second = sign_in(MANAGER), sign_in(MANAGER)
    requisition = submitted(quantity="1")
    pause_after(repository, "approvals_of")  # Between reading the step and deciding it.
    approval, rejection = together(
        lambda: act(first, "approve", requisition),
        lambda: act(second, "reject", requisition, comment="Too early"),
    )
    assert sorted([approval.status_code, rejection.status_code]) == [200, 409]
    expected = "approved" if approval.status_code == 200 else "rejected"
    assert read(officer, requisition)["status"] == expected
    assert steps(read(officer, requisition)) == [(MANAGER, expected)]


def test_two_edits_at_once_do_not_overwrite_each_other(draft, officer, sign_in, pause_after):
    requisition = draft()
    colleague = sign_in("Procurement Officer")
    pause_after(service, "_lock")
    responses = together(
        lambda: edit(officer, requisition, justification="From the first"),
        lambda: edit(colleague, requisition, justification="From the second"),
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    refused = max(responses, key=lambda response: response.status_code)
    assert error_of(refused)["code"] == "changed_meanwhile"


def test_a_decision_needs_the_version_the_approver_saw(submitted, officer, manager):
    seen = submitted()
    ok(act(manager, "reject", seen, comment="Ask for less"))
    ok(officer.post(f"{PATH}/{seen['requisition_id']}/revise"))
    again = ok(edit(officer, read(officer, seen), items=[{**seen["items"][0], "quantity": "9000"}]))
    ok(act(officer, "submit", again))
    # This page still shows the first attempt.
    assert refusal(act(manager, "approve", seen)) == (409, "changed_meanwhile")


# From draft to decision


def test_a_rejected_requisition_is_revised_and_sent_again(submitted, officer, planner, manager, finance):
    requisition = submitted()
    assert act(manager, "reject", requisition).status_code == 422
    assert act(manager, "reject", requisition, comment="  ").status_code == 422
    rejected = ok(act(manager, "reject", requisition, comment="Buy half now"))
    assert rejected["status"] == "rejected"
    assert steps(rejected) == [(MANAGER, "rejected"), (FINANCE, "not_needed")]
    assert not is_waiting_for(finance, requisition)
    assert read(officer, requisition)["actions"] == ["revise"]
    assert read(planner, requisition)["actions"] == []

    # It has to become a draft before it can change.
    assert refusal(edit(officer, rejected)) == (409, "wrong_status")
    path = f"{PATH}/{requisition['requisition_id']}/revise"
    assert planner.post(path).status_code == 403
    assert ok(officer.post(path))["status"] == "draft"
    assert refusal(officer.post(path)) == (409, "wrong_status")

    half = ok(edit(officer, read(officer, requisition), items=[{**requisition["items"][0], "quantity": "30"}]))
    again = ok(act(officer, "submit", half))
    # One approval is enough now, and the first answer is still there.
    assert steps(again) == [(MANAGER, "pending"), (MANAGER, "rejected"), (FINANCE, "not_needed")]
    assert again["approvals"][1]["comment"] == "Buy half now"
    assert ok(act(manager, "approve", again))["status"] == "approved"


def test_a_submitted_requisition_cannot_change(submitted, officer, new_supplier):
    requisition = submitted()
    assert refusal(edit(officer, requisition, justification="Something else")) == (409, "wrong_status")
    assert refusal(act(officer, "submit", requisition)) == (409, "wrong_status")
    item = requisition["items"][0]["req_item_id"]
    quotation = {"supplier_id": new_supplier(), "unit_price": "1", "lead_time_days": 1}
    path = f"{PATH}/{requisition['requisition_id']}/items/{item}/quotations"
    assert refusal(officer.post(path, json=quotation)) == (409, "wrong_status")


def test_a_planner_raises_and_procurement_completes(planner, officer, sign_in, draft, new_supplier):
    requisition = draft(browser=planner, price=None)
    assert requisition["actions"] == ["edit"]
    assert read(sign_in("Production Planner"), requisition)["actions"] == []
    other_planner = sign_in("Production Planner")
    assert refusal(edit(other_planner, requisition)) == (403, "not_allowed")

    supplier_id = new_supplier()
    line = {**requisition["items"][0], "estimated_unit_price": "150", "preferred_supplier_id": supplier_id}
    priced = ok(edit(officer, read(officer, requisition), items=[line]))
    assert priced["total_value"] == "9000"

    # The planner sees no price, and saving does not throw it away.
    seen = read(planner, requisition)
    assert seen["total_value"] is None
    assert seen["items"][0]["estimated_unit_price"] is None
    assert seen["items"][0]["value"] is None
    ok(edit(planner, seen, items=[{**line, "estimated_unit_price": None, "quantity": "10"}]))
    assert read(officer, requisition)["total_value"] == "1500"
    refused = edit(planner, read(planner, requisition), items=[{**line, "estimated_unit_price": "1"}])
    assert error_of(refused)["fields"] == {"items.0.estimated_unit_price": "Your role cannot set prices."}


def test_an_empty_price_is_estimated(officer, planner, draft, new_material, new_supplier):
    material_id, supplier_id = new_material(standard_cost="180.50")["material_id"], new_supplier()
    offer = {"material_id": material_id, "unit_price": "168", "lead_time_days": 4}
    offer |= {"min_order_quantity": "1", "pack_size": "1"}
    ok(officer.post(f"/api/suppliers/{supplier_id}/materials", json=offer))

    requisition = draft(quantity="2", price=None, material_id=material_id)
    assert requisition["items"][0]["estimated_unit_price"] == "180.5"
    line = {"material_id": material_id, "quantity": "2", "preferred_supplier_id": supplier_id}
    assert ok(edit(officer, requisition, items=[line]))["total_value"] == "336"

    free = draft(browser=planner, price=None, material_id=new_material(standard_cost="0")["material_id"])
    refused = act(planner, "submit", free)
    assert refusal(refused) == (409, "not_ready")
    assert "Ask Procurement to add one first." in error_of(refused)["message"]


# Quotations


def test_quotations_are_compared_and_one_is_chosen(draft, officer, planner, manager, new_supplier):
    requisition = draft(quantity="50", price="180")
    path = f"{PATH}/{requisition['requisition_id']}"
    quotations = f"{path}/items/{requisition['items'][0]['req_item_id']}/quotations"
    slow, fast = new_supplier(), new_supplier()
    first = {"supplier_id": slow, "unit_price": "168", "lead_time_days": 14, "reference": "Q-118"}
    first |= {"min_order_quantity": "100", "valid_until": str(date.today() + timedelta(days=30))}
    ok(officer.post(quotations, json=first))
    second = {"supplier_id": fast, "unit_price": "196", "lead_time_days": 5}
    item = ok(officer.post(quotations, json=second))["items"][0]

    # The cheapest comes first.
    assert [(q["unit_price"], q["value"], q["is_chosen"]) for q in item["quotations"]] == [
        ("168", "8400", False),
        ("196", "9800", False),
    ]
    assert item["quotations"][0]["reference"] == "Q-118"
    assert refusal(officer.post(quotations, json=second)) == (409, "already_added")

    cheap, quick = (q["quotation_id"] for q in item["quotations"])
    chosen = ok(officer.post(f"{path}/quotations/{quick}/choose"))
    assert chosen["total_value"] == "9800"
    assert chosen["items"][0]["preferred_supplier_id"] == fast
    assert [q["is_chosen"] for q in chosen["items"][0]["quotations"]] == [False, True]

    # A new price for the chosen one counts at once. For the other it does not.
    changed = {"unit_price": "190", "lead_time_days": 5}
    assert ok(officer.put(f"{path}/quotations/{quick}", json=changed))["total_value"] == "9500"
    ok(officer.put(f"{path}/quotations/{cheap}", json={**changed, "unit_price": "170"}))
    assert read(officer, requisition)["total_value"] == "9500"

    seen = read(planner, requisition)["items"][0]["quotations"]
    assert {(q["unit_price"], q["value"]) for q in seen} == {(None, None)}
    assert [q["is_chosen"] for q in seen] == [False, True]
    for browser in (planner, manager):
        assert browser.post(f"{path}/quotations/{cheap}/choose").status_code == 403
        assert browser.delete(f"{path}/quotations/{cheap}").status_code == 403
    left = ok(officer.delete(f"{path}/quotations/{cheap}"))["items"][0]["quotations"]
    assert [q["quotation_id"] for q in left] == [quick]
    assert officer.delete(f"{path}/quotations/{cheap}").status_code == 404


def test_a_line_that_stays_keeps_its_quotations(draft, officer, new_material, new_supplier):
    requisition = draft()
    line = requisition["items"][0]
    quotations = f"{PATH}/{requisition['requisition_id']}/items/{line['req_item_id']}/quotations"
    ok(officer.post(quotations, json={"supplier_id": new_supplier(), "unit_price": "9", "lead_time_days": 1}))
    other = {"material_id": new_material()["material_id"], "quantity": "5"}

    both = ok(edit(officer, read(officer, requisition), items=[other, {**line, "quantity": "70"}]))
    assert [(item["quantity"], len(item["quotations"])) for item in both["items"]] == [("70", 1), ("5", 0)]
    left = ok(edit(officer, both, items=[other]))
    assert [item["quantity"] for item in left["items"]] == ["5"]


# What is accepted


def test_lines_are_checked(officer, new_material, new_supplier):
    pieces = new_material()["material_id"]
    gone = new_supplier()
    ok(officer.post(f"/api/suppliers/{gone}/deactivate"))

    def fields_for(*items, **changes):
        response = officer.post(PATH, json={"justification": "Test", "items": list(items), **changes})
        assert response.status_code == 422, response.text
        return set(error_of(response)["fields"])

    line = {"material_id": pieces, "quantity": "5"}
    assert fields_for() == {"items"}
    assert fields_for(line, line) == {"items"}
    assert fields_for(line, justification=" ") == {"justification"}
    assert fields_for({**line, "quantity": "0"}) == {"items.0.quantity"}
    assert fields_for({**line, "quantity": "2.5"}) == {"items.0.quantity"}
    assert fields_for({**line, "estimated_unit_price": "0"}) == {"items.0.estimated_unit_price"}
    assert fields_for(line, {"material_id": 0, "quantity": "1"}) == {"items.1.material_id"}
    assert fields_for({**line, "preferred_supplier_id": 0}) == {"items.0.preferred_supplier_id"}
    assert fields_for({**line, "preferred_supplier_id": gone}) == {"items.0.preferred_supplier_id"}
    too_much = {**line, "quantity": "999999999", "estimated_unit_price": "999999999"}
    response = officer.post(PATH, json={"justification": "Test", "items": [too_much]})
    assert (response.status_code, error_of(response)["code"]) == (422, "too_large")


def test_deactivated_records_stop_the_submission(admin, officer, draft, new_material, new_supplier):
    material_id, supplier_id = new_material()["material_id"], new_supplier()
    line = {"material_id": material_id, "quantity": "5", "preferred_supplier_id": supplier_id}
    requisition = ok(edit(officer, draft(material_id=material_id), items=[line]))

    ok(officer.post(f"/api/suppliers/{supplier_id}/deactivate"))
    refused = act(officer, "submit", requisition)
    assert refusal(refused) == (409, "not_ready")
    assert "Choose another supplier" in error_of(refused)["message"]
    ok(officer.post(f"/api/suppliers/{supplier_id}/activate"))
    ok(admin.post(f"/api/materials/{material_id}/deactivate"))
    assert refusal(act(officer, "submit", requisition)) == (409, "not_ready")
    assert error_of(edit(officer, requisition))["fields"].keys() == {"items.0.material_id"}


def test_the_unit_cannot_change_once_it_is_requested(admin, draft, new_material):
    material_id = new_material()["material_id"]
    draft(material_id=material_id)
    response = admin.patch(f"/api/materials/{material_id}", json={"unit": "kg"})
    assert refusal(response) == (409, "unit_in_use")


# Lists and who sees what


def test_the_list_can_be_searched_and_filtered(sign_in, new_material, draft):
    mine = sign_in("Procurement Officer")
    material = new_material()
    first = draft(browser=mine, material_id=material["material_id"])
    second = draft(browser=mine, justification="Urgent repair at Bhosari")
    ok(act(mine, "submit", second))

    def numbers(**params):
        found = ok(mine.get(PATH, params={"mine": True, **params}))
        return [each["number"] for each in found["items"]]

    assert numbers() == [second["number"], first["number"]]
    assert numbers(sort="created_at") == [first["number"], second["number"]]
    assert numbers(status="draft") == [first["number"]]
    assert numbers(search="bhosari") == [second["number"]]
    assert numbers(search=material["material_code"].lower()) == [first["number"]]
    assert numbers(search=first["number"].lower()) == [first["number"]]
    assert first["number"] in numbers(search=str(first["requisition_id"]))
    row = ok(mine.get(PATH, params={"mine": True, "status": "submitted"}))["items"][0]
    assert (row["waiting_for"], row["total_value"]) == (MANAGER, "120000")


@pytest.mark.parametrize("role", ["Administrator", "Store/Warehouse Executive", "Management Viewer"])
def test_requisitions_are_private_to_the_people_involved(as_role, draft, role):
    requisition = draft()
    browser = as_role(role)
    assert browser.get(PATH).status_code == 403
    assert browser.get(f"{PATH}/{requisition['requisition_id']}").status_code == 403
    assert browser.post(PATH, json={}).status_code == 403


def test_the_audit_log_records_each_step_without_prices(admin, submitted, manager, finance):
    requisition = submitted(quantity="61", price="2017.75")
    ok(act(manager, "approve", requisition, comment="Fine"))
    ok(act(finance, "reject", requisition, comment="No budget this month"))
    params = {"entity_type": "requisition", "page_size": 4}
    response = admin.get("/api/audit-logs", params=params)
    entries = response.json()["items"]
    assert [entry["action"] for entry in entries] == ["rejected", "approved", "submitted", "created"]
    assert {entry["entity_name"] for entry in entries} == {requisition["number"]}
    assert entries[0]["after_data"] == {"as": FINANCE, "comment": "No budget this month"}
    assert entries[2]["after_data"] == {"total_value": "hidden"}
    assert entries[3]["after_data"]["estimated_prices"] == "hidden"
    assert "2017.75" not in response.text and "123082.75" not in response.text


# Approval rules


@pytest.fixture
def set_rules(admin, role_ids):
    """Change the rules: set_rules((MANAGER, "0"), (FINANCE, "5000")). Puts them back afterwards."""

    def change(*steps):
        data = [{"role_id": role_ids[role], "above_value": above} for role, above in steps]
        return admin.put("/api/approval-rules", json={"steps": data})

    yield change
    ok(change((MANAGER, "0"), (FINANCE, "100000")))


def test_the_administrator_changes_the_limit(admin, set_rules, submitted, manager):
    assert [(rule["role_name"], rule["above_value"]) for rule in ok(admin.get("/api/approval-rules"))] == [
        (MANAGER, "0"),
        (FINANCE, "100000"),
    ]
    waiting = submitted(quantity="1", price="6000")
    ok(set_rules((MANAGER, "0"), (FINANCE, "5000")))
    assert [role for role, _ in steps(submitted(quantity="1", price="6000"))] == [MANAGER, FINANCE]
    # What was already sent keeps the steps it was sent with.
    assert ok(act(manager, "approve", waiting))["status"] == "approved"

    entry = admin.get("/api/audit-logs", params={"entity_type": "approval_rules"}).json()["items"][0]
    assert entry["after_data"] == {"steps": [f"{MANAGER} always", f"{FINANCE} above 5000"]}


def test_rules_that_would_not_work_are_refused(set_rules, manager):
    def fields(*steps):
        return list(error_of(set_rules(*steps))["fields"])

    assert fields() == ["steps"]
    assert fields((MANAGER, "10")) == ["steps.0.above_value"]
    assert fields((MANAGER, "0"), (FINANCE, "0")) == ["steps.1.above_value"]
    assert fields((MANAGER, "0"), (MANAGER, "10")) == ["steps.1.role_id"]
    # They lack the permission.
    assert fields(("Management Viewer", "0")) == ["steps.0.role_id"]
    assert fields((FINANCE, "0")) == ["steps.0.role_id"]
    assert manager.get("/api/approval-rules").status_code == 403


def test_an_approving_role_keeps_its_permission(admin, role_ids, submitted, set_rules):
    path = f"/api/roles/{role_ids[FINANCE]}/permissions"
    roles = {role["role_name"]: role["permissions"] for role in ok(admin.get("/api/roles"))}
    without = [code for code in roles[FINANCE] if code != "requisition.approve_high_value"]
    refused = admin.put(path, json={"permissions": without})
    assert refusal(refused) == (409, "approval_step")
    assert "approves step 2" in error_of(refused)["message"]

    # Taking the step out of the rules is not enough while something still waits for them.
    submitted()
    ok(set_rules((MANAGER, "0")))
    refused = admin.put(path, json={"permissions": without})
    assert "still waiting for the Finance Manager" in error_of(refused)["message"]


# Even without the service


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM purchase_requisitions",
        "DELETE FROM approvals",
        "UPDATE approval_rules SET above_value = 0",
    ],
)
def test_the_database_refuses_to_forget_a_decision(db, statement):
    with db() as session, pytest.raises(DatabaseError, match="ORA-(01031|41900)"):
        session.execute(text(statement))


def test_the_database_refuses_a_decision_without_a_person(db, submitted):
    requisition = submitted()
    with db() as session, pytest.raises(DatabaseError, match="CK_APPROVALS_APPROVER"):
        session.execute(
            text("UPDATE approvals SET decision = 'approved' WHERE document_id = :id"),
            {"id": requisition["requisition_id"]},
        )
