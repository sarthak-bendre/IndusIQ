"""Alerts, the price of each order compared with the one before, and the planning periods.

Revision: 0010
Follows: 0009
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

PERIODS = {
    "usage_days": 90,
    "order_days": 30,
    "slow_days": 90,
    "excess_days": 180,
    "price_increase_percent": 10,
}
# One row for each line of an order that the supplier has, if the material was ordered before. It is
# compared with the last order before it, from whichever supplier. A cancelled order set no price.
PRICE_CHANGES = """
    SELECT po_item_id, po_id, supplier_id, material_id, status, sent_at, quantity, unit_price,
           previous_po_id, previous_supplier_id, previous_price,
           ROUND(100 * (unit_price - previous_price) / previous_price, 1) AS increase_percent,
           ROUND(quantity * (unit_price - previous_price), 4) AS extra_cost
    FROM (
        SELECT l.po_item_id, o.po_id, o.supplier_id, l.material_id, o.status, o.sent_at,
               l.quantity, l.unit_price,
               LAG(o.po_id) OVER (PARTITION BY l.material_id ORDER BY o.sent_at, o.po_id) AS previous_po_id,
               LAG(o.supplier_id) OVER (PARTITION BY l.material_id ORDER BY o.sent_at, o.po_id)
                   AS previous_supplier_id,
               LAG(l.unit_price) OVER (PARTITION BY l.material_id ORDER BY o.sent_at, o.po_id)
                   AS previous_price
        FROM po_items l
        JOIN purchase_orders o ON o.po_id = l.po_id
        WHERE o.status NOT IN ('draft', 'cancelled')
    )
    WHERE previous_po_id IS NOT NULL
"""
# One row for each material, over all warehouses. Whether that is enough depends on use, deliveries and
# plans, so services/reorder.py works it out. Until now, the view compared it with one fixed level.
MATERIAL_STOCK = """
    SELECT m.material_id,
           COALESCE(SUM(b.quantity_on_hand), 0) AS quantity_on_hand,
           COALESCE(SUM(ROUND(b.quantity_on_hand * m.standard_cost, 4)), 0) AS stock_value
    FROM materials m
    LEFT JOIN inventory b ON b.material_id = m.material_id
    GROUP BY m.material_id
"""
MATERIAL_STOCK_BEFORE = """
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
"""


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("alert_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("raised_at", TIMESTAMP(), nullable=False),
        sa.Column("closed_at", TIMESTAMP(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('shortage', 'reorder', 'late_order', 'approval', 'price_increase')",
            name=op.f("ck_alerts_kind"),
        ),
        sa.PrimaryKeyConstraint("alert_id", name=op.f("pk_alerts")),
        sa.UniqueConstraint(
            "kind", "subject_id", "closed_at", name=op.f("uq_alerts_kind_subject_id_closed_at")
        ),
    )
    op.create_index(op.f("ix_alerts_closed_at"), "alerts", ["closed_at"])
    op.create_table(
        "alert_checks",
        sa.Column("check_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("checked_at", TIMESTAMP(), nullable=True),
        sa.CheckConstraint("check_id = 1", name=op.f("ck_alert_checks_check_id")),
        sa.PrimaryKeyConstraint("check_id", name=op.f("pk_alert_checks")),
    )
    op.create_table(
        "alert_views",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("last_alert_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], name=op.f("fk_alert_views_user_id")),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_alert_views")),
    )
    op.execute("INSERT INTO alert_checks (check_id) VALUES (1)")
    grant_to_app("alerts", "SELECT", "INSERT", "UPDATE")
    grant_to_app("alert_checks", "SELECT", "UPDATE")
    grant_to_app("alert_views", "SELECT", "INSERT", "UPDATE")

    op.execute(f"CREATE VIEW v_price_changes AS {PRICE_CHANGES}")
    grant_to_app("v_price_changes", "SELECT")
    op.execute(f"CREATE OR REPLACE VIEW v_material_stock AS {MATERIAL_STOCK}")
    for name, value in PERIODS.items():
        op.execute(f"INSERT INTO app_settings (setting_name, setting_value) VALUES ('{name}', '{value}')")


def downgrade() -> None:
    names = ", ".join(f"'{name}'" for name in PERIODS)
    op.execute(f"DELETE FROM app_settings WHERE setting_name IN ({names})")
    op.execute(f"CREATE OR REPLACE VIEW v_material_stock AS {MATERIAL_STOCK_BEFORE}")
    op.execute("DROP VIEW v_price_changes")
    op.drop_table("alert_views")
    op.drop_table("alert_checks")
    op.drop_table("alerts")
