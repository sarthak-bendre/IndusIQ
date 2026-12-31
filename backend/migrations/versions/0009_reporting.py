"""Views for the dashboard and the reports, and the weights of the supplier score.

Each view holds facts, one row for each document. Queries only filter them and add them up, so a figure
is worked out in one way everywhere.

Revision: 0009
Follows: 0008
"""

from alembic import op
from migrations.grants import grant_to_app

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

VIEWS = {
    # One row for each inspected line of a delivery. What was rejected costs nothing, so it is no spend.
    # Without a standard cost there is nothing to compare a price with, so standard_value is empty.
    "v_inspected_goods": """
        SELECT i.receipt_item_id, r.receipt_id, r.received_on, o.po_id, o.supplier_id, l.material_id,
               l.unit_price, i.quantity, q.accepted_quantity, q.rejected_quantity, q.reason,
               ROUND(i.quantity * l.unit_price, 4) AS inspected_value,
               ROUND(q.accepted_quantity * l.unit_price, 4) AS spend,
               ROUND(q.accepted_quantity * NULLIF(m.standard_cost, 0), 4) AS standard_value
        FROM quality_inspections q
        JOIN goods_receipt_items i ON i.receipt_item_id = q.receipt_item_id
        JOIN goods_receipts r ON r.receipt_id = i.receipt_id
        JOIN po_items l ON l.po_item_id = i.po_item_id
        JOIN purchase_orders o ON o.po_id = l.po_id
        JOIN materials m ON m.material_id = l.material_id
    """,
    # One row for each order the supplier has. It is on time if everything had arrived by the agreed day.
    # Goods count when they arrive: whether they were any good is a matter of quality, not of delivery.
    "v_order_deliveries": """
        SELECT o.po_id, o.supplier_id, o.status, o.expected_date,
               MAX(a.last_received_on) AS last_received_on,
               MIN(CASE WHEN COALESCE(a.quantity, 0) >= l.quantity THEN 1 ELSE 0 END) AS is_complete,
               MIN(CASE WHEN COALESCE(a.quantity_in_time, 0) >= l.quantity THEN 1 ELSE 0 END) AS is_on_time,
               SUM(ROUND(l.quantity * l.unit_price, 4)) AS ordered_value,
               SUM(ROUND(LEAST(COALESCE(a.quantity, 0), l.quantity) * l.unit_price, 4)) AS arrived_value
        FROM purchase_orders o
        JOIN po_items l ON l.po_id = o.po_id
        LEFT JOIN (
            SELECT i.po_item_id, SUM(i.quantity) AS quantity, MAX(r.received_on) AS last_received_on,
                   SUM(CASE WHEN r.received_on <= p.expected_date THEN i.quantity ELSE 0 END)
                       AS quantity_in_time
            FROM goods_receipt_items i
            JOIN goods_receipts r ON r.receipt_id = i.receipt_id
            JOIN purchase_orders p ON p.po_id = r.po_id
            GROUP BY i.po_item_id
        ) a ON a.po_item_id = l.po_item_id
        WHERE o.status NOT IN ('draft', 'cancelled')
        GROUP BY o.po_id, o.supplier_id, o.status, o.expected_date
    """,
    # One row for each material, over all warehouses. Stock is low when what is free has come down to the
    # reorder level or, without one, to the safety stock.
    "v_material_stock": """
        SELECT material_id, quantity_on_hand, quantity_reserved,
               quantity_on_hand - quantity_reserved AS quantity_available,
               low_stock_level, stock_value,
               CASE WHEN is_active AND low_stock_level > 0
                         AND quantity_on_hand - quantity_reserved <= low_stock_level
                    THEN 1 ELSE 0 END AS is_low
        FROM (
            SELECT m.material_id, m.is_active,
                   COALESCE(m.reorder_level, m.safety_stock) AS low_stock_level,
                   COALESCE(SUM(b.quantity_on_hand), 0) AS quantity_on_hand,
                   COALESCE(SUM(b.quantity_reserved), 0) AS quantity_reserved,
                   COALESCE(SUM(ROUND(b.quantity_on_hand * m.standard_cost, 4)), 0) AS stock_value
            FROM materials m
            LEFT JOIN inventory b ON b.material_id = m.material_id
            GROUP BY m.material_id, m.is_active, COALESCE(m.reorder_level, m.safety_stock)
        )
    """,
}
WEIGHTS = {"delivery": 35, "quality": 30, "cost": 20, "reliability": 15}


def upgrade() -> None:
    for name, query in VIEWS.items():
        op.execute(f"CREATE VIEW {name} AS {query}")
        grant_to_app(name, "SELECT")
    for part, weight in WEIGHTS.items():
        op.execute(
            "INSERT INTO app_settings (setting_name, setting_value)"
            f" VALUES ('score_weight_{part}', '{weight}')"
        )


def downgrade() -> None:
    op.execute("DELETE FROM app_settings WHERE setting_name LIKE 'score_weight_%'")
    for name in VIEWS:
        op.execute(f"DROP VIEW {name}")
