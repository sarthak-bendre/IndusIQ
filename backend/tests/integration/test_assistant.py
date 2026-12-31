"""The gate of phase 10: restricted, unknown and no-data questions are all handled correctly."""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.api.assistant import get_llm
from app.core import words
from app.core.dates import company_today
from app.integrations.llm import Llm
from app.models import AuditLog, PurchaseOrder
from app.services import assistant
from app.services.assistant_topics import TOPICS
from tests.fake_llm import FakeLlm
from tests.integration.conftest import error_of, ok, refusal, unique
from tests.integration.test_production import day

pytestmark = pytest.mark.integration

ROLES = (
    "Administrator",
    "Production Planner",
    "Store/Warehouse Executive",
    "Procurement Officer",
    "Procurement Manager",
    "Finance Manager",
    "Management Viewer",
)
# The request behind the page with the same figures.
PAGES = {
    "reorder": "/api/analytics/reorder",
    "material_stock": "/api/inventory",
    "shortages": "/api/production/shortages",
    "slow_stock": "/api/analytics/excess-stock",
    "excess_stock": "/api/analytics/excess-stock",
    "stock_value": "/api/analytics/inventory",
    "spending": "/api/analytics/procurement",
    "supplier_scores": "/api/analytics/suppliers",
    "supplier_delivery": "/api/analytics/suppliers",
    "supplier_quality": "/api/analytics/suppliers",
    "price_increases": "/api/analytics/price-increases",
}


@pytest.fixture
def model(client, monkeypatch):
    """model("spending", supplier="Shivneri Seals") decides how the next questions are understood."""

    def become(*args, **kwargs):
        fake = FakeLlm(*args, **kwargs)
        monkeypatch.setitem(client.app.dependency_overrides, get_llm, lambda: fake)
        return fake

    return become


def ask(browser, question="A question"):
    return ok(browser.post("/api/assistant/ask", json={"question": question}))


def latest_audit(admin, **filters):
    return ok(admin.get("/api/audit-logs", params={"page_size": 1, **filters}))["items"][0]


def facts(answer):
    return {fact["label"]: fact["value"] for fact in answer["figures"]["facts"]}


def filters(answer):
    return {fact["label"]: fact["value"] for fact in answer["filters"]}


@pytest.fixture
def bearing(shared, new_material, store, warehouse_id, act):
    """A material with 40 in stock."""
    if "bearing" not in shared:
        material = new_material(material_name="Ball bearing, Rajgad", safety_stock="50")
        ok(act("receipts", material["material_id"], warehouse_id=warehouse_id, quantity="40"))
        shared["bearing"] = material
    return shared["bearing"]


@pytest.fixture
def purchase(shared, sent_order, receive, inspect):
    """60 bought for 310 each, and all accepted: 18,600."""
    if "purchase" not in shared:
        order = sent_order(("60", "310"))
        ok(inspect(ok(receive(order, "60")), "60"))
        shared["purchase"] = order
    return shared["purchase"]


# The gate: a restricted question


def test_a_storekeeper_cannot_ask_about_spending(store, admin, model, purchase, monkeypatch):
    def never(*_args):
        raise AssertionError("Something was looked up")

    monkeypatch.setattr(assistant, "look_up", never)
    llm = model("spending", supplier=purchase["supplier_name"])
    question = f"How much did we spend at {purchase['supplier_name']}?"
    answer = ask(store, question)
    assert (answer["status"], answer["topic"]) == ("not_allowed", "Purchase spending")
    assert "Your role does not include" in answer["message"]
    assert answer["figures"] is None and answer["explanation"] == [] and answer["filters"] == []
    assert TOPICS["spending"].example not in answer["examples"] and answer["examples"]
    assert len(llm.seen) == 1

    entry = latest_audit(admin, user_id=store.user.user_id)
    assert (entry["action"], entry["entity_id"]) == ("denied", "spend.view")
    assert entry["after_data"] == {"request": "assistant: Purchase spending"}


@pytest.mark.parametrize("role", ROLES)
def test_each_role_gets_the_topics_of_its_pages(as_role, role, model, bearing):
    browser = as_role(role)
    code = bearing["material_code"]
    for topic in TOPICS:
        model(topic, material=code if topic == "material_stock" else "")
        answer = ask(browser, f"Tell me about {code}")
        if topic in PAGES:
            is_open = browser.get(PAGES[topic]).status_code == 200
        else:
            card = "to_approve" if topic == "approvals" else "open_orders"
            is_open = ok(browser.get("/api/analytics/dashboard"))[card] is not None
        assert (answer["status"] != "not_allowed") == is_open, topic
        assert (answer["figures"] is not None) == is_open, topic
        assert (TOPICS[topic].example in ok(browser.get("/api/assistant"))["examples"]) == is_open, topic


def test_a_role_without_the_permission_cannot_ask_at_all(admin, as_role, role_ids, model):
    finance = as_role("Finance Manager")
    fake = model("spending")
    path = f"/api/roles/{role_ids['Finance Manager']}/permissions"
    original = ok(finance.get("/api/auth/me"))["permissions"]
    try:
        ok(admin.put(path, json={"permissions": [code for code in original if code != "assistant.ask"]}))
        assert finance.get("/api/analytics/procurement").status_code == 200
        assert finance.get("/api/assistant").status_code == 403
        response = finance.post("/api/assistant/ask", json={"question": "What did we spend?"})
        assert (response.status_code, error_of(response)["code"]) == (403, "not_allowed")
        assert not fake.seen, "the question must not even reach the model"
    finally:
        ok(admin.put(path, json={"permissions": original}))
    assert finance.get("/api/assistant").status_code == 200


def test_prices_stay_hidden_from_those_who_may_not_see_them(past_stock, planner, finance, model):
    past_stock(("receipt", "10", 400), standard_cost="77777")
    model("slow_stock", sentences=(1, 2, 3))
    seen = ask(finance, "What is not used?")
    assert "They are worth" in facts(seen)
    hidden = ask(planner, "What is not used?")
    assert hidden["status"] == "answered" and "They are worth" not in facts(hidden)
    assert "₹" not in str(hidden)


# The gate: an unknown question


def test_an_unknown_question_is_not_supported(store, model):
    llm = model("other")
    answer = ask(store, "What is the weather in Pune?")
    assert (answer["status"], answer["topic"], answer["figures"]) == ("not_supported", None, None)
    assert "cannot answer this" in answer["message"] and answer["examples"]
    assert len(llm.seen) == 1


@pytest.mark.parametrize("topic", ["drop_tables", "", "SPENDING"])
def test_a_topic_that_does_not_exist_is_not_supported(manager, model, topic):
    model(topic)
    assert ask(manager)["status"] == "not_supported"


def test_it_does_not_carry_out_requests(manager, model):
    llm = model("approvals")
    answer = ask(manager, "Approve PR-0003")
    assert answer["status"] == "not_supported" and "only answers questions" in answer["message"]
    assert llm.seen == []


def test_it_makes_no_forecasts(manager, model):
    model("spending")
    answer = ask(manager, "What will we spend next year?")
    assert (answer["status"], answer["figures"]) == ("not_supported", None)
    assert "no forecasts" in answer["message"]
    answer = ask(manager, f"What did we spend in {company_today().year + 1}?")
    assert answer["status"] == "no_data" and "nothing on record yet" in answer["message"]


# The gate: a question without data


def test_a_name_that_nobody_knows_is_said_so(manager, model):
    llm = model("spending", supplier="Tata Steel")
    answer = ask(manager, "What did we spend at Tata Steel?")
    assert (answer["status"], answer["figures"]) == ("no_data", None)
    assert answer["message"] == "No material or supplier matches “Tata Steel”."
    assert len(llm.seen) == 1


def test_nothing_spent_and_nothing_in_stock(manager, store, model, new_supplier, new_material):
    supplier = ok(manager.get(f"/api/suppliers/{new_supplier()}"))
    llm = model("spending", supplier=supplier["name"])
    answer = ask(manager, f"What did we spend at {supplier['name']}?")
    assert answer["status"] == "no_data" and answer["explanation"] == []
    assert answer["message"] == f"Nothing was spent at {supplier['name']} in this time."
    assert answer["figures"]["rows"] == [] and len(llm.seen) == 1

    code = new_material()["material_code"]
    model("material_stock", material=code)
    answer = ask(store, f"How many {code} do we have?")
    assert (answer["status"], answer["message"]) == ("no_data", f"{code} is not in stock.")


def test_a_question_that_needs_a_material_asks_for_it(store, model):
    model("material_stock", material="Steel Rod")
    answer = ask(store, "How many do we have?")
    assert answer["status"] == "unclear" and answer["message"].startswith("Which material?")


# The gate: the language model is off


def test_with_the_model_off_it_says_so_and_makes_nothing_up(client, manager, monkeypatch, app_settings):
    off = Llm(app_settings.model_copy(update={"llm_url": "http://127.0.0.1:1/v1"}))
    monkeypatch.setitem(client.app.dependency_overrides, get_llm, lambda: off)
    assert ok(manager.get("/api/assistant"))["is_ready"] is False
    response = manager.post("/api/assistant/ask", json={"question": "What did we spend?"})
    assert refusal(response) == (503, "assistant_unavailable")
    assert "reports still work" in error_of(response)["message"]


def test_if_it_fails_halfway_the_figures_come_alone(manager, model, bearing):
    def check():
        answer = ask(manager, "What is the stock worth?")
        assert answer["status"] == "answered" and "₹" in answer["message"] and answer["figures"]["rows"]
        assert (answer["is_explained"], answer["explanation"]) == (False, [])

    model("stock_value").stops_after_sorting = True
    check()
    model("stock_value").chosen = "The stock is worth 99 lakh rupees."
    check()


# Answers


def test_spending_at_a_supplier(manager, model, purchase):
    name = purchase["supplier_name"]
    # The model often puts a supplier in the wrong place.
    llm = model("spending", material=name)
    answer = ask(manager, f"What did we spend at {name} in the last 7 days?")
    assert answer["message"] == f"₹18,600 was spent at {name} in this time."
    first, last = company_today() - timedelta(days=6), company_today()
    dates = f"{words.day(first)} to {words.day(last)}"
    assert filters(answer) == {"Material": "All", "Supplier": name, "Dates": dates}
    code = purchase["items"][0]["material_code"]
    assert answer["figures"]["rows"][0][0] == code
    assert answer["figures"]["path"] == f"/analytics/spending?from={first}&to={last}"
    assert answer["explanation"] == [f"₹18,600 was for {code}, which is 100% of this spending."]
    assert llm.seen[0].endswith("in the last 7 days?")


def test_spending_on_a_material_shows_the_suppliers(manager, model, purchase):
    code = purchase["items"][0]["material_code"]
    model("spending", material=code)
    answer = ask(manager, f"What did {code} cost us?")
    assert answer["message"] == f"₹18,600 was spent on {code} in this time."
    assert answer["figures"]["rows"] == [[purchase["supplier_name"], "₹18,600", "100%"]]


def test_the_figures_are_those_of_the_page(manager, model, purchase, bearing):
    page = ok(manager.get("/api/analytics/procurement"))
    model("spending")
    assert facts(ask(manager, "What do we spend?"))["Spent"] == words.rupees(Decimal(page["spend"]))

    page = ok(manager.get("/api/analytics/inventory"))
    model("stock_value")
    assert facts(ask(manager))["Stock value"] == words.rupees(Decimal(page["stock_value"]))

    page = ok(manager.get("/api/analytics/reorder"))
    model("reorder")
    answer = ask(manager, "What is low?")
    assert answer["figures"]["total"] == page["total"]
    assert [row[0] for row in answer["figures"]["rows"]] == [
        each["material_code"] for each in page["items"][: len(answer["figures"]["rows"])]
    ]


def test_stock_of_one_material(store, model, bearing):
    code = bearing["material_code"]
    model("material_stock", material=code, sentences=(1,))
    answer = ask(store, f"How many {code} do we have?")
    assert answer["message"] == f"40 pcs of {code} are in stock, in Chakan store."
    assert facts(answer) == {"In stock": "40 pcs", "Free to use": "40 pcs", "Safety stock": "50 pcs"}
    assert answer["explanation"] == ["The stock is below the safety stock of 50 pcs."]
    assert answer["figures"]["path"] == f"/materials/{bearing['material_id']}"


def test_why_a_material_runs_short(planner, model, bearing, new_product_plan):
    new_product_plan(bearing["material_id"], "2", 30)
    code = bearing["material_code"]
    model("shortages", material=code)
    answer = ask(planner, f"Why is material {code} at risk of shortage?")
    assert answer["message"] == (
        f"{code} runs short by 20 pcs from {words.day(company_today() + timedelta(days=21))}. "
        "The plans need 60 pcs, and only 40 pcs are usable."
    )


@pytest.fixture
def new_product_plan(planner):
    """A confirmed plan for a new pump that needs this much of the material."""

    def create(material_id, per_pump, pumps):
        data = {"product_code": unique("PMP"), "product_name": "Krishna monoblock pump, 50 mm"}
        product_id = ok(planner.post("/api/products", json=data))["product_id"]
        lines = [{"material_id": material_id, "quantity_per_unit": per_pump, "scrap_percent": "0"}]
        data = {"product_id": product_id, "effective_from": day(0), "items": lines}
        bom = ok(planner.post("/api/production/boms", json=data))
        ok(planner.post(f"/api/production/boms/{bom['bom_id']}/activate", json={"revision": bom["revision"]}))
        dates = {"start_date": day(21), "due_date": day(30)}
        data = {"product_id": product_id, "planned_quantity": pumps, **dates}
        plan = ok(planner.post("/api/production/plans", json=data))
        ok(planner.post(f"/api/production/plans/{plan['plan_id']}/confirm", json={"version": plan["version"]}))

    return create


def test_a_late_order(manager, model, sent_order, db):
    order = sent_order(("5", "10"))
    with db() as session:
        session.get(PurchaseOrder, order["po_id"]).expected_date = company_today() - timedelta(days=3)
        session.commit()
    code = order["items"][0]["material_code"]
    model("late_orders", material=code)
    answer = ask(manager, f"Is {code} late?")
    assert answer["message"] == "1 order is late."
    assert answer["figures"]["rows"][0][0] == order["number"]
    assert "is 3 days late" in answer["explanation"][0]
    assert answer["figures"]["path"] == "/procurement/orders?late=true"


def test_suppliers_with_too_few_orders_are_not_judged(manager, model, purchase):
    model("supplier_delivery", supplier=purchase["supplier_name"])
    answer = ask(manager, f"Is {purchase['supplier_name']} on time?")
    assert "It takes 3 to judge a supplier." in answer["message"]


# What the model may not do


def test_a_name_that_is_not_in_the_question_does_not_count(manager, model, purchase):
    model("spending", supplier=purchase["supplier_name"])
    answer = ask(manager, "What did we spend?")
    assert filters(answer)["Supplier"] == "All"


def test_a_code_that_the_model_overlooks_still_counts(store, manager, model, bearing):
    code = bearing["material_code"]
    model("material_stock")
    assert ask(store, f"How many {code} do we have?")["message"].startswith(f"40 pcs of {code} ")
    model("open_orders")
    answer = ask(manager, "When does PO-0003 arrive?")
    assert filters(answer)["Material"] == "All" and "not limited to PO-0003" in answer["notes"][0]


def test_what_a_topic_cannot_follow_is_said_so(manager, model, purchase):
    model("reorder", supplier=purchase["supplier_name"])
    answer = ask(manager, f"What was low at {purchase['supplier_name']} last month?")
    assert len(answer["notes"]) == 2
    assert "only known for today" in answer["notes"][0] and "all suppliers" in answer["notes"][1]
    model("open_orders")
    assert "It cannot be limited" in ask(manager, "Which orders arrive next week?")["notes"][0]
    model("spending")
    assert ask(manager, "What did we spend in the last 9 years?")["status"] == "unclear"


def test_no_connection_is_held_while_the_model_works(manager, model, db):
    pool = db.kw["bind"].pool
    held = []
    llm = model("stock_value")
    llm.on_reply = lambda: held.append(pool.checkedout())
    assert ask(manager, "What is the stock worth?")["is_explained"]
    assert held == [0, 0]


def test_the_audit_log_keeps_the_topic_but_not_the_question(manager, admin, model, db):
    model("stock_value")
    ask(manager, "What is the stock worth, asks Swapnil Gaikwad?")
    entry = latest_audit(admin, user_id=manager.user.user_id)
    assert (entry["action"], entry["entity_type"], entry["entity_id"]) == ("asked", "assistant", "stock_value")
    assert entry["after_data"] == {"answer": "answered"}
    with db() as session:
        last = session.query(AuditLog).order_by(AuditLog.audit_id.desc()).limit(5)
        assert all("Gaikwad" not in str(each.after_data) for each in last)


def test_the_question_is_checked(client, manager, model):
    model()
    for question in ("", "   ", "x" * 301):
        assert manager.post("/api/assistant/ask", json={"question": question}).status_code == 422
    client.cookies.clear()
    assert client.post("/api/assistant/ask", json={"question": "What is low?"}).status_code == 401
