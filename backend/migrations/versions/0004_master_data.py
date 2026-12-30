"""Master data: materials, warehouses, suppliers and what each supplier sells.

Revision: 0004
Follows: 0003
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

QUANTITY = sa.Numeric(18, 3)
MONEY = sa.Numeric(18, 4)


def upgrade() -> None:
    op.create_table(
        "materials",
        sa.Column("material_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("material_code", sa.String(40), nullable=False),
        sa.Column("material_name", sa.String(120), nullable=False),
        sa.Column("category", sa.String(60), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("standard_cost", MONEY, nullable=False),
        sa.Column("safety_stock", QUANTITY, nullable=False),
        sa.Column("reorder_level", QUANTITY, nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("material_id", name="pk_materials"),
        sa.UniqueConstraint("material_code", name="uq_materials_material_code"),
        sa.CheckConstraint("material_code = UPPER(material_code)", name="ck_materials_code_uppercase"),
        sa.CheckConstraint("standard_cost >= 0", name="ck_materials_standard_cost"),
        sa.CheckConstraint("safety_stock >= 0", name="ck_materials_safety_stock"),
        sa.CheckConstraint("reorder_level >= 0", name="ck_materials_reorder_level"),
    )
    op.create_index("ix_materials_category", "materials", ["category"])

    op.create_table(
        "warehouses",
        sa.Column("warehouse_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("warehouse_code", sa.String(40), nullable=False),
        sa.Column("warehouse_name", sa.String(120), nullable=False),
        sa.Column("location", sa.String(200), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("warehouse_id", name="pk_warehouses"),
        sa.UniqueConstraint("warehouse_code", name="uq_warehouses_warehouse_code"),
        sa.CheckConstraint("warehouse_code = UPPER(warehouse_code)", name="ck_warehouses_code_uppercase"),
    )

    op.create_table(
        "suppliers",
        sa.Column("supplier_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("name_key", sa.String(120), sa.Computed("LOWER(name)", persisted=False), nullable=False),
        sa.Column("contact_person", sa.String(120), nullable=True),
        sa.Column("email", sa.String(254), nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("payment_terms", sa.String(120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("supplier_id", name="pk_suppliers"),
        sa.UniqueConstraint("name_key", name="uq_suppliers_name_key"),
    )

    op.create_table(
        "supplier_materials",
        sa.Column("supplier_material_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("supplier_part_number", sa.String(60), nullable=True),
        sa.Column("unit_price", MONEY, nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=False),
        sa.Column("min_order_quantity", QUANTITY, nullable=False),
        sa.Column("pack_size", QUANTITY, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("supplier_material_id", name="pk_supplier_materials"),
        sa.ForeignKeyConstraint(
            ["supplier_id"], ["suppliers.supplier_id"], name="fk_supplier_materials_supplier_id"
        ),
        sa.ForeignKeyConstraint(
            ["material_id"], ["materials.material_id"], name="fk_supplier_materials_material_id"
        ),
        sa.UniqueConstraint(
            "supplier_id", "material_id", name="uq_supplier_materials_supplier_id_material_id"
        ),
        sa.CheckConstraint("unit_price >= 0", name="ck_supplier_materials_unit_price"),
        sa.CheckConstraint("lead_time_days BETWEEN 0 AND 730", name="ck_supplier_materials_lead_time_days"),
        sa.CheckConstraint("min_order_quantity > 0", name="ck_supplier_materials_min_order_quantity"),
        sa.CheckConstraint("pack_size > 0", name="ck_supplier_materials_pack_size"),
    )
    op.create_index("ix_supplier_materials_material_id", "supplier_materials", ["material_id"])

    # No DELETE: these records are deactivated, so history keeps pointing at them.
    for table in TABLES:
        grant_to_app(table, "SELECT", "INSERT", "UPDATE")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)


TABLES = ("materials", "warehouses", "suppliers", "supplier_materials")
