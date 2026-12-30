"""Add made-up master data, stock, requisitions and orders for a pump manufacturer.

Every name here is invented.

Safe to run again: records that already exist are left as they are.
"""

import sys
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import Settings
from app.core.errors import AppError, first_line
from app.db.session import create_db_engine
from app.models import Approval, Material, PurchaseOrder, Requisition, Role, Supplier, User, Warehouse
from app.repositories.inventory import has_balance
from app.repositories.requisitions import DOCUMENT_TYPE
from app.repositories.users import get_with_permissions
from app.schemas.app_settings import AppSettings
from app.schemas.auth import CurrentUser
from app.schemas.inventory import AdjustmentCreate, IssueCreate, ReceiptCreate, TransferCreate
from app.schemas.master_data import MaterialCreate, SupplierCreate, SupplierMaterialCreate, WarehouseCreate
from app.schemas.orders import (
    EndRequest,
    GoodsReceiptCreate,
    InspectedItem,
    InspectionCreate,
    OrderCreate,
    OrderItemInput,
    OrderOut,
    ReceivedItem,
)
from app.schemas.requisitions import (
    ApproveRequest,
    ItemInput,
    QuotationCreate,
    RejectRequest,
    RequisitionCreate,
    RequisitionOut,
    RequisitionStatus,
    SeenVersion,
)
from app.schemas.users import UserCreate
from app.services import (
    app_settings,
    goods_receipts,
    inventory,
    materials,
    purchase_orders,
    requisitions,
    suppliers,
    warehouses,
)
from app.services.auth import describe
from app.services.users import create_user

# code, name, unit, standard cost, safety stock
MATERIALS = {
    "Bearings": [
        ("BRG-6205", "Ball bearing 6205, 25 mm bore", "pcs", "180", "30"),
        ("BRG-6206", "Ball bearing 6206, 30 mm bore", "pcs", "235", "30"),
        ("BRG-6305", "Ball bearing 6305, 25 mm bore, heavy duty", "pcs", "310", "20"),
        ("BRG-NU206", "Roller bearing NU206", "pcs", "640", "10"),
        ("BRG-51105", "Thrust bearing 51105", "pcs", "275", "10"),
    ],
    "Castings": [
        ("CST-CAS-50", "Pump casing, cast iron, 50 mm", "pcs", "1450", "10"),
        ("CST-CAS-80", "Pump casing, cast iron, 80 mm", "pcs", "2280", "8"),
        ("CST-IMP-160", "Impeller, bronze, 160 mm", "pcs", "980", "15"),
        ("CST-IMP-200", "Impeller, bronze, 200 mm", "pcs", "1390", "10"),
        ("CST-BRK-01", "Bearing bracket, cast iron", "pcs", "620", "10"),
        ("CST-CVR-01", "Casing cover, cast iron", "pcs", "540", "10"),
    ],
    "Seals": [
        ("SEA-MEC-25", "Mechanical seal, 25 mm shaft", "pcs", "2000", "15"),
        ("SEA-MEC-32", "Mechanical seal, 32 mm shaft", "pcs", "2650", "10"),
        ("SEA-ORG-50", "O-ring, nitrile, 50 mm", "pcs", "12", "200"),
        ("SEA-ORG-80", "O-ring, nitrile, 80 mm", "pcs", "18", "150"),
        ("SEA-GSK-01", "Casing gasket, fibre", "pcs", "45", "100"),
        ("SEA-OIL-35", "Oil seal, 35 mm", "pcs", "38", "80"),
    ],
    "Shafts": [
        ("SHF-SS-25", "Pump shaft, stainless steel, 25 mm", "pcs", "870", "15"),
        ("SHF-SS-32", "Pump shaft, stainless steel, 32 mm", "pcs", "1180", "10"),
        ("SHF-SLV-25", "Shaft sleeve, 25 mm", "pcs", "260", "20"),
        ("SHF-KEY-08", "Shaft key, 8 x 7 x 40 mm", "pcs", "14", "150"),
        ("SHF-CPL-01", "Jaw coupling", "set", "720", "10"),
    ],
    "Fasteners": [
        ("FST-M8-30", "Hex bolt M8 x 30, zinc plated", "pcs", "4.5", "1000"),
        ("FST-M10-40", "Hex bolt M10 x 40, zinc plated", "pcs", "7.25", "1000"),
        ("FST-M12-50", "Hex bolt M12 x 50, zinc plated", "pcs", "11.5", "800"),
        ("FST-NUT-M10", "Hex nut M10", "pcs", "2.1", "1500"),
        ("FST-NUT-M12", "Hex nut M12", "pcs", "3.2", "1200"),
        ("FST-WSH-M10", "Spring washer M10", "pcs", "0.85", "1500"),
        ("FST-STD-M12", "Stud M12 x 100", "pcs", "26", "300"),
    ],
    "Electrical": [
        ("ELE-MOT-1.5", "Induction motor, 1.5 kW, 3 phase", "pcs", "7800", "5"),
        ("ELE-MOT-3.7", "Induction motor, 3.7 kW, 3 phase", "pcs", "12900", "4"),
        ("ELE-CBL-2.5", "Copper cable, 3 core, 2.5 sq mm", "m", "92", "200"),
        ("ELE-TRM-01", "Terminal box", "pcs", "165", "25"),
        ("ELE-STR-01", "Motor starter, direct on line", "pcs", "1650", "8"),
        ("ELE-GLD-20", "Cable gland, 20 mm", "pcs", "22", "100"),
    ],
    "Sheet and bar": [
        ("SHT-MS-3", "Mild steel sheet, 3 mm", "kg", "68.5", "500"),
        ("SHT-MS-5", "Mild steel sheet, 5 mm", "kg", "67", "500"),
        ("SHT-SS-2", "Stainless steel sheet, 2 mm", "kg", "245", "150"),
        ("BAR-MS-40", "Mild steel round bar, 40 mm", "kg", "72", "300"),
        ("BAR-SS-32", "Stainless steel round bar, 32 mm", "kg", "268", "150"),
    ],
    "Lubricants and paint": [
        ("LUB-GRS-EP2", "Bearing grease EP2", "kg", "410", "20"),
        ("LUB-OIL-68", "Hydraulic oil, grade 68", "l", "185", "100"),
        ("PNT-ENM-BLU", "Enamel paint, blue", "l", "320", "40"),
        ("PNT-PRM-RED", "Red oxide primer", "l", "210", "40"),
    ],
    "Packing": [
        ("PCK-CRT-01", "Wooden crate, pump size 1", "pcs", "480", "20"),
        ("PCK-FOM-01", "Foam sheet, 10 mm", "sq m", "55", "100"),
    ],
}

WAREHOUSES = [
    ("WH-MAIN", "Main store", "Chakan plant, ground floor"),
    ("WH-PROD", "Production line store", "Chakan plant, assembly hall"),
    ("WH-FAST", "Small parts store", "Chakan plant, first floor"),
    ("WH-YARD", "Yard and heavy castings", "Bhosari plant, open yard"),
]

# name, contact, payment terms, offers. "(demo)" shows on screen that the company is not real.
# An offer is: material code, price, lead time in days, minimum order, pack size.
SUPPLIERS = [
    (
        "Sahyadri Bearings (demo)",
        "Anita Kale",
        "30 days from invoice",
        [
            ("BRG-6205", "180", 5, 50, 10),
            ("BRG-6206", "236", 5, 50, 10),
            ("BRG-6305", "312", 7, 20, 10),
            ("BRG-NU206", "655", 10, 10, 1),
            ("BRG-51105", "279", 7, 10, 1),
        ],
    ),
    # Better quality later on, but slow: the slower choice is not always the worse one.
    (
        "Konkan Precision Parts (demo)",
        "Mangesh Sawant",
        "45 days from invoice",
        [
            ("BRG-6205", "196", 14, 20, 5),
            ("BRG-6206", "249", 14, 20, 5),
            ("BRG-NU206", "630", 21, 5, 1),
            ("SHF-SS-25", "890", 21, 10, 1),
            ("SHF-SS-32", "1195", 21, 10, 1),
            ("SHF-SLV-25", "265", 14, 20, 5),
        ],
    ),
    # Cheap, and late with its deliveries.
    (
        "Panchganga Traders (demo)",
        "Sachin Jadhav",
        "Payment on delivery",
        [
            ("BRG-6205", "168", 4, 100, 50),
            ("SEA-ORG-50", "11", 4, 200, 100),
            ("SEA-ORG-80", "17", 4, 200, 100),
            ("FST-M8-30", "4.3", 4, 500, 100),
            ("FST-M10-40", "7", 4, 500, 100),
            ("FST-NUT-M10", "2", 4, 1000, 500),
            ("PCK-FOM-01", "52", 3, 50, 10),
        ],
    ),
    (
        "Deccan Foundry Works (demo)",
        "Suresh Patil",
        "50% advance, balance on delivery",
        [
            ("CST-CAS-50", "1450", 18, 10, 1),
            ("CST-CAS-80", "2295", 18, 10, 1),
            ("CST-IMP-160", "985", 15, 20, 1),
            ("CST-IMP-200", "1410", 15, 20, 1),
            ("CST-BRK-01", "615", 15, 20, 1),
            ("CST-CVR-01", "540", 15, 20, 1),
        ],
    ),
    (
        "Godavari Castings (demo)",
        "Vaishali Deshmukh",
        "30 days from invoice",
        [("CST-CAS-50", "1520", 12, 5, 1), ("CST-IMP-160", "1010", 12, 10, 1), ("CST-CVR-01", "560", 10, 10, 1)],
    ),
    (
        "Shivneri Seals (demo)",
        "Nilesh Kulkarni",
        "30 days from invoice",
        [
            ("SEA-MEC-25", "2000", 10, 5, 1),
            ("SEA-MEC-32", "2650", 10, 5, 1),
            ("SEA-ORG-50", "12.5", 6, 100, 50),
            ("SEA-ORG-80", "18.5", 6, 100, 50),
            ("SEA-GSK-01", "44", 6, 50, 10),
            ("SEA-OIL-35", "39", 6, 50, 10),
        ],
    ),
    (
        "Rajgad Fasteners (demo)",
        "Prakash Bhosale",
        "15 days from invoice",
        [
            ("FST-M8-30", "4.5", 3, 200, 100),
            ("FST-M10-40", "7.25", 3, 200, 100),
            ("FST-M12-50", "11.5", 3, 200, 100),
            ("FST-NUT-M10", "2.1", 3, 500, 100),
            ("FST-NUT-M12", "3.2", 3, 500, 100),
            ("FST-WSH-M10", "0.85", 3, 500, 100),
            ("FST-STD-M12", "26", 6, 100, 50),
            ("SHF-KEY-08", "14", 6, 50, 50),
        ],
    ),
    (
        "Vidyut Electricals (demo)",
        "Sanjay Gaikwad",
        "30 days from invoice",
        [
            ("ELE-MOT-1.5", "7850", 14, 2, 1),
            ("ELE-MOT-3.7", "12990", 14, 2, 1),
            ("ELE-CBL-2.5", "91.5", 5, 100, 100),
            ("ELE-TRM-01", "165", 7, 10, 5),
            ("ELE-STR-01", "1640", 7, 5, 1),
            ("ELE-GLD-20", "22", 5, 50, 50),
        ],
    ),
    (
        "Maratha Steel Centre (demo)",
        "Vijay Shinde",
        "7 days from invoice",
        [
            ("SHT-MS-3", "68.5", 4, 250, 50),
            ("SHT-MS-5", "67.2", 4, 250, 50),
            ("SHT-SS-2", "248", 6, 100, 25),
            ("BAR-MS-40", "71.75", 4, 200, 50),
            ("BAR-SS-32", "270", 6, 100, 25),
            ("SHF-CPL-01", "725", 9, 5, 1),
        ],
    ),
    (
        "Indrayani Industrial Supplies (demo)",
        "Snehal Joshi",
        "30 days from invoice",
        [
            ("LUB-GRS-EP2", "415", 5, 10, 5),
            ("LUB-OIL-68", "183", 5, 20, 20),
            ("PNT-ENM-BLU", "318", 5, 20, 4),
            ("PNT-PRM-RED", "212", 5, 20, 4),
            ("PCK-CRT-01", "475", 8, 10, 1),
            ("PCK-FOM-01", "55", 5, 20, 10),
        ],
    ),
]


# Every material starts with three times its safety stock, except these.
OPENING_STOCK = {"BRG-6205": "120", "SEA-MEC-25": "9", "CST-IMP-160": "6", "LUB-GRS-EP2": "12.5"}
MAIN_STORE = "WH-MAIN"
STORES = {
    "Bearings": "WH-FAST",
    "Seals": "WH-FAST",
    "Fasteners": "WH-FAST",
    "Castings": "WH-YARD",
    "Sheet and bar": "WH-YARD",
}
# material code, from, to, quantity
TRANSFERS = [
    ("BRG-6205", "WH-FAST", "WH-PROD", "40"),
    ("SEA-ORG-50", "WH-FAST", "WH-PROD", "100"),
    ("FST-M10-40", "WH-FAST", "WH-PROD", "400"),
]
# material code, warehouse, quantity
ISSUES = [("SEA-ORG-50", "WH-PROD", "24"), ("FST-M10-40", "WH-PROD", "96")]
# material code, warehouse, counted quantity, reason
COUNTS = [("PNT-ENM-BLU", "WH-MAIN", "118", "Regular count, one tin had leaked")]

STOREKEEPER = "Store/Warehouse Executive"
PLANNER = "Production Planner"
OFFICER = "Procurement Officer"
PEOPLE = {
    STOREKEEPER: "Ganesh Jadhav",
    PLANNER: "Sneha Patil",
    OFFICER: "Amol Shinde",
    "Procurement Manager": "Madhuri Kulkarni",
    "Finance Manager": "Shantanu Deshmukh",
}

# One requisition at each stage: who raised it, why, needed in how many days, lines, and the stage.
# A line is: material code, quantity, supplier.
REQUISITIONS = [
    (
        OFFICER,
        "Mechanical seals are below the safety stock",
        21,
        [("SEA-MEC-25", "60", "Shivneri Seals (demo)")],
        "approved",
    ),
    (
        PLANNER,
        "Casings for the February pump orders",
        45,
        [("CST-CAS-50", "100", "Deccan Foundry Works (demo)")],
        "waiting for finance",
    ),
    (
        OFFICER,
        "Bearing grease for the next three months",
        14,
        [("LUB-GRS-EP2", "40", "Indrayani Industrial Supplies (demo)")],
        "submitted",
    ),
    (
        OFFICER,
        "Spare motors for the large pumps",
        30,
        [("ELE-MOT-3.7", "10", "Vidyut Electricals (demo)")],
        "rejected",
    ),
    (
        PLANNER,
        "Bearings and impellers for the next batch",
        30,
        [("BRG-6205", "100", None), ("CST-IMP-160", "30", None)],
        "draft",
    ),
    (
        OFFICER,
        "Bolts and washers for the December pumps",
        -12,
        [
            ("FST-M10-40", "2000", "Rajgad Fasteners (demo)"),
            ("FST-WSH-M10", "2000", "Rajgad Fasteners (demo)"),
        ],
        "approved",
    ),
    (
        PLANNER,
        "Heavy duty bearings for the January batch",
        5,
        [("BRG-6305", "60", "Sahyadri Bearings (demo)")],
        "approved",
    ),
    (
        OFFICER,
        "O-rings and nuts are running low",
        2,
        [
            ("SEA-ORG-50", "400", "Panchganga Traders (demo)"),
            ("FST-NUT-M10", "3000", "Panchganga Traders (demo)"),
        ],
        "approved",
    ),
    (
        PLANNER,
        "Hydraulic oil for the test bench",
        7,
        [("LUB-OIL-68", "100", "Indrayani Industrial Supplies (demo)")],
        "approved",
    ),
    (
        OFFICER,
        "Steel sheet for the base frames",
        21,
        [("SHT-MS-3", "500", "Maratha Steel Centre (demo)")],
        "approved",
    ),
]


@dataclass(frozen=True)
class SampleOrder:
    warehouse: str
    sent_days_ago: int | None  # None leaves it a draft.
    expected_in_days: int
    arrived_days_ago: int | None = None
    arrived: tuple[str, ...] = ()  # One quantity for each line.
    accepted: tuple[str, ...] = ()  # Empty leaves the delivery waiting for inspection.
    rejection: str | None = None


# By the reason of the requisition: one complete, one with a part still due, one late, one waiting for
# inspection, and one draft.
ORDERS = {
    "Bolts and washers for the December pumps": SampleOrder(
        "WH-FAST", 20, -16, 17, arrived=("2000", "2000"), accepted=("2000", "2000")
    ),
    "Heavy duty bearings for the January batch": SampleOrder(
        "WH-FAST", 9, 3, 1, arrived=("50",), accepted=("45",), rejection="Rust on the races"
    ),
    "O-rings and nuts are running low": SampleOrder("WH-FAST", 10, -6),
    "Hydraulic oil for the test bench": SampleOrder("WH-MAIN", 5, 1, 0, arrived=("60",)),
    "Steel sheet for the base frames": SampleOrder("WH-YARD", None, 6),
}
COMPANY = AppSettings(company_name="Torna Pumps (demo)", company_address="MIDC Chakan, Pune 410501")
REJECTION = "We still have 12 in stock. Please ask again in March."
# For the draft. The cheapest bearing has a minimum order above what is needed.
# An offer is: supplier, their number, price, lead time in days, minimum order.
QUOTATIONS = {
    "BRG-6205": [
        ("Sahyadri Bearings (demo)", "Q-2611", "176", 5, 50),
        ("Konkan Precision Parts (demo)", "KPP/884", "192", 14, 20),
        ("Panchganga Traders (demo)", "PT-57", "168", 4, 200),
    ],
    "CST-IMP-160": [
        ("Deccan Foundry Works (demo)", "DFW-310", "972", 15, 20),
        ("Godavari Castings (demo)", "GC-1204", "1010", 12, 10),
    ],
}


def seed(session: Session) -> dict[str, int]:
    """Return how many records of each kind were added."""
    added = {"materials": 0, "warehouses": 0, "suppliers": 0, "supplier materials": 0}
    material_ids = {}

    for category, rows in MATERIALS.items():
        for code, name, unit, cost, safety in rows:
            data = MaterialCreate(
                material_code=code,
                material_name=name,
                category=category,
                unit=unit,
                standard_cost=Decimal(cost),
                safety_stock=Decimal(safety),
            )
            if material := _add(session, lambda data=data: materials.create_material(session, None, data)):
                material_ids[code] = material.material_id
                added["materials"] += 1

    for code, name, location in WAREHOUSES:
        data = WarehouseCreate(warehouse_code=code, warehouse_name=name, location=location)
        if _add(session, lambda data=data: warehouses.create_warehouse(session, None, data)):
            added["warehouses"] += 1

    for name, contact, terms, offers in SUPPLIERS:
        email = contact.lower().replace(" ", ".") + "@example.com"
        data = SupplierCreate(name=name, contact_person=contact, email=email, payment_terms=terms)
        supplier = _add(session, lambda data=data: suppliers.create_supplier(session, None, data))
        if supplier is None:
            continue
        added["suppliers"] += 1
        for code, price, lead_time, minimum, pack in offers:
            if code not in material_ids:
                continue  # The material was already there, so leave it to the people who manage it.
            offer = SupplierMaterialCreate(
                material_id=material_ids[code],
                unit_price=Decimal(price),
                lead_time_days=lead_time,
                min_order_quantity=Decimal(minimum),
                pack_size=Decimal(pack),
            )
            suppliers.add_material(session, None, supplier.supplier_id, offer)
            added["supplier materials"] += 1
    added["stock movements"] = _seed_stock(session)
    new_requisitions = _seed_requisitions(session)
    added["requisitions"] = len(new_requisitions)
    added["orders"], added["deliveries"] = _seed_orders(session, new_requisitions)
    added["company name"] = _seed_company(session)
    return added


def _seed_stock(session: Session) -> int:
    """Give stock to the sample materials that never had any. Returns the number of movements."""
    stores = {code: STORES.get(category, MAIN_STORE) for category, rows in MATERIALS.items() for code, *_ in rows}
    safety = {code: Decimal(amount) for rows in MATERIALS.values() for code, *_, amount in rows}
    new = {
        material.material_code: material.material_id
        for material in session.scalars(select(Material).where(Material.material_code.in_(stores)))
        if material.is_active and not has_balance(session, material.material_id)
    }
    if not new:
        return 0
    warehouse_ids = dict(session.execute(select(Warehouse.warehouse_code, Warehouse.warehouse_id)).all())
    user_id = _sample_user(session, STOREKEEPER).user_id
    changes = []

    def act(action, data) -> None:
        changes.append(action(session, user_id, uuid4().hex, data))

    for code, material_id in sorted(new.items()):
        data = ReceiptCreate(
            material_id=material_id,
            warehouse_id=warehouse_ids[stores[code]],
            quantity=Decimal(OPENING_STOCK.get(code, 3 * safety[code])),
            reason="Opening stock",
        )
        act(inventory.receive, data)
    for code, source, target, quantity in TRANSFERS:
        if code in new:
            data = TransferCreate(
                material_id=new[code],
                from_warehouse_id=warehouse_ids[source],
                to_warehouse_id=warehouse_ids[target],
                quantity=Decimal(quantity),
                reason="Refill the production line",
            )
            act(inventory.transfer, data)
    for code, warehouse, quantity in ISSUES:
        if code in new:
            data = IssueCreate(
                material_id=new[code],
                warehouse_id=warehouse_ids[warehouse],
                quantity=Decimal(quantity),
                reason="Used in production",
                reference="Job card 2041",
            )
            act(inventory.issue, data)
    for code, warehouse, counted, reason in COUNTS:
        if code in new:
            data = AdjustmentCreate(
                material_id=new[code],
                warehouse_id=warehouse_ids[warehouse],
                counted_quantity=Decimal(counted),
                expected_quantity=3 * safety[code],
                reason=reason,
            )
            act(inventory.adjust, data)
    return sum(len(change.movements) for change in changes)


def _seed_requisitions(session: Session) -> list[RequisitionOut]:
    """Send each one as far as its stage says. Returns the ones that were added."""
    material_ids = dict(
        session.execute(
            select(Material.material_code, Material.material_id).where(Material.is_active == True)  # noqa: E712
        ).all()
    )
    supplier_ids = dict(
        session.execute(
            select(Supplier.name, Supplier.supplier_id).where(Supplier.is_active == True)  # noqa: E712
        ).all()
    )
    added = []
    for raised_by, reason, days, lines, stage in REQUISITIONS:
        is_known = session.scalar(
            select(Requisition.requisition_id).where(Requisition.justification == reason).limit(1)
        )
        is_complete = all(
            code in material_ids and (name is None or name in supplier_ids) for code, _, name in lines
        )
        if is_known or not is_complete:
            continue
        data = RequisitionCreate(
            justification=reason,
            needed_by=date.today() + timedelta(days=days),
            items=[
                ItemInput(
                    material_id=material_ids[code],
                    quantity=Decimal(quantity),
                    preferred_supplier_id=name and supplier_ids[name],
                )
                for code, quantity, name in lines
            ],
        )
        requisition = requisitions.create(session, _sample_user(session, raised_by), data)
        if stage == "draft":
            _add_quotations(session, requisition, supplier_ids)
        else:
            requisition = _decide(session, requisition, stage)
        added.append(requisition)
    return added


def _add_quotations(session: Session, requisition, supplier_ids: dict[str, int]) -> None:
    officer = _sample_user(session, OFFICER)
    for item in requisition.items:
        for name, reference, price, lead_time, minimum in QUOTATIONS[item.material_code]:
            if name in supplier_ids:
                data = QuotationCreate(
                    supplier_id=supplier_ids[name],
                    reference=reference,
                    unit_price=Decimal(price),
                    lead_time_days=lead_time,
                    min_order_quantity=Decimal(minimum),
                    valid_until=date.today() + timedelta(days=30),
                )
                requisitions.add_quotation(
                    session, officer, requisition.requisition_id, item.req_item_id, data
                )


def _decide(session: Session, requisition: RequisitionOut, stage: str) -> RequisitionOut:
    """Whoever's turn it is decides, so this also works after the approval rules were changed."""
    number, seen = requisition.requisition_id, SeenVersion(version=requisition.version)
    current = requisitions.submit(session, _sample_user(session, OFFICER), number, seen)
    approvals = {"submitted": 0, "rejected": 0, "waiting for finance": 1, "approved": 9}[stage]
    while approvals and current.waiting_for in PEOPLE:
        approver = _sample_user(session, current.waiting_for)
        current = requisitions.approve(session, approver, number, ApproveRequest(version=current.version))
        approvals -= 1
    if stage == "rejected" and current.waiting_for in PEOPLE:
        approver = _sample_user(session, current.waiting_for)
        data = RejectRequest(version=current.version, comment=REJECTION)
        current = requisitions.reject(session, approver, number, data)
    return current


def _seed_orders(session: Session, new_requisitions: list[RequisitionOut]) -> tuple[int, int]:
    """Order what was just approved. Returns how many orders and deliveries were added."""
    officer = _sample_user(session, OFFICER)
    warehouse_ids = dict(session.execute(select(Warehouse.warehouse_code, Warehouse.warehouse_id)).all())
    orders = deliveries = 0
    for requisition in new_requisitions:
        sample = ORDERS.get(requisition.justification)
        # The approval rules may have been changed, so that it is still waiting.
        if sample is None or requisition.status != RequisitionStatus.APPROVED:
            continue
        data = OrderCreate(
            requisition_id=requisition.requisition_id,
            supplier_id=requisition.items[0].preferred_supplier_id,
            warehouse_id=warehouse_ids[sample.warehouse],
            expected_date=date.today() + timedelta(days=max(sample.expected_in_days, 0)),
            items=[
                OrderItemInput(
                    req_item_id=item.req_item_id,
                    quantity=item.quantity,
                    unit_price=item.estimated_unit_price,
                )
                for item in requisition.items
            ],
        )
        order = purchase_orders.create(session, officer, data)
        orders += 1
        if sample.sent_days_ago is None:
            continue
        order = purchase_orders.send(session, officer, order.po_id, SeenVersion(version=order.version))
        if sample.arrived:
            _seed_delivery(session, order, sample)
            deliveries += 1
            if purchase_orders.get_order(session, officer, order.po_id).status == "received":
                purchase_orders.close(session, officer, order.po_id, EndRequest())
        _move_back(session, order, sample)
    return orders, deliveries


def _seed_delivery(session: Session, order: OrderOut, sample: SampleOrder) -> None:
    keeper = _sample_user(session, STOREKEEPER).user_id
    data = GoodsReceiptCreate(
        warehouse_id=order.warehouse_id,
        received_on=date.today() - timedelta(days=sample.arrived_days_ago),
        delivery_note=f"Challan {100 + order.po_id}",
        items=[
            ReceivedItem(po_item_id=item.po_item_id, quantity=Decimal(quantity))
            for item, quantity in zip(order.items, sample.arrived, strict=True)
        ],
    )
    receipt = goods_receipts.receive(session, keeper, order.po_id, uuid4().hex, data)
    if sample.accepted:
        results = [
            InspectedItem(
                receipt_item_id=item.receipt_item_id,
                accepted_quantity=Decimal(quantity),
                reason=sample.rejection,
            )
            for item, quantity in zip(receipt.items, sample.accepted, strict=True)
        ]
        inspection = InspectionCreate(items=results)
        goods_receipts.inspect(session, keeper, receipt.receipt_id, uuid4().hex, inspection)


def _move_back(session: Session, order: OrderOut, sample: SampleOrder) -> None:
    """The services allow no order that is late from the start, so change the dates afterwards."""
    sent_at = order.sent_at - timedelta(days=sample.sent_days_ago)
    record = session.get(PurchaseOrder, order.po_id)
    record.created_at = record.sent_at = sent_at
    record.expected_date = date.today() + timedelta(days=sample.expected_in_days)
    requisition = session.get(Requisition, order.requisition_id)
    requisition.created_at = requisition.submitted_at = sent_at - timedelta(days=2)
    decisions = select(Approval).where(
        Approval.document_type == DOCUMENT_TYPE, Approval.document_id == requisition.requisition_id
    )
    for decision in session.scalars(decisions):
        decision.decided_at = sent_at - timedelta(days=1)
    session.commit()


def _seed_company(session: Session) -> int:
    """Printed orders need a buyer. Leaves a name that someone entered."""
    current = app_settings.get(session)
    if current.company_name or current.company_address:
        return 0
    names = COMPANY.model_dump(include={"company_name", "company_address"})
    app_settings.replace(session, None, current.model_copy(update=names))
    return 1


def _sample_user(session: Session, role_name: str) -> CurrentUser:
    """Every movement and approval names a person, so the sample needs some.

    Nobody knows the passwords of these accounts. An administrator can set one to sign in as them.
    """
    name = PEOPLE[role_name]
    email = f"{name.lower().replace(' ', '.')}@example.com"
    user_id = session.scalar(select(User.user_id).where(User.email == email))
    if user_id is None:
        role_id = session.scalar(select(Role.role_id).where(Role.role_name == role_name))
        data = UserCreate(name=f"{name} (demo)", email=email, role_id=role_id, password=token_urlsafe(32))
        user_id = create_user(session, None, data).user_id
    return describe(get_with_permissions(session, user_id))


def _add(session: Session, create):
    """Return None if the record already exists."""
    try:
        return create()
    except AppError as error:
        session.rollback()
        if error.code in ("code_taken", "name_taken"):
            return None
        raise


def main() -> int:
    try:
        with Session(create_db_engine(Settings()), expire_on_commit=False) as session:
            added = seed(session)
    except SQLAlchemyError as error:
        print(f"Database error: {first_line(error)}", file=sys.stderr)
        return 1
    for kind, count in added.items():
        print(f"{kind}: {count} added")
    return 0


if __name__ == "__main__":
    sys.exit(main())
