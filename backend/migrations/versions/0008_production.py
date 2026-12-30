"""Products, BOM versions, production plans, their material requirements and reserved stock.

Revision: 0008
Follows: 0007
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

QUANTITY = sa.Numeric(18, 3)


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("product_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("product_code", sa.String(40), nullable=False),
        sa.Column("product_name", sa.String(120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("product_id", name="pk_products"),
        sa.UniqueConstraint("product_code", name="uq_products_product_code"),
        sa.CheckConstraint("product_code = UPPER(product_code)", name="ck_products_code_uppercase"),
    )

    op.create_table(
        "bom_headers",
        sa.Column("bom_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("bom_id", name="pk_bom_headers"),
        sa.ForeignKeyConstraint(["product_id"], ["products.product_id"], name="fk_bom_headers_product_id"),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], name="fk_bom_headers_created_by"),
        sa.UniqueConstraint("product_id", "version", name="uq_bom_headers_product_id_version"),
        sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_bom_headers_status"),
        sa.CheckConstraint("effective_to >= effective_from", name="ck_bom_headers_effective_to"),
    )
    for column in ("status", "created_by"):
        op.create_index(f"ix_bom_headers_{column}", "bom_headers", [column])

    op.create_table(
        "bom_items",
        sa.Column("bom_item_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("bom_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("quantity_per_unit", QUANTITY, nullable=False),
        sa.Column("scrap_percent", sa.Numeric(5, 2), nullable=False),
        sa.PrimaryKeyConstraint("bom_item_id", name="pk_bom_items"),
        sa.ForeignKeyConstraint(["bom_id"], ["bom_headers.bom_id"], name="fk_bom_items_bom_id"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.material_id"], name="fk_bom_items_material_id"),
        sa.UniqueConstraint("bom_id", "material_id", name="uq_bom_items_bom_id_material_id"),
        sa.CheckConstraint("quantity_per_unit > 0", name="ck_bom_items_quantity_per_unit"),
        sa.CheckConstraint("scrap_percent BETWEEN 0 AND 100", name="ck_bom_items_scrap_percent"),
    )
    op.create_index("ix_bom_items_material_id", "bom_items", ["material_id"])

    op.create_table(
        "production_plans",
        sa.Column("plan_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("bom_id", sa.Integer(), nullable=True),
        sa.Column("planned_quantity", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.Column("confirmed_at", TIMESTAMP(), nullable=True),
        sa.Column("started_at", TIMESTAMP(), nullable=True),
        sa.Column("ended_at", TIMESTAMP(), nullable=True),
        sa.Column("end_reason", sa.String(500), nullable=True),
        sa.PrimaryKeyConstraint("plan_id", name="pk_production_plans"),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.product_id"], name="fk_production_plans_product_id"
        ),
        sa.ForeignKeyConstraint(["bom_id"], ["bom_headers.bom_id"], name="fk_production_plans_bom_id"),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], name="fk_production_plans_created_by"),
        sa.CheckConstraint(
            "status IN ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled')",
            name="ck_production_plans_status",
        ),
        sa.CheckConstraint("planned_quantity > 0", name="ck_production_plans_planned_quantity"),
        sa.CheckConstraint("due_date >= start_date", name="ck_production_plans_due_date"),
        sa.CheckConstraint(
            "status IN ('draft', 'cancelled') OR (bom_id IS NOT NULL AND confirmed_at IS NOT NULL)",
            name="ck_production_plans_confirmed_at",
        ),
        sa.CheckConstraint(
            "status NOT IN ('in_progress', 'completed') OR started_at IS NOT NULL",
            name="ck_production_plans_started_at",
        ),
        sa.CheckConstraint(
            "(status IN ('completed', 'cancelled') AND ended_at IS NOT NULL)"
            " OR (status NOT IN ('completed', 'cancelled') AND ended_at IS NULL)",
            name="ck_production_plans_ended_at",
        ),
    )
    for column in ("product_id", "bom_id", "start_date", "status", "created_by"):
        op.create_index(f"ix_production_plans_{column}", "production_plans", [column])

    op.create_table(
        "material_requirements",
        sa.Column("requirement_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("gross_quantity", QUANTITY, nullable=False),
        sa.Column("issued_quantity", QUANTITY, nullable=False),
        sa.PrimaryKeyConstraint("requirement_id", name="pk_material_requirements"),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["production_plans.plan_id"], name="fk_material_requirements_plan_id"
        ),
        sa.ForeignKeyConstraint(
            ["material_id"], ["materials.material_id"], name="fk_material_requirements_material_id"
        ),
        sa.UniqueConstraint("plan_id", "material_id", name="uq_material_requirements_plan_id_material_id"),
        sa.CheckConstraint("gross_quantity > 0", name="ck_material_requirements_gross_quantity"),
        sa.CheckConstraint(
            "issued_quantity BETWEEN 0 AND gross_quantity", name="ck_material_requirements_issued_quantity"
        ),
    )
    op.create_index("ix_material_requirements_material_id", "material_requirements", ["material_id"])

    op.create_table(
        "stock_reservations",
        sa.Column("reservation_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("quantity", QUANTITY, nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("reservation_id", name="pk_stock_reservations"),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["production_plans.plan_id"], name="fk_stock_reservations_plan_id"
        ),
        sa.ForeignKeyConstraint(
            ["material_id"], ["materials.material_id"], name="fk_stock_reservations_material_id"
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"], ["warehouses.warehouse_id"], name="fk_stock_reservations_warehouse_id"
        ),
        sa.UniqueConstraint(
            "plan_id",
            "material_id",
            "warehouse_id",
            name="uq_stock_reservations_plan_id_material_id_warehouse_id",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_stock_reservations_quantity"),
    )
    for column in ("material_id", "warehouse_id"):
        op.create_index(f"ix_stock_reservations_{column}", "stock_reservations", [column])

    grant_to_app("products", "SELECT", "INSERT", "UPDATE")
    grant_to_app("bom_headers", "SELECT", "INSERT", "UPDATE")
    # Only lines of a draft are ever removed.
    grant_to_app("bom_items", "SELECT", "INSERT", "UPDATE", "DELETE")
    grant_to_app("production_plans", "SELECT", "INSERT", "UPDATE")
    grant_to_app("material_requirements", "SELECT", "INSERT", "UPDATE")
    # A row disappears when the stock is issued or released. The audit log keeps the history.
    grant_to_app("stock_reservations", "SELECT", "INSERT", "UPDATE", "DELETE")


def downgrade() -> None:
    # The balances would otherwise keep stock that no plan holds.
    op.execute("UPDATE inventory SET quantity_reserved = 0 WHERE quantity_reserved > 0")
    for table in (
        "stock_reservations",
        "material_requirements",
        "production_plans",
        "bom_items",
        "bom_headers",
        "products",
    ):
        op.drop_table(table)
