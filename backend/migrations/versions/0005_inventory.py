"""Stock: balances, movements, and protection against sending the same request twice.

Revision: 0005
Follows: 0004
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

QUANTITY = sa.Numeric(18, 3)


def upgrade() -> None:
    op.create_table(
        "inventory",
        sa.Column("inventory_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("quantity_on_hand", QUANTITY, nullable=False),
        sa.Column("quantity_reserved", QUANTITY, nullable=False),
        sa.PrimaryKeyConstraint("inventory_id", name="pk_inventory"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.material_id"], name="fk_inventory_material_id"),
        sa.ForeignKeyConstraint(
            ["warehouse_id"], ["warehouses.warehouse_id"], name="fk_inventory_warehouse_id"
        ),
        sa.UniqueConstraint("material_id", "warehouse_id", name="uq_inventory_material_id_warehouse_id"),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_inventory_quantity_on_hand"),
        sa.CheckConstraint(
            "quantity_reserved BETWEEN 0 AND quantity_on_hand", name="ck_inventory_quantity_reserved"
        ),
    )
    op.create_index("ix_inventory_warehouse_id", "inventory", ["warehouse_id"])

    op.create_table(
        "stock_movements",
        sa.Column("movement_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("movement_type", sa.String(20), nullable=False),
        sa.Column("quantity", QUANTITY, nullable=False),
        sa.Column("balance_after", QUANTITY, nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("reference_type", sa.String(30), nullable=True),
        sa.Column("reference_id", sa.String(60), nullable=True),
        sa.Column("transfer_group_id", sa.String(32), nullable=True),
        sa.Column("performed_by", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("movement_id", name="pk_stock_movements"),
        sa.ForeignKeyConstraint(
            ["material_id"], ["materials.material_id"], name="fk_stock_movements_material_id"
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"], ["warehouses.warehouse_id"], name="fk_stock_movements_warehouse_id"
        ),
        sa.ForeignKeyConstraint(["performed_by"], ["users.user_id"], name="fk_stock_movements_performed_by"),
        # What comes in is positive and what goes out is negative, so the sum is the balance.
        sa.CheckConstraint(
            "(movement_type IN ('receipt', 'transfer_in') AND quantity > 0)"
            " OR (movement_type IN ('issue', 'transfer_out') AND quantity < 0)"
            " OR (movement_type = 'adjustment' AND quantity <> 0)",
            name="ck_stock_movements_quantity",
        ),
        sa.CheckConstraint(
            "(movement_type IN ('transfer_in', 'transfer_out') AND transfer_group_id IS NOT NULL)"
            " OR (movement_type NOT IN ('transfer_in', 'transfer_out') AND transfer_group_id IS NULL)",
            name="ck_stock_movements_transfer_group_id",
        ),
        sa.CheckConstraint("balance_after >= 0", name="ck_stock_movements_balance_after"),
        sa.CheckConstraint(
            "(reference_type IS NULL AND reference_id IS NULL)"
            " OR (reference_type IS NOT NULL AND reference_id IS NOT NULL)",
            name="ck_stock_movements_reference",
        ),
    )
    op.create_index(
        "ix_stock_movements_material_id_warehouse_id", "stock_movements", ["material_id", "warehouse_id"]
    )
    for column in ("warehouse_id", "transfer_group_id", "performed_by", "created_at"):
        op.create_index(f"ix_stock_movements_{column}", "stock_movements", [column])

    op.create_table(
        "idempotency_keys",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(80), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response", sa.JSON(), nullable=True),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "request_key", name="pk_idempotency_keys"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], name="fk_idempotency_keys_user_id"),
    )

    grant_to_app("inventory", "SELECT", "INSERT", "UPDATE")
    # No UPDATE or DELETE: history cannot be rewritten. A mistake is corrected with a new movement.
    grant_to_app("stock_movements", "SELECT", "INSERT")
    grant_to_app("idempotency_keys", "SELECT", "INSERT", "UPDATE")


def downgrade() -> None:
    for table in ("idempotency_keys", "stock_movements", "inventory"):
        op.drop_table(table)
