"""Five years of a busy company, for measuring speed. Only for the test schema.

Written straight into empty tables by the database itself, which takes seconds. The services would need
hours. The records follow the same rules, so stock equals its movements and every order has a requisition.
"""

from secrets import token_urlsafe

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Material, Role, Supplier, Warehouse
from app.schemas.users import UserCreate
from app.services.users import create_user
from scripts.sample_people import OFFICER, PEOPLE, PLANNER, STOREKEEPER, sample_user

DAYS = 5 * 365
SIZES = {"materials": 2_000, "suppliers": 200, "warehouses": 6, "requisitions": 12_000, "products": 200}
SIZES |= {"plans": 3_000, "movements": 300_000, "audit entries": 400_000, "old alerts": 6_000}
# Orders follow the requisitions. The last ones are still on their way.
ORDERS, FULLY_RECEIVED, ARRIVED = 11_800, 11_600, 11_700

FAMILIES = ("Deshmukh", "Kulkarni", "Patil", "Shinde", "Jadhav", "Pawar", "Joshi", "Gaikwad", "Bhosale", "More")
TRADES = (
    *("Castings", "Bearings", "Fasteners", "Electricals", "Steel"),
    *("Seals", "Traders", "Tools", "Forge", "Pumps"),
)
TOWNS = ("Pune", "Nashik")
GOODS = ("Ball bearing", "Steel rod", "Mechanical seal", "Hex bolt", "Impeller", "Motor", "Gasket", "Coupling")
STORES = ("Chakan", "Nashik", "Satara", "Kolhapur", "Nagpur", "Aurangabad")

# Every statement can use these. A price depends only on the material, a quantity on the document.
NUMBERS = "(SELECT LEVEL AS {name} FROM dual CONNECT BY LEVEL <= {count})"
START = f"(SYS_EXTRACT_UTC(SYSTIMESTAMP) - NUMTODSINTERVAL({DAYS}, 'DAY'))"
MATERIAL_OF_LINE = "1 + MOD(r * 7 + j * 613, 2000)"
SUPPLIER_OF_ORDER = "1 + MOD(r * 11, 200)"
PRICE = "(10 + MOD({material} * 37, 900))"


def numbers(name: str, count: int) -> str:
    return NUMBERS.format(name=name, count=count)


def after(days: str) -> str:
    """So many days after the first one."""
    return f"{START} + NUMTODSINTERVAL({days}, 'DAY')"


def statements() -> dict[str, str]:
    requisitions = numbers("r", SIZES["requisitions"])
    lines = f"{requisitions} CROSS JOIN {numbers('j', 3)}"
    day = f"(r * {DAYS} / {SIZES['requisitions']})"
    material, price = MATERIAL_OF_LINE, PRICE.format(material=f"({MATERIAL_OF_LINE})")
    order_price = f"ROUND({price} * (0.95 + MOD(r, 11) / 100), 2)"
    quantity = "(10 + MOD(r, 90))"
    plans = SIZES["plans"]
    return {
        "supplier_materials": f"""
            (supplier_id, material_id, unit_price, lead_time_days, min_order_quantity, pack_size, is_active,
             created_at)
            SELECT 1 + MOD(m * 3 + j * 67, 200), m, {PRICE.format(material="m")} + j, 5 + j * 4, 10, 5, TRUE,
                   {START}
            FROM {numbers("m", 2000)} CROSS JOIN {numbers("j", 3)}""",
        # Each material lies in three warehouses. Goods arrive and leave there in turn, with one transfer.
        "stock_movements": f"""
            (material_id, warehouse_id, movement_type, quantity, balance_after, reason, reference_type,
             reference_id, transfer_group_id, performed_by, created_at)
            SELECT m, w, movement_type, quantity,
                   SUM(quantity) OVER (PARTITION BY m, w ORDER BY k), 'Daily work',
                   CASE WHEN movement_type = 'receipt' THEN 'document' END,
                   CASE WHEN movement_type = 'receipt' THEN 'Challan ' || (m * 50 + k) END,
                   CASE WHEN movement_type LIKE 'transfer%' THEN 'T' || m END,
                   :store, created_at
            FROM (
                SELECT m, w, k,
                       CASE WHEN k = 20 AND i = 1 THEN 'transfer_out' WHEN k = 21 AND i = 2 THEN 'transfer_in'
                            WHEN MOD(k, 2) = 0 THEN 'issue' ELSE 'receipt' END AS movement_type,
                       CASE WHEN k = 1 THEN 120 WHEN k = 20 AND i = 1 THEN -5 WHEN k = 21 AND i = 2 THEN 5
                            WHEN MOD(k, 2) = 0 THEN -(20 + MOD(m * k, 30)) ELSE 35 END AS quantity,
                       {after(f"(k - 1) * {DAYS} / 50 + MOD(m * 7 + i * 13, 36)")} AS created_at
                FROM (SELECT m, i, 1 + MOD(m + i, 6) AS w
                      FROM {numbers("m", 2000)} CROSS JOIN {numbers("i", 3)})
                CROSS JOIN {numbers("k", SIZES["movements"] // 6000)}
            ) ORDER BY created_at""",
        "inventory": """
            (material_id, warehouse_id, quantity_on_hand, quantity_reserved)
            SELECT material_id, warehouse_id, SUM(quantity), 0
            FROM stock_movements GROUP BY material_id, warehouse_id""",
        "purchase_requisitions": f"""
            (requested_by, status, justification, total_value, version, submitted_by, submitted_at, created_at)
            SELECT CASE MOD(r, 2) WHEN 0 THEN :planner ELSE :officer END, status, 'Below the safety stock',
                   10000 + MOD(r * 97, 90000), 1, CASE WHEN status <> 'draft' THEN :officer END,
                   CASE WHEN status <> 'draft' THEN {after(day)} END, {after(day)}
            FROM (SELECT r, CASE WHEN r <= {ORDERS} THEN 'ordered' WHEN r <= {ORDERS + 100} THEN 'approved'
                                 WHEN r <= {ORDERS + 180} THEN 'submitted' ELSE 'draft' END AS status
                  FROM {requisitions}) ORDER BY r""",
        "requisition_items": f"""
            (requisition_id, material_id, quantity, estimated_unit_price, preferred_supplier_id)
            SELECT r, {material}, {quantity}, {price} * 1.1, {SUPPLIER_OF_ORDER} FROM {lines} ORDER BY r, j""",
        "supplier_quotations": f"""
            (req_item_id, supplier_id, unit_price, lead_time_days, min_order_quantity, created_at)
            SELECT (r - 1) * 3 + j, 1 + MOD(r * 11 + j * 5, 200), {price}, 7, 10, {after(day)}
            FROM {lines} WHERE MOD(r, 2) = 0""",
        "approvals": f"""
            (document_type, document_id, document_version, step_number, role_id, decision, approver_id,
             decided_at)
            SELECT 'requisition', r, 1, 1, :manager_role,
                   CASE WHEN r <= {ORDERS + 100} THEN 'approved' ELSE 'pending' END,
                   CASE WHEN r <= {ORDERS + 100} THEN :manager END,
                   CASE WHEN r <= {ORDERS + 100} THEN {after(day)} END
            FROM {requisitions} WHERE r <= {ORDERS + 180}""",
        "purchase_orders": f"""
            (requisition_id, supplier_id, warehouse_id, status, expected_date, version, created_by, created_at,
             sent_at)
            SELECT r, {SUPPLIER_OF_ORDER}, 1 + MOD(r, 6),
                   CASE WHEN r <= {FULLY_RECEIVED} THEN 'received' WHEN r <= {ARRIVED} THEN 'partially_received'
                        ELSE 'sent' END,
                   TRUNC(CAST({after(day)} AS DATE)) + CASE WHEN r <= {ARRIVED} THEN 10 ELSE 40 END,
                   1, :officer, {after(day)}, {after(day)}
            FROM {numbers("r", ORDERS)} ORDER BY r""",
        "po_items": f"""
            (po_id, req_item_id, material_id, quantity, unit_price)
            SELECT r, (r - 1) * 3 + j, {material}, {quantity}, {order_price}
            FROM {lines} WHERE r <= {ORDERS} ORDER BY r, j""",
        "goods_receipts": f"""
            (po_id, warehouse_id, status, received_on, delivery_note, received_by, created_at)
            SELECT r, 1 + MOD(r, 6),
                   CASE WHEN r <= {ARRIVED - 20} THEN 'completed' ELSE 'pending_inspection' END,
                   TRUNC(CAST({after(day)} AS DATE)) + 7 + MOD(r, 6), 'Challan ' || r, :store,
                   {after(f"{day} + 7 + MOD(r, 6)")}
            FROM {numbers("r", ARRIVED)} ORDER BY r""",
        "goods_receipt_items": f"""
            (receipt_id, po_item_id, quantity)
            SELECT r, (r - 1) * 3 + j, CASE WHEN r <= {FULLY_RECEIVED} THEN {quantity} ELSE 5 END
            FROM {lines} WHERE r <= {ARRIVED} ORDER BY r, j""",
        "quality_inspections": f"""
            (receipt_item_id, accepted_quantity, rejected_quantity, reason, inspected_by, inspected_at)
            SELECT i.receipt_item_id, i.quantity - bad, bad, CASE WHEN bad > 0 THEN 'Rust on the races' END,
                   :store, {after("1")}
            FROM (SELECT x.*, CASE WHEN MOD(receipt_item_id, 20) = 0 THEN 1 ELSE 0 END AS bad
                  FROM goods_receipt_items x) i
            WHERE i.receipt_id <= {ARRIVED - 20}""",
        "products": f"""
            (product_code, product_name, is_active, created_at)
            SELECT 'PUMP-' || TO_CHAR(p, 'FM000'), 'Water pump ' || p, TRUE, {START}
            FROM {numbers("p", SIZES["products"])} ORDER BY p""",
        "bom_headers": f"""
            (product_id, version, status, effective_from, revision, created_by, created_at)
            SELECT p, 1, 'active', DATE '2020-01-01', 1, :planner, {START}
            FROM {numbers("p", SIZES["products"])} ORDER BY p""",
        "bom_items": f"""
            (bom_id, material_id, quantity_per_unit, scrap_percent)
            SELECT p, 1 + MOD(p * 31 + j * 197, 2000), 1 + MOD(j, 3), 0
            FROM {numbers("p", SIZES["products"])} CROSS JOIN {numbers("j", 10)}""",
        "production_plans": f"""
            (product_id, bom_id, planned_quantity, start_date, due_date, status, version, created_by,
             created_at, confirmed_at, started_at, ended_at)
            SELECT p, p, 20, day, day + 5, status, 1, :planner, {START}, {START},
                   CASE WHEN status = 'completed' THEN {START} END,
                   CASE WHEN status = 'completed' THEN {START} END
            FROM (SELECT n, 1 + MOD(n * 7, {SIZES["products"]}) AS p,
                         TRUNC(SYSDATE) + 30 - ({plans} - n) * {DAYS} / {plans} AS day,
                         CASE WHEN n <= {plans - 40} THEN 'completed' ELSE 'confirmed' END AS status
                  FROM {numbers("n", plans)}) ORDER BY n""",
        "material_requirements": """
            (plan_id, material_id, gross_quantity, issued_quantity)
            SELECT p.plan_id, b.material_id, p.planned_quantity * b.quantity_per_unit,
                   CASE WHEN p.status = 'completed' THEN p.planned_quantity * b.quantity_per_unit ELSE 0 END
            FROM production_plans p JOIN bom_items b ON b.bom_id = p.bom_id""",
        "audit_logs": f"""
            (user_id, entity_type, entity_id, entity_name, action, before_data, after_data, created_at)
            SELECT CASE MOD(n, 3) WHEN 0 THEN :store WHEN 1 THEN :officer ELSE :planner END,
                   CASE MOD(n, 4) WHEN 0 THEN 'login' WHEN 1 THEN 'purchase_order' ELSE 'material' END,
                   CASE MOD(n, 4) WHEN 0 THEN 'user' || MOD(n, 100) || '@example.com'
                                  ELSE '' || MOD(n, 2000) END,
                   'Record ' || n, CASE MOD(n, 4) WHEN 0 THEN 'succeeded' ELSE 'updated' END,
                   JSON('{{"note":"before"}}'), JSON('{{"note":"after"}}'),
                   {after(f"n * {DAYS} / {SIZES['audit entries']}")}
            FROM (SELECT (a - 1) * 1000 + b AS n
                  FROM {numbers("a", SIZES["audit entries"] // 1000)} CROSS JOIN {numbers("b", 1000)})
            ORDER BY n""",
        "alerts": f"""
            (kind, subject_id, details, raised_at, closed_at)
            SELECT 'reorder', 1 + MOD(n, 2000), JSON('{{}}'), {after(f"n / 4")}, {after(f"n / 4 + 2")}
            FROM {numbers("n", SIZES["old alerts"])} ORDER BY n""",
    }


def fill(session: Session) -> None:
    """Needs tables that never held anything, because records are linked by the numbers they will get."""
    people = {role: sample_user(session, role) for role in PEOPLE}
    roles = {role.role_name: role.role_id for role in session.scalars(select(Role))}
    admin = {"name": "Meera Kulkarni", "email": "meera.kulkarni@example.com", "password": token_urlsafe(32)}
    create_user(session, None, UserCreate(role_id=roles["Administrator"], **admin))
    ids = {
        "store": people[STOREKEEPER].user_id,
        "planner": people[PLANNER].user_id,
        "officer": people[OFFICER].user_id,
        "manager": people["Procurement Manager"].user_id,
        "manager_role": roles["Procurement Manager"],
    }
    for number in range(1, SIZES["materials"] + 1):
        session.add(
            Material(
                material_code=f"MAT-{number:05}",
                material_name=f"{GOODS[number % len(GOODS)]}, size {number}",
                category=GOODS[number % len(GOODS)],
                unit="pcs",
                standard_cost=10 + number * 37 % 900,
                safety_stock=number % 5 * 20,
                # One in ten has a level that someone typed in, and most of these have fallen below it.
                reorder_level=400 if number % 10 == 7 else None,
            )
        )
        if number % 500 == 0:
            session.flush()
    for town in TOWNS:
        for family in FAMILIES:
            for trade in TRADES:
                session.add(Supplier(name=f"{family} {trade} {town}"))
    for number, town in enumerate(STORES, start=1):
        session.add(Warehouse(warehouse_code=f"WH-{number}", warehouse_name=f"{town} store"))
    session.flush()
    # The app gives up on a query after ten seconds. These may take longer.
    session.connection().connection.driver_connection.call_timeout = 0
    for table, statement in statements().items():
        insert = text(f"INSERT INTO {table} {statement}")
        session.execute(insert, {name: ids[name] for name in insert.compile().params})
    session.commit()
