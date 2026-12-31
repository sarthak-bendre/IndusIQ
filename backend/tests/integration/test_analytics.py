"""The dashboard, the reports and the supplier scores.

Most of the data lies in the spring of 2019, where nothing else is, so whole totals can be checked by hand.
"""

import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO

import pytest

from app.core.dates import COMPANY_TIME, company_today
from app.db.types import utc_now
from app.models import PurchaseOrder, StockMovement
from app.schemas.analytics import Period
from scripts.check_reports import compare
from tests.integration.conftest import ORDERS, RECEIPTS, REQUISITIONS, fields_of, ok, refusal, send

pytestmark = pytest.mark.integration

ANALYTICS = "/api/analytics"
SPRING = {"from": "2019-03-01", "to": "2019-05-31"}
SPRING_PERIOD = Period(from_date=date(2019, 3, 1), to_date=date(2019, 5, 31))
# Every test material has this standard cost.
STANDARD_COST = Decimal("180.50")


@pytest.fixture
def buy(sent_order, approved, order_data, officer, receive, inspect, db):
    """Order goods, move the agreed day into the past, and take in the deliveries.

    A delivery is: the day, what arrived, and what was accepted.
    """

    def run(supplier_id, quantity, price, expected, *deliveries):
        requisition = approved((quantity, price), supplier_id=supplier_id)
        data = order_data(requisition, supplier_id=supplier_id)
        order = send(officer, ok(officer.post(ORDERS, json=data)))
        with db() as session:
            session.get(PurchaseOrder, order["po_id"]).expected_date = date.fromisoformat(expected)
            session.commit()
        for day, arrived, accepted in deliveries:
            ok(inspect(ok(receive(order, arrived, received_on=day)), accepted))
        return order

    return run


@pytest.fixture
def spring(shared, new_supplier, buy, officer):
    """Two suppliers in the spring of 2019. The first has five orders, the second only one."""
    if "spring" not in shared:
        first, second = new_supplier(), new_supplier()
        buy(first, "100", "190", "2019-03-10", ("2019-03-08", "100", "100"))
        buy(first, "100", "190", "2019-03-20", ("2019-03-25", "100", "90"))
        buy(first, "100", "190", "2019-04-10", ("2019-04-09", "60", "60"), ("2019-04-15", "40", "40"))
        buy(first, "100", "190", "2019-05-05", ("2019-05-05", "50", "50"))
        buy(first, "100", "190", "2019-05-31", ("2019-05-31", "100", "100"))
        buy(second, "10", "361", "2019-04-30", ("2019-04-30", "10", "10"))
        cancelled = buy(second, "10", "361", "2019-04-20")
        ok(officer.post(f"{ORDERS}/{cancelled['po_id']}/cancel", json={"reason": "Not needed"}))
        shared["spring"] = (first, second)
    return shared["spring"]


@pytest.fixture
def moved(shared, store, new_material, warehouse_id, db):
    """100 pieces at 10 come in, 60 are used and 40 are gone, all in 2019. That leaves the balance at 0."""
    if "moved" in shared:
        return shared["moved"]
    material_id = new_material(standard_cost="10", category="Test stock")["material_id"]
    steps = [
        ("receipt", 100, datetime(2019, 3, 10, 9, 0, tzinfo=COMPANY_TIME)),
        # Half past midnight in India is still March in UTC.
        ("issue", -20, datetime(2019, 4, 1, 0, 30, tzinfo=COMPANY_TIME)),
        ("issue", -40, datetime(2019, 4, 20, 9, 0, tzinfo=COMPANY_TIME)),
        ("adjustment", -40, datetime(2019, 6, 5, 9, 0, tzinfo=COMPANY_TIME)),
    ]
    with db() as session:
        balance = 0
        for movement_type, quantity, moment in steps:
            balance += quantity
            session.add(
                StockMovement(
                    material_id=material_id,
                    warehouse_id=warehouse_id,
                    movement_type=movement_type,
                    quantity=quantity,
                    balance_after=balance,
                    reason="Test",
                    performed_by=store.user.user_id,
                    created_at=moment,
                )
            )
        session.commit()
    shared["moved"] = material_id
    return material_id


def numbers(data, *names):
    return tuple(None if data[name] is None else Decimal(data[name]) for name in names)


def amounts(rows, value="amount"):
    return [Decimal(row[value]) for row in rows]


def get(browser, path, **params):
    return ok(browser.get(f"{ANALYTICS}/{path}", params=params))


# The gate: every figure matches a separate SQL query, and a card counts what its page lists.


def test_every_figure_matches_its_own_sql(spring, moved, db):
    today = company_today()
    with db() as session:
        for period in (SPRING_PERIOD, Period(from_date=today - timedelta(days=40), to_date=today)):
            results = list(compare(session, period))
            assert [result for result in results if not result.is_equal] == []
        scores = {result.figure: result.app for result in compare(session, SPRING_PERIOD)}
    # Not only equal, but also not empty.
    assert scores["Spending"] == 87210 and scores["Orders due"] == 6


def test_each_card_counts_what_its_page_lists(spring, sent_order, receive, buy, as_role, supplier_id):
    ok(receive(sent_order(), "10"))
    buy(supplier_id, "10", "190", str(date.today() - timedelta(days=3)))
    pages = {
        "to_approve": (REQUISITIONS, {"waiting_for_me": True}),
        "to_inspect": (RECEIPTS, {"status": "pending_inspection"}),
        "shortages": ("/api/production/shortages", {}),
        "low_stock": ("/api/inventory/low", {}),
        "late_orders": (ORDERS, {"late": True}),
        "open_orders": (ORDERS, {"status": "open"}),
    }
    seen = set()
    for role in ("Procurement Manager", "Store/Warehouse Executive", "Production Planner"):
        browser = as_role(role)
        dashboard = get(browser, "dashboard")
        for card, (path, params) in pages.items():
            if dashboard[card] is not None:
                assert dashboard[card] == ok(browser.get(path, params=params))["total"], card
                seen.add(card)
    assert seen == set(pages)

    finance = as_role("Finance Manager")
    dashboard = get(finance, "dashboard")
    spending = get(finance, "procurement", **{"from": dashboard["month_from"]})
    assert dashboard["stock_value"] == get(finance, "inventory")["stock_value"]
    assert dashboard["month_spend"] == spending["spend"]
    assert dashboard["spend_by_month"] == get(finance, "procurement")["by_month"]
    scores = get(finance, "suppliers")["suppliers"]
    assert dashboard["orders_due"] == sum(supplier["orders_due"] for supplier in scores)


# Who sees what


@pytest.mark.parametrize(
    ("role", "cards"),
    [
        ("Administrator", {"shortages", "low_stock"}),
        ("Production Planner", {"shortages", "low_stock", "late_orders", "open_orders"}),
        ("Store/Warehouse Executive", {"to_inspect", "low_stock", "late_orders", "open_orders"}),
        ("Procurement Officer", {"shortages", "low_stock", "late_orders", "open_orders", "orders_due"}),
        (
            "Procurement Manager",
            {"to_approve", "shortages", "low_stock", "late_orders", "open_orders", "orders_due", "stock_value"},
        ),
        (
            "Finance Manager",
            {"to_approve", "low_stock", "late_orders", "open_orders", "orders_due", "stock_value"},
        ),
        ("Management Viewer", {"orders_due", "stock_value"}),
    ],
)
def test_the_dashboard_shows_what_the_role_may_open(as_role, role, cards):
    dashboard = get(as_role(role), "dashboard")
    together = {"orders_due": ("orders_on_time",), "stock_value": ("month_spend", "spend_by_month")}
    expected = cards | {name for card in cards for name in together.get(card, ())}
    shown = {name for name, value in dashboard.items() if value is not None}
    assert shown - {"from_date", "to_date", "month_from", "on_time_percent"} == expected


def test_reports_need_the_right_permission(spring, as_role, planner, officer):
    supplier_id, _ = spring
    performance = f"/api/suppliers/{supplier_id}/performance"
    viewer = as_role("Management Viewer")
    for report, details in (("inventory", "materials"), ("procurement", "purchases")):
        for path in (report, f"{report}/{details}", f"{report}/export"):
            for browser in (planner, officer):
                assert browser.get(f"{ANALYTICS}/{path}").status_code == 403
            assert viewer.get(f"{ANALYTICS}/{path}").status_code == 200
    for path in (f"{ANALYTICS}/suppliers", performance, f"{performance}/orders", f"{performance}/goods"):
        assert planner.get(path).status_code == 403
        assert officer.get(path).status_code == 200


def test_a_viewer_sees_scores_and_spending_but_no_prices(spring, as_role, finance):
    supplier_id, _ = spring
    viewer = as_role("Management Viewer")
    assert viewer.get(f"/api/suppliers/{supplier_id}").status_code == 403
    assert ok(viewer.get(f"/api/suppliers/{supplier_id}/performance", params=SPRING))["score"] == "75.8"

    hidden = ("unit_price", "price_variance", "accepted_quantity", "rejected_quantity")
    for path in (f"{ANALYTICS}/procurement/purchases", f"/api/suppliers/{supplier_id}/performance/goods"):
        for line in ok(viewer.get(path, params=SPRING))["items"]:
            # Value and quantity together would give the price away.
            assert line["spend"] is not None and all(line[name] is None for name in hidden)
        assert all(line["unit_price"] for line in ok(finance.get(path, params=SPRING))["items"])
    file = viewer.get(f"{ANALYTICS}/procurement/export", params=SPRING).text
    assert all(line["Price"] == "" for line in read_csv(file))


# Supplier scores


def test_a_score_can_be_worked_out_by_hand(spring, officer):
    supplier_id, _ = spring
    score = ok(officer.get(f"/api/suppliers/{supplier_id}/performance", params=SPRING))
    # In time: the first and the last order. The third was only complete five days late.
    assert (score["orders_due"], score["orders_on_time"], score["lines_inspected"]) == (5, 2, 6)
    # 2 of 5; 440 of 450 pieces; 180.50 of 190; 450 of 500 pieces
    assert numbers(score, "delivery", "quality", "cost", "reliability") == (
        Decimal(40),
        Decimal("97.8"),
        Decimal(95),
        Decimal(90),
    )
    # 0.35 x 40 + 0.30 x 97.8 + 0.20 x 95 + 0.15 x 90 = 75.84
    assert score["score"] == "75.8"
    assert score["weights"] == {"delivery": "35", "quality": "30", "cost": "20", "reliability": "15"}


def test_the_orders_and_goods_behind_a_score_are_listed(spring, officer):
    supplier_id, _ = spring
    path = f"/api/suppliers/{supplier_id}/performance"
    orders = ok(officer.get(f"{path}/orders", params=SPRING))
    assert [(o["expected_date"], o["last_received_on"], o["is_on_time"]) for o in orders["items"]] == [
        ("2019-05-31", "2019-05-31", True),
        ("2019-05-05", "2019-05-05", False),
        ("2019-04-10", "2019-04-15", False),
        ("2019-03-20", "2019-03-25", False),
        ("2019-03-10", "2019-03-08", True),
    ]
    assert [o["arrived_percent"] for o in orders["items"]] == ["100", "50", "100", "100", "100"]
    goods = ok(officer.get(f"{path}/goods", params=SPRING))
    assert goods["total"] == 6
    late = next(line for line in goods["items"] if line["received_on"] == "2019-03-25")
    assert numbers(late, "accepted_quantity", "rejected_quantity", "accepted_percent") == (90, 10, 90)
    assert late["reason"] == "Rust on the races"
    assert Decimal(late["price_variance"]) == 90 * (190 - STANDARD_COST)


def test_suppliers_with_too_few_orders_come_last_without_a_score(spring, officer):
    first, second = spring
    report = get(officer, "suppliers", **SPRING)
    assert report["orders_needed"] == 3
    assert [(s["supplier_id"], s["score"]) for s in report["suppliers"]] == [(first, "75.8"), (second, None)]
    # The parts are still there: the price is twice the standard cost.
    parts = numbers(report["suppliers"][1], "delivery", "quality", "cost", "reliability")
    assert parts == (100, 100, 50, 100)


def test_an_order_is_judged_when_its_day_is_over_or_it_is_complete(new_supplier, buy, officer):
    supplier_id = new_supplier()
    today = utc_now().date()
    path = f"/api/suppliers/{supplier_id}/performance"
    buy(supplier_id, "10", "190", str(today))
    assert ok(officer.get(path))["orders_due"] == 0
    buy(supplier_id, "10", "190", str(today), (str(today), "10", "0"))
    # It arrived in time. That none of it was any good is a matter of quality.
    score = ok(officer.get(path))
    assert (score["orders_due"], score["orders_on_time"], score["quality"]) == (1, 1, "0")
    buy(supplier_id, "10", "190", str(today - timedelta(days=1)))
    score = ok(officer.get(path))
    assert (score["orders_due"], score["orders_on_time"], score["reliability"]) == (2, 1, "50")


def test_a_supplier_without_orders_has_an_empty_score(new_supplier, officer):
    score = ok(officer.get(f"/api/suppliers/{new_supplier()}/performance"))
    names = ("score", "delivery", "quality", "cost", "reliability")
    assert (score["orders_due"], *(score[name] for name in names)) == (0, None, None, None, None, None)
    assert officer.get("/api/suppliers/999999/performance").status_code == 404


def test_the_administrator_changes_the_weights(spring, admin, officer):
    supplier_id, _ = spring
    before = ok(admin.get("/api/settings"))
    changed = {
        **before,
        "score_weight_delivery": "50",
        "score_weight_quality": "50",
        "score_weight_cost": "0",
        "score_weight_reliability": "0",
    }
    refused = admin.put("/api/settings", json={**changed, "score_weight_cost": "10"})
    assert "add up to 110" in fields_of(refused)["score_weight_reliability"]
    try:
        ok(admin.put("/api/settings", json=changed))
        score = ok(officer.get(f"/api/suppliers/{supplier_id}/performance", params=SPRING))
        assert score["score"] == "68.9"  # (40 + 97.8) / 2
    finally:
        ok(admin.put("/api/settings", json=before))


# Spending


def test_spending_can_be_worked_out_by_hand(spring, finance):
    first, second = spring
    report = get(finance, "procurement", **SPRING)
    # 440 accepted pieces at 190, and 10 at 361. The 10 rejected ones cost nothing.
    assert Decimal(report["spend"]) == 440 * 190 + 10 * 361 == 87210
    assert report["order_count"] == 6
    # 440 x 9.50 + 10 x 180.50
    assert Decimal(report["price_variance"]) == 5985
    assert [(m["month"], Decimal(m["amount"])) for m in report["by_month"]] == [
        ("2019-03-01", 36100),
        ("2019-04-01", 22610),
        ("2019-05-01", 28500),
    ]
    assert [(s["supplier_id"], Decimal(s["amount"])) for s in report["by_supplier"]] == [
        (first, 83600),
        (second, 3610),
    ]
    assert amounts(report["by_category"]) == [87210]


def test_the_purchases_add_up_to_the_spending(spring, finance):
    _, second = spring
    purchases = get(finance, "procurement/purchases", page_size=100, **SPRING)
    assert purchases["total"] == 7 and sum(amounts(purchases["items"], "spend")) == 87210
    days = [line["received_on"] for line in purchases["items"]]
    assert days == sorted(days, reverse=True)
    only = get(finance, "procurement/purchases", supplier_id=second, **SPRING)
    assert (only["total"], only["items"][0]["spend"]) == (1, "3610")
    assert get(finance, "procurement/purchases", category="Seals", **SPRING)["total"] == 0


def test_a_month_without_spending_is_zero(spring, finance):
    report = get(finance, "procurement", **{"from": "2019-05-31", "to": "2019-07-02"})
    assert [(m["month"], m["amount"]) for m in report["by_month"]] == [
        ("2019-05-01", "19000"),
        ("2019-06-01", "0"),
        ("2019-07-01", "0"),
    ]


# Stock


def test_stock_figures_can_be_worked_out_by_hand(moved, finance):
    report = get(finance, "inventory", **SPRING)
    # 1,000 at the end of March, 400 at the end of April and of May
    assert [(v["day"], Decimal(v["value"])) for v in report["value_by_month"]] == [
        ("2019-03-31", 1000),
        ("2019-04-30", 400),
        ("2019-05-31", 400),
    ]
    # (0 + 1000 + 400 + 400) / 4 = 450, and 600 was used in 92 days
    assert numbers(report, "opening_value", "stock_value", "average_value", "used_value") == (0, 400, 450, 600)
    assert (report["turnover"], report["days_of_stock"]) == ("1.33", "69")
    assert [(row["name"], Decimal(row["amount"])) for row in report["by_category"]] == [("Test stock", 400)]
    assert amounts(report["by_warehouse"]) == [400]

    (material,) = get(finance, "inventory/materials", **SPRING)["items"]
    assert (material["material_id"], *numbers(material, "quantity", "value")) == (moved, 40, 400)
    assert get(finance, "inventory/materials", category="Bearings", **SPRING)["total"] == 0


def test_the_calendar_day_is_the_one_in_india(moved, finance):
    """20 pieces left at 00:30 on 1 April, which is 19:00 on 31 March in UTC."""
    march = get(finance, "inventory", **{"from": "2019-03-01", "to": "2019-03-31"})
    assert numbers(march, "stock_value", "used_value", "turnover") == (1000, 0, 0)
    assert march["days_of_stock"] is None
    april = get(finance, "inventory", **{"from": "2019-04-01", "to": "2019-04-01"})
    assert numbers(april, "opening_value", "stock_value", "used_value") == (1000, 800, 200)


def test_before_the_first_movement_there_is_nothing_to_divide_by(moved, finance):
    report = get(finance, "inventory", **{"from": "2018-01-01", "to": "2018-01-31"})
    assert numbers(report, "stock_value", "used_value", "turnover", "days_of_stock") == (0, 0, None, None)
    assert report["by_category"] == []


def test_low_stock_looks_at_what_is_free(new_material, new_warehouse, act, planner, admin):
    warehouse_id = new_warehouse()
    levels = {
        "at the safety stock": {"safety_stock": "30"},
        "above it": {"safety_stock": "29"},
        "below its own reorder level": {"safety_stock": "10", "reorder_level": "50"},
        "without any level": {},
        "deactivated": {"safety_stock": "50"},
    }
    ids = {}
    for name, level in levels.items():
        ids[name] = new_material(**level)["material_id"]
        ok(act("receipts", ids[name], warehouse_id=warehouse_id, quantity="30"))
    ok(admin.post(f"/api/materials/{ids['deactivated']}/deactivate"))
    never_stocked = new_material(safety_stock="5")["material_id"]

    found, page, total = {}, 1, 1
    while len(found) < total:
        listed = ok(planner.get("/api/inventory/low", params={"page": page, "page_size": 100}))
        found |= {line["material_id"]: line for line in listed["items"]}
        page, total = page + 1, listed["total"]
    assert ids["at the safety stock"] in found and never_stocked in found
    assert found[ids["below its own reorder level"]]["low_stock_level"] == "50"
    for name in ("above it", "without any level", "deactivated"):
        assert ids[name] not in found


# Dates and files


@pytest.mark.parametrize(
    ("period", "field"),
    [
        ({"from": "2019-05-31", "to": "2019-05-01"}, "from"),
        ({"from": "2015-01-01", "to": "2019-05-01"}, "from"),
        ({"to": str(date.today() + timedelta(days=3))}, "to"),
        ({"from": "yesterday"}, "from"),
    ],
)
def test_the_dates_are_checked(finance, period, field):
    assert field in fields_of(finance.get(f"{ANALYTICS}/procurement", params=period))


def test_normally_a_report_covers_this_month_and_the_five_before(finance):
    report = get(finance, "procurement")
    today = company_today()
    assert report["to_date"] == str(today)
    assert len(report["by_month"]) == 6 and report["from_date"].endswith("-01")
    assert get(finance, "procurement", to="2019-05-31")["from_date"] == "2018-12-01"


def read_csv(content):
    return list(csv.DictReader(StringIO(content.removeprefix("\ufeff"))))


def test_exports_hold_the_complete_lists(spring, moved, finance, planner):
    response = finance.get(f"{ANALYTICS}/procurement/export", params=SPRING)
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert 'filename="spending-2019-03-01-to-2019-05-31.csv"' in response.headers["content-disposition"]
    lines = read_csv(response.text)
    assert len(lines) == 7 and sum(amounts(lines, "Value")) == 87210

    stock = read_csv(finance.get(f"{ANALYTICS}/inventory/export", params=SPRING).text)
    assert [(line["Quantity"], line["Value"]) for line in stock] == [("40", "400")]
    scores = read_csv(finance.get(f"{ANALYTICS}/suppliers/export", params=SPRING).text)
    assert [(line["Score"], line["Orders due"]) for line in scores] == [("75.8", "5"), ("", "1")]
    assert refusal(planner.get(f"{ANALYTICS}/suppliers/export")) == (403, "not_allowed")
