import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError

from app.models import (
    Material,
    ProductionPlan,
    PurchaseOrder,
    Requisition,
    Role,
    Supplier,
    SupplierMaterial,
    SupplierQuotation,
)
from app.repositories.inventory import find_mismatches, find_wrong_reservations
from app.schemas.common import PageRequest
from app.services import suppliers
from app.services.shortages import list_shortages
from scripts.sample_history import ORDERS as PAST_ORDERS
from scripts.seed_demo import (
    COUNTS,
    ISSUES,
    MATERIALS,
    ORDERS,
    PLANS,
    PRODUCTS,
    QUOTATIONS,
    REQUISITIONS,
    SUPPLIERS,
    TRANSFERS,
    WAREHOUSES,
    give_logins,
    seed,
)
from scripts.sample_planning import CASES
from tests.integration.conftest import error_of, unique

pytestmark = pytest.mark.integration


@pytest.fixture
def buyer(as_role):
    return as_role("Procurement Manager")


@pytest.fixture
def new_supplier(buyer):
    def create(**changes):
        response = buyer.post("/api/suppliers", json={"name": unique("Supplier"), **changes})
        assert response.status_code == 201, response.text
        return response.json()

    return create


OFFER = {"unit_price": "180", "lead_time_days": 5, "min_order_quantity": "50", "pack_size": "10"}


# The phase gate: create, search and deactivate each; duplicate codes are rejected


@pytest.mark.parametrize(
    ("path", "key", "unique_field", "new"),
    [
        (
            "/api/materials",
            "material_id",
            "material_code",
            {"material_name": "Gate", "category": "Bearings", "unit": "pcs", "standard_cost": "1"},
        ),
        ("/api/warehouses", "warehouse_id", "warehouse_code", {"warehouse_name": "Gate"}),
        ("/api/suppliers", "supplier_id", "name", {}),
    ],
)
def test_create_search_deactivate_and_refuse_duplicates(admin, path, key, unique_field, new):
    value = unique("Gate")
    created = admin.post(path, json={unique_field: f"  {value.lower()} ", **new})
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["is_active"] is True

    duplicate = admin.post(path, json={unique_field: value, **new})
    assert duplicate.status_code == 409, "upper and lower case must count as the same"
    assert list(error_of(duplicate)["fields"]) == [unique_field]

    def found(**params):
        body = admin.get(path, params={"search": value[5:].lower(), **params}).json()
        return [item[key] for item in body["items"]]

    assert found() == found(is_active=True) == [record[key]]
    assert admin.post(f"{path}/{record[key]}/deactivate").json()["is_active"] is False
    assert found(is_active=True) == []
    assert found() == found(is_active=False) == [record[key]], "deactivated, not deleted"
    assert admin.post(path, json={unique_field: value, **new}).status_code == 409

    assert admin.post(f"{path}/{record[key]}/activate").json()["is_active"] is True
    assert found(is_active=True) == [record[key]]


def test_renaming_to_a_taken_code_is_refused(admin, new_material):
    first, second = new_material(), new_material()
    response = admin.patch(
        f"/api/materials/{second['material_id']}", json={"material_code": first["material_code"].lower()}
    )
    assert (response.status_code, error_of(response)["code"]) == (409, "code_taken")
    assert admin.get(f"/api/materials/{second['material_id']}").json() == second


# Materials


def test_amounts_are_exact_and_sent_as_text(admin, new_material):
    material = new_material(unit="kg", standard_cost="99999999999999.9999", safety_stock="0.125")
    assert material["standard_cost"] == "99999999999999.9999"
    assert material["safety_stock"] == "0.125"
    path = f"/api/materials/{material['material_id']}"
    assert admin.get(path).json() == material
    assert admin.patch(path, json={"standard_cost": "100.50"}).json()["standard_cost"] == "100.5"
    assert admin.get(path).json()["standard_cost"] == "100.5"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("material_code", "HAS SPACE"),
        ("material_code", " "),
        ("material_code", "X" * 41),
        ("material_name", "   "),
        ("category", ""),
        ("unit", "dozen"),
        ("standard_cost", "-1"),
        ("standard_cost", "1.00001"),
        ("standard_cost", "NaN"),
        ("safety_stock", "2.5"),
        ("reorder_level", "0.5"),
    ],
)
def test_invalid_material_fields_are_named(admin, field, value):
    good = {
        "material_code": unique("MAT"),
        "material_name": "A",
        "category": "Bearings",
        "unit": "pcs",
        "standard_cost": "1",
    }
    response = admin.post("/api/materials", json={**good, field: value})
    assert response.status_code == 422
    assert list(error_of(response)["fields"]) == [field]


def test_reorder_level_can_be_cleared_but_required_fields_cannot(admin, new_material):
    material = new_material(reorder_level="130")
    path = f"/api/materials/{material['material_id']}"
    assert admin.patch(path, json={"reorder_level": None}).json()["reorder_level"] is None
    assert admin.patch(path, json={"material_name": None}).status_code == 422
    assert admin.patch(path, json={}).status_code == 422


def test_a_category_keeps_one_spelling(admin, new_material):
    category = unique("Cat").title()
    new_material(category=category)
    other = new_material(category=category.upper())
    assert other["category"] == category
    assert admin.get("/api/materials/categories").json().count(category) == 1
    listed = admin.get("/api/materials", params={"category": category, "sort": "-material_code"}).json()
    codes = [item["material_code"] for item in listed["items"]]
    assert len(codes) == 2 and codes == sorted(codes, reverse=True)


def test_the_unit_is_fixed_once_a_supplier_quotes_it(admin, buyer, new_material, new_supplier):
    material, supplier = new_material(), new_supplier()
    path = f"/api/materials/{material['material_id']}"
    assert admin.patch(path, json={"unit": "kg"}).json()["unit"] == "kg"
    buyer.post(
        f"/api/suppliers/{supplier['supplier_id']}/materials",
        json={"material_id": material["material_id"], **OFFER},
    )
    response = admin.patch(path, json={"unit": "pcs"})
    assert (response.status_code, error_of(response)["code"]) == (409, "unit_in_use")
    assert admin.patch(path, json={"unit": "kg", "material_name": "Same unit"}).status_code == 200


def test_the_unit_cannot_change_while_a_price_is_being_added(admin, buyer, new_material, new_supplier, pause_after):
    material, supplier = new_material(), new_supplier()
    pause_after(suppliers, "check_whole", seconds=0.6)  # After reading the unit, before saving the price.
    with ThreadPoolExecutor() as pool:
        path = f"/api/suppliers/{supplier['supplier_id']}/materials"
        adding = pool.submit(buyer.post, path, json={"material_id": material["material_id"], **OFFER})
        time.sleep(0.3)
        changed = admin.patch(f"/api/materials/{material['material_id']}", json={"unit": "kg"})
    assert (adding.result().status_code, changed.status_code) == (201, 409)


# Who sees money


def test_who_sees_standard_cost_and_supplier_prices(as_role, buyer, new_material, new_supplier):
    material, supplier = new_material(), new_supplier()
    offer_path = f"/api/suppliers/{supplier['supplier_id']}/materials"
    added = buyer.post(offer_path, json={"material_id": material["material_id"], **OFFER})
    assert added.json()["unit_price"] == "180"

    sees_cost = {
        "Administrator": True,
        "Procurement Officer": True,
        "Procurement Manager": True,
        "Finance Manager": True,
        "Production Planner": False,
        "Store/Warehouse Executive": False,
    }
    for role, visible in sees_cost.items():
        body = as_role(role).get(f"/api/materials/{material['material_id']}").json()
        assert (body["standard_cost"] is not None) is visible, role

    sees_price = {"Administrator": None, "Procurement Officer": "180", "Finance Manager": "180"}
    for role, price in sees_price.items():
        for path in (offer_path, f"/api/materials/{material['material_id']}/suppliers"):
            assert as_role(role).get(path).json()["items"][0]["unit_price"] == price, (role, path)
    for role in ("Production Planner", "Store/Warehouse Executive", "Management Viewer"):
        assert as_role(role).get(offer_path).status_code == 403, role


def test_only_the_right_roles_can_edit(as_role, new_material, new_supplier):
    material, supplier = new_material(), new_supplier()
    offer = {"material_id": material["material_id"], **OFFER}
    offers = f"/api/suppliers/{supplier['supplier_id']}/materials"
    buyer = as_role("Procurement Officer")
    assert buyer.patch(f"/api/materials/{material['material_id']}", json={"unit": "kg"}).status_code == 403
    assert buyer.post("/api/warehouses", json={}).status_code == 403
    assert as_role("Finance Manager").post(offers, json=offer).status_code == 403
    assert as_role("Administrator").post(offers, json=offer).status_code == 403, "cannot see prices"
    assert buyer.post(offers, json=offer).status_code == 201


def test_the_audit_log_hides_prices_from_the_administrator(admin, as_role, role_ids, buyer, new_material, new_supplier):
    material, supplier = new_material(), new_supplier()
    path = f"/api/suppliers/{supplier['supplier_id']}/materials"
    buyer.post(path, json={"material_id": material["material_id"], **OFFER})
    buyer.patch(f"{path}/{material['material_id']}", json={"unit_price": "199.99", "lead_time_days": 6})

    def latest(reader):
        params = {"entity_type": "supplier_material", "page_size": 1}
        return reader.get("/api/audit-logs", params=params).json()["items"][0]

    entry = latest(admin)
    assert entry["entity_name"] == f"{material['material_code']} from {supplier['name']}"
    assert entry["before_data"] == {"unit_price": "hidden", "lead_time_days": "5"}
    assert entry["after_data"] == {"unit_price": "hidden", "lead_time_days": "6"}
    assert "199.99" not in admin.get("/api/audit-logs", params={"page_size": 100}).text

    # Someone who may see prices and the log sees the real values.
    role = f"/api/roles/{role_ids['Finance Manager']}/permissions"
    finance = as_role("Finance Manager")
    original = finance.get("/api/auth/me").json()["permissions"]
    admin.put(role, json={"permissions": [*original, "audit.view"]})
    assert latest(finance)["after_data"] == {"unit_price": "199.99", "lead_time_days": "6"}
    admin.put(role, json={"permissions": original})


# Suppliers and what they sell


def test_supplier_details_are_optional_and_can_be_cleared(buyer, new_supplier):
    supplier = new_supplier(email=" Sales@Example.COM ", phone="  ")
    assert (supplier["email"], supplier["phone"]) == ("sales@example.com", None)
    path = f"/api/suppliers/{supplier['supplier_id']}"
    assert buyer.patch(path, json={"email": ""}).json()["email"] is None
    assert buyer.patch(path, json={"email": "wrong"}).status_code == 422
    assert buyer.get(path).json()["email"] is None
    assert buyer.get("/api/suppliers/999999").status_code == 404


def test_supplier_materials_add_edit_and_deactivate(buyer, new_material, new_supplier):
    material, supplier = new_material(), new_supplier()
    path = f"/api/suppliers/{supplier['supplier_id']}/materials"
    new = {"material_id": material["material_id"], **OFFER}
    assert buyer.post(path, json=new).status_code == 201
    again = buyer.post(path, json=new)
    assert (again.status_code, error_of(again)["code"]) == (409, "already_added")

    one = f"{path}/{material['material_id']}"
    edited = buyer.patch(one, json={"unit_price": "175.25", "supplier_part_number": "SB-1"}).json()
    assert (edited["unit_price"], edited["supplier_part_number"], edited["lead_time_days"]) == ("175.25", "SB-1", 5)
    assert buyer.post(f"{one}/deactivate").json()["is_active"] is False
    assert buyer.get(path).json()["items"][0]["is_active"] is False
    assert buyer.patch(f"{path}/999999", json={"unit_price": "1"}).status_code == 404

    for field, value in (("pack_size", "0"), ("pack_size", "1.5"), ("lead_time_days", -1), ("unit_price", "-1")):
        response = buyer.patch(one, json={field: value})
        assert response.status_code == 422 and list(error_of(response)["fields"]) == [field], (field, value)


def test_deactivated_records_cannot_be_given_new_offers(admin, buyer, new_material, new_supplier):
    material, supplier = new_material(), new_supplier()
    path = f"/api/suppliers/{supplier['supplier_id']}/materials"
    offer = {"material_id": material["material_id"], **OFFER}
    for deactivate in (f"/api/materials/{material['material_id']}", f"/api/suppliers/{supplier['supplier_id']}"):
        admin.post(f"{deactivate}/deactivate")
        response = buyer.post(path, json=offer)
        assert (response.status_code, error_of(response)["code"]) == (409, "inactive")
        admin.post(f"{deactivate}/activate")
    missing = buyer.post(path, json={**offer, "material_id": 999999})
    assert (missing.status_code, list(error_of(missing)["fields"])) == (422, ["material_id"])


def test_changes_are_recorded_with_names(admin, new_material):
    material = new_material(material_name="Old name")
    path = f"/api/materials/{material['material_id']}"
    admin.patch(path, json={"material_name": "New name", "reorder_level": "50", "unit": "pcs"})
    admin.patch(path, json={"material_name": "New name"})  # Changes nothing, so records nothing.
    entries = admin.get("/api/audit-logs", params={"entity_type": "material", "page_size": 2}).json()["items"]
    assert [entry["action"] for entry in entries] == ["updated", "created"]
    assert entries[0]["before_data"] == {"material_name": "Old name", "reorder_level": None}
    assert entries[0]["after_data"] == {"material_name": "New name", "reorder_level": "50"}
    assert entries[1]["entity_name"] == f"{material['material_code']} Old name", "the name at that time"
    assert entries[1]["after_data"]["standard_cost"] == "180.5"


# Database and sample data


@pytest.mark.parametrize("table", ["materials", "warehouses", "suppliers", "supplier_materials"])
def test_the_api_cannot_delete_master_data(db, table):
    with db() as session, pytest.raises(DatabaseError, match="missing DELETE privilege"):
        session.execute(text(f"DELETE FROM {table}"))


def test_the_sample_data_is_complete_and_can_be_run_twice(db):
    offers = sum(len(rows) for _, _, _, rows in SUPPLIERS)
    with db() as session:
        assert seed(session) == {
            "materials": sum(map(len, MATERIALS.values())),
            "warehouses": len(WAREHOUSES),
            "suppliers": len(SUPPLIERS),
            "supplier materials": offers,
            "stock movements": sum(map(len, MATERIALS.values())) + 2 * len(TRANSFERS) + len(ISSUES) + len(COUNTS),
            "requisitions": len(REQUISITIONS),
            "orders": len(ORDERS),
            "deliveries": sum(1 for order in ORDERS.values() if order.arrived),
            "products": len(PRODUCTS),
            "BOM versions": sum(len(versions) for *_, versions in PRODUCTS),
            "production plans": len(PLANS),
            "company name": 1,
            "orders of the last half year": len(PAST_ORDERS),
            "planning examples": len(CASES),
            "orders for them": sum(len(case.purchases) for case in CASES),
        }
        assert set(seed(session).values()) == {0}
        assert find_mismatches(session) == []
        assert find_wrong_reservations(session) == []
        stages = session.execute(
            select(Requisition.status, Requisition.total_value)
            .where(Requisition.justification.in_([reason for _, reason, *_ in REQUISITIONS]))
            .order_by(Requisition.requisition_id)
        )
        assert [tuple(row) for row in stages] == [
            ("approved", 120000),
            ("submitted", 145000),
            ("submitted", 16600),
            ("rejected", 129900),
            ("draft", 47400),
            ("ordered", 16200),
            ("ordered", 18720),
            ("ordered", 10400),
            ("ordered", 18300),
            ("approved", 34250),
        ]
        orders = session.execute(
            select(PurchaseOrder.status, PurchaseOrder.expected_date)
            .join(PurchaseOrder.requisition)
            .where(Requisition.justification.in_(ORDERS))
            .order_by(PurchaseOrder.po_id)
        )
        assert [(status, expected < date.today()) for status, expected in orders] == [
            ("closed", True),
            ("partially_received", False),
            ("sent", True),
            ("partially_received", False),
            ("draft", False),
        ]
        plans = session.execute(
            select(ProductionPlan.note, ProductionPlan.status).where(ProductionPlan.note.is_not(None))
        )
        assert dict(tuple(row) for row in plans) == {
            note: "confirmed" if stage == "reserved" else stage.replace(" ", "_") for *_, note, stage in PLANS
        }
        bearings = {
            shortage.material_code: (shortage.shortage, shortage.shortage_with_safety_stock)
            for shortage in list_shortages(session, PageRequest(page=1, page_size=100)).items
        }
        assert bearings["BRG-6205"] == (80, 110), "the example of the project"
        assert session.scalar(select(func.count(SupplierQuotation.quotation_id))) >= sum(
            map(len, QUOTATIONS.values())
        )
        cheapest = session.scalar(
            select(func.min(SupplierMaterial.unit_price))
            .join(SupplierMaterial.material)
            .where(Material.material_code == "BRG-6205")
        )
        assert cheapest == Decimal(168)
        names = session.scalars(select(Supplier.name).where(Supplier.name.like("%(demo)")))
        assert len(list(names)) == len(SUPPLIERS)
    assert {code for *_, rows in SUPPLIERS for code, *_ in rows} == {
        code for rows in MATERIALS.values() for code, *_ in rows
    }, "every material needs a supplier, and every offer a material"


def test_one_password_signs_in_as_every_role_of_the_sample(db, client):
    password = "Sahyadri-2026-sample"
    with db() as session:
        seed(session)
        people = give_logins(session, password)
        every_role = set(session.scalars(select(Role.role_name)))
    assert {person.role_name for person in people} == every_role - {"Administrator"}
    for person in people:
        answer = client.post("/api/auth/login", json={"email": person.email, "password": password})
        assert (answer.status_code, answer.json()["user"]["name"]) == (200, person.name)
