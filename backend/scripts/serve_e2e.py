"""The API for the end-to-end test, with records of its own. Playwright starts and stops it.

Uses only the test schema, and empties it first. Your own data is neither read nor changed. The password
of its people comes from the test, which makes up a new one for each run.
"""

import os
import sys
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import uvicorn
from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.dates import company_today
from app.main import create_app
from app.models import Role
from app.schemas.inventory import ReceiptCreate
from app.schemas.master_data import MaterialCreate, SupplierCreate, SupplierMaterialCreate, WarehouseCreate
from app.schemas.production import BomCreate, BomItemInput, ProductCreate, SeenRevision
from app.schemas.users import UserCreate
from app.services import boms, inventory, materials, products, suppliers, warehouses
from app.services.users import create_user
from scripts.sample_people import PEOPLE, PLANNER, STOREKEEPER, sample_user
from scripts.schema_for_tests import app_settings, rebuild

PORT = 8001


def add_records(session: Session, password: str) -> None:
    """A pump needs 4 bearings, and 120 bearings are in stock. So 50 pumps are 80 bearings short."""
    role_ids = {role.role_name: role.role_id for role in session.scalars(select(Role))}
    for role_name, name in PEOPLE.items():
        email = f"{name.lower().replace(' ', '.')}@example.com"
        user = UserCreate(name=name, email=email, role_id=role_ids[role_name], password=password)
        create_user(session, None, user)
    planner, storekeeper = sample_user(session, PLANNER), sample_user(session, STOREKEEPER)

    store = WarehouseCreate(warehouse_code="WH-MAIN", warehouse_name="Chakan main store")
    warehouse_id = warehouses.create_warehouse(session, None, store).warehouse_id
    # 80 of them cost more than 1,00,000, so Finance has to approve them too.
    bearing = MaterialCreate(
        material_code="BRG-6205",
        material_name="Ball bearing 6205",
        category="Bearings",
        unit="pcs",
        standard_cost=Decimal(1500),
        safety_stock=Decimal(0),
    )
    material_id = materials.create_material(session, None, bearing).material_id
    supplier = suppliers.create_supplier(session, None, SupplierCreate(name="Sahyadri Bearings"))
    offer = SupplierMaterialCreate(
        material_id=material_id,
        unit_price=Decimal(1500),
        lead_time_days=5,
        min_order_quantity=Decimal(10),
        pack_size=Decimal(10),
    )
    suppliers.add_material(session, None, supplier.supplier_id, offer)
    stock = ReceiptCreate(
        material_id=material_id, warehouse_id=warehouse_id, quantity=Decimal(120), reason="Opening stock"
    )
    inventory.receive(session, storekeeper.user_id, uuid4().hex, stock)

    pump = ProductCreate(product_code="PMP-50", product_name="Krishna water pump")
    product_id = products.create_product(session, planner, pump).product_id
    line = BomItemInput(material_id=material_id, quantity_per_unit=Decimal(4), scrap_percent=Decimal(0))
    bom = boms.create(
        session, planner, BomCreate(product_id=product_id, effective_from=company_today(), items=[line])
    )
    boms.activate(session, planner, bom.bom_id, SeenRevision(revision=bom.revision))


def main() -> None:
    rebuild()
    app = create_app(app_settings())
    with app.state.session_factory() as session:
        add_records(session, os.environ["E2E_PASSWORD"])
    uvicorn.run(app, host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
