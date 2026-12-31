"""Add made-up master data, stock, orders and production plans for a pump manufacturer.

Every name here is invented.

Safe to run again: records that already exist are left as they are.

With --logins it also asks for a password, and gives it to all people of the sample. So you can sign in as each
of them, and see what each role may do. Without it, nobody can sign in as them.
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from getpass import getpass
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import Settings
from app.core.errors import AppError, first_line
from app.db.session import create_db_engine
from app.models import (
    Approval,
    Inventory,
    Material,
    ProductionPlan,
    PurchaseOrder,
    Requisition,
    Supplier,
    Warehouse,
)
from app.repositories.requisitions import DOCUMENT_TYPE
from app.schemas.app_settings import AppSettings
from app.schemas.auth import CurrentUser
from app.schemas.common import PageRequest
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
from app.schemas.production import (
    BomCreate,
    BomItemInput,
    CancelRequest,
    IssuedItem,
    PlanInput,
    PlanIssue,
    PlanOut,
    ProductCreate,
    SeenRevision,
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
from app.schemas.users import PasswordReset
from app.services import (
    app_settings,
    boms,
    goods_receipts,
    inventory,
    materials,
    production_plans,
    products,
    purchase_orders,
    requisitions,
    suppliers,
    users,
    warehouses,
)
from scripts.sample_history import OLD_STORE, add_history
from scripts.sample_people import OFFICER, PEOPLE, PLANNER, STOREKEEPER, sample_user
from scripts.sample_planning import add_cases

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
# The pumps are named after rivers in Maharashtra.
# code, name, and for each BOM version: from which day (in days from now), what changed, and the lines.
# A line is: material code, quantity for one pump, percent wasted. The last version of the booster pump
# stays a draft.
PACKED = [("LUB-GRS-EP2", "0.05", "0"), ("PNT-ENM-BLU", "0.15", "5"), ("PCK-CRT-01", "1", "0")]
M10 = [("FST-M10-40", "8", "2"), ("FST-WSH-M10", "8", "2")]
M12 = [("FST-M12-50", "8", "2"), ("FST-NUT-M12", "8", "2")]
KRISHNA_50 = [
    ("BRG-6205", "2", "0"),
    ("CST-CAS-50", "1", "0"),
    ("CST-IMP-160", "1", "0"),
    ("SEA-MEC-25", "1", "0"),
    ("SHF-SS-25", "1", "0"),
    ("SHF-KEY-08", "1", "0"),
    ("ELE-MOT-1.5", "1", "0"),
    *M10,
    *PACKED,
]
TANSA_80 = [
    ("CST-CAS-80", "1", "0"),
    ("CST-IMP-160", "2", "0"),
    ("SEA-MEC-25", "1", "0"),
    ("SHF-SS-25", "1", "0"),
    ("SEA-ORG-80", "2", "3"),
    *M12,
    *PACKED,
]
PRODUCTS = [
    (
        "KRS-MB-50",
        "Krishna monoblock pump, 50 mm",
        [
            (-200, None, [*KRISHNA_50, ("SEA-ORG-50", "1", "0")]),
            (-40, "Two O-rings instead of one", [*KRISHNA_50, ("SEA-ORG-50", "2", "3")]),
        ],
    ),
    (
        "GDV-MB-80",
        "Godavari monoblock pump, 80 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-6305", "2", "0"),
                    ("CST-CAS-80", "1", "0"),
                    ("CST-IMP-200", "1", "0"),
                    ("SEA-MEC-32", "1", "0"),
                    ("SHF-SS-32", "1", "0"),
                    ("ELE-MOT-3.7", "1", "0"),
                    *M12,
                    *PACKED,
                ],
            )
        ],
    ),
    (
        "BHM-ES-50",
        "Bhima end suction pump, 50 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-6206", "2", "0"),
                    ("CST-CAS-50", "1", "0"),
                    ("CST-IMP-200", "1", "0"),
                    ("CST-BRK-01", "1", "0"),
                    ("SEA-MEC-32", "1", "0"),
                    ("SHF-SS-32", "1", "0"),
                    ("SHF-CPL-01", "1", "0"),
                    *M10,
                    *PACKED,
                ],
            )
        ],
    ),
    (
        "KYN-SP-50",
        "Koyna self-priming pump, 50 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-6206", "2", "0"),
                    ("CST-CAS-50", "1", "0"),
                    ("CST-IMP-200", "1", "0"),
                    ("SEA-OIL-35", "2", "0"),
                    ("SEA-GSK-01", "1", "5"),
                    ("SHF-SS-32", "1", "0"),
                    *M10,
                    *PACKED,
                ],
            )
        ],
    ),
    (
        "NIR-OW-25",
        "Nira openwell pump, 25 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-51105", "1", "0"),
                    ("CST-CVR-01", "1", "0"),
                    ("SHF-SS-25", "1", "0"),
                    ("SHF-SLV-25", "1", "0"),
                    ("SEA-ORG-50", "2", "0"),
                    ("ELE-CBL-2.5", "4.5", "2"),
                    *M10,
                ],
            )
        ],
    ),
    (
        "PWN-DW-50",
        "Pawana dewatering pump, 50 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-NU206", "1", "0"),
                    ("BRG-6206", "1", "0"),
                    ("CST-CAS-50", "1", "0"),
                    ("CST-CVR-01", "1", "0"),
                    ("SEA-MEC-32", "1", "0"),
                    ("SHF-SS-32", "1", "0"),
                    ("ELE-MOT-3.7", "1", "0"),
                    ("ELE-STR-01", "1", "0"),
                    *M12,
                ],
            )
        ],
    ),
    (
        "TNS-BB-80",
        "Tansa booster pump, 80 mm",
        [
            (-200, None, [("BRG-6206", "2", "0"), *TANSA_80]),
            (30, "Heavy duty bearings", [("BRG-6305", "2", "0"), *TANSA_80]),
        ],
    ),
    (
        "SVT-GR-32",
        "Savitri gear pump, 32 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-NU206", "2", "0"),
                    ("BAR-SS-32", "1.8", "6"),
                    ("SHF-KEY-08", "2", "0"),
                    ("SEA-OIL-35", "2", "0"),
                    ("LUB-OIL-68", "0.5", "0"),
                    *M10,
                ],
            )
        ],
    ),
    (
        "VST-VT-80",
        "Vashishti vertical turbine pump, 80 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-51105", "1", "0"),
                    ("BRG-6305", "1", "0"),
                    ("CST-CAS-80", "1", "0"),
                    ("CST-IMP-200", "2", "0"),
                    ("SHF-SS-32", "2", "0"),
                    ("SHF-SLV-25", "2", "0"),
                    ("ELE-MOT-3.7", "1", "0"),
                    ("FST-STD-M12", "8", "0"),
                    ("FST-NUT-M12", "16", "2"),
                ],
            )
        ],
    ),
    (
        "MLA-BF-50",
        "Mula base frame pump set, 50 mm",
        [
            (
                -200,
                None,
                [
                    ("BRG-6206", "2", "0"),
                    ("CST-CAS-50", "1", "0"),
                    ("CST-IMP-160", "1", "0"),
                    ("SHT-MS-5", "12.5", "8"),
                    ("BAR-MS-40", "3.2", "5"),
                    ("ELE-MOT-1.5", "1", "0"),
                    ("ELE-TRM-01", "1", "0"),
                    ("PNT-PRM-RED", "0.3", "5"),
                    *M12,
                ],
            )
        ],
    ),
]
# One plan at each stage: product, quantity, start and end in days from now, note, stage. The first is
# the example of the project: 100 pumps need 200 bearings, and with 120 in stock 80 are short.
PLANS = [
    ("KRS-MB-50", 100, 21, 35, "Pumps for the dealers in Nashik", "confirmed"),
    ("TNS-BB-80", 10, 28, 33, "Booster pumps for a housing society in Thane", "confirmed"),
    ("BHM-ES-50", 5, 6, 10, "Repeat order from Kolhapur", "reserved"),
    ("KYN-SP-50", 6, -2, 4, "Farm pumps for Satara", "in progress"),
    ("NIR-OW-25", 10, -12, -5, "Openwell pumps for Baramati", "completed"),
    ("VST-VT-80", 4, 45, 60, "Turbine pumps for the Ratnagiri tender", "draft"),
    ("SVT-GR-32", 8, 14, 20, "Gear pumps for Jalgaon", "cancelled"),
    ("SVT-GR-32", 3, -26, -20, "Gear pumps for an oil mill in Latur", "completed"),
    ("SVT-GR-32", 2, -18, -14, "Gear pumps for a dairy in Baramati", "completed"),
    ("PWN-DW-50", 3, 50, 58, "Dewatering pumps for a metro site in Pune", "draft"),
    ("KYN-SP-50", 4, 62, 70, "Farm pumps for Sangli", "draft"),
    ("MLA-BF-50", 6, 75, 90, "Base frame sets for Solapur", "draft"),
]
CANCELLATION = "The customer moved the order to next year"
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
    added["orders of the last half year"] = _seed_history(session)
    added["stock movements"] = _seed_stock(session)
    new_requisitions = _seed_requisitions(session)
    added["requisitions"] = len(new_requisitions)
    added["orders"], added["deliveries"] = _seed_orders(session, new_requisitions)
    added["products"], added["BOM versions"] = _seed_products(session)
    added["production plans"] = _seed_plans(session)
    added["planning examples"], added["orders for them"] = add_cases(session)
    added["company name"] = _seed_company(session)
    return added


def _seed_history(session: Session) -> int:
    """The old store starts well filled and ends with what the new stores then count in."""
    opening = {code: 3 * amount for code, amount in _safety_stock().items()}
    closing = {code: Decimal(OPENING_STOCK.get(code, amount)) for code, amount in opening.items()}
    return add_history(session, opening, closing)


def _safety_stock() -> dict[str, Decimal]:
    return {code: Decimal(amount) for rows in MATERIALS.values() for code, *_, amount in rows}


def _seed_stock(session: Session) -> int:
    """Give stock to the sample materials that these stores never held. Returns the number of movements."""
    stores = {code: STORES.get(category, MAIN_STORE) for category, rows in MATERIALS.items() for code, *_ in rows}
    safety = _safety_stock()
    known = set(
        session.scalars(
            select(Inventory.material_id)
            .join(Inventory.warehouse)
            .where(Warehouse.warehouse_code != OLD_STORE.warehouse_code)
        )
    )
    new = {
        material.material_code: material.material_id
        for material in session.scalars(select(Material).where(Material.material_code.in_(stores)))
        if material.is_active and material.material_id not in known
    }
    if not new:
        return 0
    warehouse_ids = dict(session.execute(select(Warehouse.warehouse_code, Warehouse.warehouse_id)).all())
    user_id = sample_user(session, STOREKEEPER).user_id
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
    material_ids = _active_materials(session)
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
        requisition = requisitions.create(session, sample_user(session, raised_by), data)
        if stage == "draft":
            _add_quotations(session, requisition, supplier_ids)
        else:
            requisition = _decide(session, requisition, stage)
        added.append(requisition)
    return added


def _active_materials(session: Session) -> dict[str, int]:
    """IDs by code."""
    query = select(Material.material_code, Material.material_id).where(Material.is_active == True)  # noqa: E712
    return dict(session.execute(query).all())


def _add_quotations(session: Session, requisition, supplier_ids: dict[str, int]) -> None:
    officer = sample_user(session, OFFICER)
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
    current = requisitions.submit(session, sample_user(session, OFFICER), number, seen)
    approvals = {"submitted": 0, "rejected": 0, "waiting for finance": 1, "approved": 9}[stage]
    while approvals and current.waiting_for in PEOPLE:
        approver = sample_user(session, current.waiting_for)
        current = requisitions.approve(session, approver, number, ApproveRequest(version=current.version))
        approvals -= 1
    if stage == "rejected" and current.waiting_for in PEOPLE:
        approver = sample_user(session, current.waiting_for)
        data = RejectRequest(version=current.version, comment=REJECTION)
        current = requisitions.reject(session, approver, number, data)
    return current


def _seed_orders(session: Session, new_requisitions: list[RequisitionOut]) -> tuple[int, int]:
    """Order what was just approved. Returns how many orders and deliveries were added."""
    officer = sample_user(session, OFFICER)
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
    keeper = sample_user(session, STOREKEEPER).user_id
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


def _seed_products(session: Session) -> tuple[int, int]:
    """Returns how many products and BOM versions were added."""
    planner = sample_user(session, PLANNER)
    material_ids = _active_materials(session)
    new_products = new_versions = 0
    for code, name, versions in PRODUCTS:
        data = ProductCreate(product_code=code, product_name=name)
        product = _add(session, lambda data=data: products.create_product(session, planner, data))
        if product is None:
            continue
        new_products += 1
        for days, note, lines in versions:
            items = [
                BomItemInput(
                    material_id=material_ids[material],
                    quantity_per_unit=Decimal(quantity),
                    scrap_percent=Decimal(scrap),
                )
                for material, quantity, scrap in lines
                if material in material_ids
            ]
            starts = date.today() + timedelta(days=days)
            data = BomCreate(product_id=product.product_id, effective_from=starts, note=note, items=items)
            bom = boms.create(session, planner, data)
            if starts <= date.today():
                boms.activate(session, planner, bom.bom_id, SeenRevision(revision=bom.revision))
            new_versions += 1
    return new_products, new_versions


def _seed_plans(session: Session) -> int:
    """Take each new plan as far as its stage says, or as far as the stock allows."""
    planner = sample_user(session, PLANNER)
    found = products.list_products(session, PageRequest(page=1, page_size=100), "product_code", None, True)
    product_ids = {product.product_code: product.product_id for product in found.items}
    added = 0
    for code, quantity, starts, ends, note, stage in PLANS:
        is_known = session.scalar(select(ProductionPlan.plan_id).where(ProductionPlan.note == note).limit(1))
        if is_known or code not in product_ids:
            continue
        data = PlanInput(
            product_id=product_ids[code],
            planned_quantity=quantity,
            start_date=date.today() + timedelta(days=max(starts, 0)),
            due_date=date.today() + timedelta(days=max(ends, 0)),
            note=note,
        )
        plan = production_plans.create(session, planner, data)
        added += 1
        if stage == "draft":
            continue
        plan = production_plans.confirm(session, planner, plan.plan_id, SeenVersion(version=plan.version))
        if stage == "cancelled":
            production_plans.cancel(session, planner, plan.plan_id, CancelRequest(reason=CANCELLATION))
        elif stage != "confirmed":
            _produce(session, planner, plan, stage, starts, ends)
    return added


def _produce(
    session: Session, planner: CurrentUser, plan: PlanOut, stage: str, starts: int, ends: int
) -> None:
    number = plan.plan_id
    try:
        plan = production_plans.reserve(session, planner, number)
    except AppError:
        session.rollback()
        return  # Nothing of it is in stock.
    if stage == "reserved" or "start" not in plan.actions:
        return
    production_plans.start(session, planner, number)
    keeper = sample_user(session, STOREKEEPER)
    # A plan in progress got its small parts. The castings are still in the yard.
    items = [
        IssuedItem(
            material_id=material.material_id, warehouse_id=held.warehouse_id, quantity=held.quantity
        )
        for material in plan.materials
        for held in material.reservations
        if stage == "completed" or held.warehouse_code != "WH-YARD"
    ]
    production_plans.issue(session, keeper, number, uuid4().hex, PlanIssue(items=items))
    if stage == "completed":
        production_plans.complete(session, planner, number)
    # The services allow no plan that starts in the past, so change the dates afterwards.
    record = session.get(ProductionPlan, number)
    record.start_date = date.today() + timedelta(days=starts)
    record.due_date = date.today() + timedelta(days=ends)
    record.started_at += timedelta(days=starts)
    record.created_at = record.confirmed_at = record.started_at - timedelta(days=3)
    if record.ended_at:
        record.ended_at += timedelta(days=ends)
    session.commit()


def _seed_company(session: Session) -> int:
    """Printed orders need a buyer. Leaves a name that someone entered."""
    current = app_settings.get(session)
    if current.company_name or current.company_address:
        return 0
    names = COMPANY.model_dump(include={"company_name", "company_address"})
    app_settings.replace(session, None, current.model_copy(update=names))
    return 1


def _add(session: Session, create):
    """Return None if the record already exists."""
    try:
        return create()
    except AppError as error:
        session.rollback()
        if error.code in ("code_taken", "name_taken"):
            return None
        raise


def give_logins(session: Session, password: str) -> list[CurrentUser]:
    """Everyone gets the same password."""
    people = [sample_user(session, role_name) for role_name in PEOPLE]
    for person in people:
        users.reset_password(session, None, person.user_id, password)
    return people


def main() -> int:
    parser = argparse.ArgumentParser(description="Add the sample factory. All of it is invented.")
    parser.add_argument("--logins", action="store_true", help="give all people of the sample one password")
    password = None
    if parser.parse_args().logins:
        password = getpass("Password for the people of the sample (at least 12 characters, not shown): ")
        try:
            PasswordReset(password=password)
        except ValidationError as error:
            print(f"Nothing was added. {error.errors()[0]['msg']}", file=sys.stderr)
            return 1

    try:
        with Session(create_db_engine(Settings()), expire_on_commit=False) as session:
            added = seed(session)
            people = give_logins(session, password) if password else []
    except SQLAlchemyError as error:
        print(f"Database error: {first_line(error)}", file=sys.stderr)
        return 1
    for kind, count in added.items():
        print(f"{kind}: {count} added")
    for person in people:
        print(f"Sign in as {person.email}: {person.role_name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
