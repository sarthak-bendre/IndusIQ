"""Purchase orders, deliveries, inspections and settings.

Revision: 0007
Follows: 0006
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

QUANTITY = sa.Numeric(18, 3)
MONEY = sa.Numeric(18, 4)


def upgrade() -> None:
    op.create_table(
        "purchase_orders",
        sa.Column("po_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("requisition_id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("expected_date", sa.Date(), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.Column("sent_at", TIMESTAMP(), nullable=True),
        sa.Column("ended_at", TIMESTAMP(), nullable=True),
        sa.Column("end_reason", sa.String(500), nullable=True),
        sa.PrimaryKeyConstraint("po_id", name="pk_purchase_orders"),
        sa.ForeignKeyConstraint(
            ["requisition_id"],
            ["purchase_requisitions.requisition_id"],
            name="fk_purchase_orders_requisition_id",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"], ["suppliers.supplier_id"], name="fk_purchase_orders_supplier_id"
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"], ["warehouses.warehouse_id"], name="fk_purchase_orders_warehouse_id"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], name="fk_purchase_orders_created_by"),
        sa.CheckConstraint(
            "status IN ('draft', 'sent', 'partially_received', 'received', 'closed', 'cancelled')",
            name="ck_purchase_orders_status",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'cancelled') OR sent_at IS NOT NULL", name="ck_purchase_orders_sent_at"
        ),
        sa.CheckConstraint(
            "(status IN ('closed', 'cancelled') AND ended_at IS NOT NULL)"
            " OR (status NOT IN ('closed', 'cancelled') AND ended_at IS NULL)",
            name="ck_purchase_orders_ended_at",
        ),
    )
    for column in ("requisition_id", "supplier_id", "warehouse_id", "status", "expected_date", "created_by"):
        op.create_index(f"ix_purchase_orders_{column}", "purchase_orders", [column])

    op.create_table(
        "po_items",
        sa.Column("po_item_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("po_id", sa.Integer(), nullable=False),
        sa.Column("req_item_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("quantity", QUANTITY, nullable=False),
        sa.Column("unit_price", MONEY, nullable=False),
        sa.PrimaryKeyConstraint("po_item_id", name="pk_po_items"),
        sa.ForeignKeyConstraint(["po_id"], ["purchase_orders.po_id"], name="fk_po_items_po_id"),
        sa.ForeignKeyConstraint(
            ["req_item_id"], ["requisition_items.req_item_id"], name="fk_po_items_req_item_id"
        ),
        sa.ForeignKeyConstraint(["material_id"], ["materials.material_id"], name="fk_po_items_material_id"),
        sa.UniqueConstraint("po_id", "req_item_id", name="uq_po_items_po_id_req_item_id"),
        sa.CheckConstraint("quantity > 0", name="ck_po_items_quantity"),
        sa.CheckConstraint("unit_price > 0", name="ck_po_items_unit_price"),
    )
    for column in ("req_item_id", "material_id"):
        op.create_index(f"ix_po_items_{column}", "po_items", [column])

    op.create_table(
        "goods_receipts",
        sa.Column("receipt_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("po_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("delivery_note", sa.String(60), nullable=True),
        sa.Column("received_by", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("receipt_id", name="pk_goods_receipts"),
        sa.ForeignKeyConstraint(["po_id"], ["purchase_orders.po_id"], name="fk_goods_receipts_po_id"),
        sa.ForeignKeyConstraint(
            ["warehouse_id"], ["warehouses.warehouse_id"], name="fk_goods_receipts_warehouse_id"
        ),
        sa.ForeignKeyConstraint(["received_by"], ["users.user_id"], name="fk_goods_receipts_received_by"),
        sa.CheckConstraint("status IN ('pending_inspection', 'completed')", name="ck_goods_receipts_status"),
    )
    for column in ("po_id", "warehouse_id", "status", "received_on", "received_by"):
        op.create_index(f"ix_goods_receipts_{column}", "goods_receipts", [column])

    op.create_table(
        "goods_receipt_items",
        sa.Column("receipt_item_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("receipt_id", sa.Integer(), nullable=False),
        sa.Column("po_item_id", sa.Integer(), nullable=False),
        sa.Column("quantity", QUANTITY, nullable=False),
        sa.PrimaryKeyConstraint("receipt_item_id", name="pk_goods_receipt_items"),
        sa.ForeignKeyConstraint(
            ["receipt_id"], ["goods_receipts.receipt_id"], name="fk_goods_receipt_items_receipt_id"
        ),
        sa.ForeignKeyConstraint(
            ["po_item_id"], ["po_items.po_item_id"], name="fk_goods_receipt_items_po_item_id"
        ),
        sa.UniqueConstraint("receipt_id", "po_item_id", name="uq_goods_receipt_items_receipt_id_po_item_id"),
        sa.CheckConstraint("quantity > 0", name="ck_goods_receipt_items_quantity"),
    )
    op.create_index("ix_goods_receipt_items_po_item_id", "goods_receipt_items", ["po_item_id"])

    op.create_table(
        "quality_inspections",
        sa.Column("inspection_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("receipt_item_id", sa.Integer(), nullable=False),
        sa.Column("accepted_quantity", QUANTITY, nullable=False),
        sa.Column("rejected_quantity", QUANTITY, nullable=False),
        sa.Column("reason", sa.String(200), nullable=True),
        sa.Column("inspected_by", sa.Integer(), nullable=False),
        sa.Column("inspected_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("inspection_id", name="pk_quality_inspections"),
        sa.ForeignKeyConstraint(
            ["receipt_item_id"],
            ["goods_receipt_items.receipt_item_id"],
            name="fk_quality_inspections_receipt_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["inspected_by"], ["users.user_id"], name="fk_quality_inspections_inspected_by"
        ),
        sa.UniqueConstraint("receipt_item_id", name="uq_quality_inspections_receipt_item_id"),
        sa.CheckConstraint(
            "accepted_quantity >= 0 AND rejected_quantity >= 0 AND accepted_quantity + rejected_quantity > 0",
            name="ck_quality_inspections_quantities",
        ),
        sa.CheckConstraint(
            "rejected_quantity = 0 OR reason IS NOT NULL", name="ck_quality_inspections_reason"
        ),
    )
    op.create_index("ix_quality_inspections_inspected_by", "quality_inspections", ["inspected_by"])

    op.create_table(
        "app_settings",
        sa.Column("setting_name", sa.String(60), nullable=False),
        sa.Column("setting_value", sa.String(500), nullable=True),
        sa.PrimaryKeyConstraint("setting_name", name="pk_app_settings"),
    )
    for name, value in (("company_name", "NULL"), ("company_address", "NULL"), ("over_receipt_percent", "'0'")):
        op.execute(f"INSERT INTO app_settings (setting_name, setting_value) VALUES ('{name}', {value})")

    grant_to_app("purchase_orders", "SELECT", "INSERT", "UPDATE")
    # Only lines of a draft are ever removed.
    grant_to_app("po_items", "SELECT", "INSERT", "UPDATE", "DELETE")
    grant_to_app("goods_receipts", "SELECT", "INSERT", "UPDATE")
    # What arrived and what the inspection said is never rewritten.
    grant_to_app("goods_receipt_items", "SELECT", "INSERT")
    grant_to_app("quality_inspections", "SELECT", "INSERT")
    grant_to_app("app_settings", "SELECT", "UPDATE")


def downgrade() -> None:
    for table in (
        "app_settings",
        "quality_inspections",
        "goods_receipt_items",
        "goods_receipts",
        "po_items",
        "purchase_orders",
    ):
        op.drop_table(table)
