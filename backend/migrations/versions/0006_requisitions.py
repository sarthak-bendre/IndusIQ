"""Requisitions, supplier quotations, approval rules and approvals.

Revision: 0006
Follows: 0005
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

QUANTITY = sa.Numeric(18, 3)
MONEY = sa.Numeric(18, 4)


def upgrade() -> None:
    op.create_table(
        "purchase_requisitions",
        sa.Column("requisition_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("requested_by", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("justification", sa.String(500), nullable=False),
        sa.Column("needed_by", sa.Date(), nullable=True),
        sa.Column("total_value", MONEY, nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("submitted_by", sa.Integer(), nullable=True),
        sa.Column("submitted_at", TIMESTAMP(), nullable=True),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("requisition_id", name="pk_purchase_requisitions"),
        sa.ForeignKeyConstraint(
            ["requested_by"], ["users.user_id"], name="fk_purchase_requisitions_requested_by"
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"], ["users.user_id"], name="fk_purchase_requisitions_submitted_by"
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'rejected', 'partly_ordered', 'ordered')",
            name="ck_purchase_requisitions_status",
        ),
        sa.CheckConstraint(
            "status = 'draft' OR (total_value IS NOT NULL AND submitted_by IS NOT NULL"
            " AND submitted_at IS NOT NULL)",
            name="ck_purchase_requisitions_submitted",
        ),
        sa.CheckConstraint("total_value >= 0", name="ck_purchase_requisitions_total_value"),
    )
    for column in ("requested_by", "status", "submitted_by"):
        op.create_index(f"ix_purchase_requisitions_{column}", "purchase_requisitions", [column])

    op.create_table(
        "requisition_items",
        sa.Column("req_item_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("requisition_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("quantity", QUANTITY, nullable=False),
        sa.Column("estimated_unit_price", MONEY, nullable=True),
        sa.Column("preferred_supplier_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("req_item_id", name="pk_requisition_items"),
        sa.ForeignKeyConstraint(
            ["requisition_id"],
            ["purchase_requisitions.requisition_id"],
            name="fk_requisition_items_requisition_id",
        ),
        sa.ForeignKeyConstraint(
            ["material_id"], ["materials.material_id"], name="fk_requisition_items_material_id"
        ),
        sa.ForeignKeyConstraint(
            ["preferred_supplier_id"],
            ["suppliers.supplier_id"],
            name="fk_requisition_items_preferred_supplier_id",
        ),
        sa.UniqueConstraint(
            "requisition_id", "material_id", name="uq_requisition_items_requisition_id_material_id"
        ),
        sa.CheckConstraint("quantity > 0", name="ck_requisition_items_quantity"),
        sa.CheckConstraint("estimated_unit_price > 0", name="ck_requisition_items_estimated_unit_price"),
    )
    for column in ("material_id", "preferred_supplier_id"):
        op.create_index(f"ix_requisition_items_{column}", "requisition_items", [column])

    op.create_table(
        "supplier_quotations",
        sa.Column("quotation_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("req_item_id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("reference", sa.String(60), nullable=True),
        sa.Column("unit_price", MONEY, nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=False),
        sa.Column("min_order_quantity", QUANTITY, nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("quotation_id", name="pk_supplier_quotations"),
        sa.ForeignKeyConstraint(
            ["req_item_id"], ["requisition_items.req_item_id"], name="fk_supplier_quotations_req_item_id"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"], ["suppliers.supplier_id"], name="fk_supplier_quotations_supplier_id"
        ),
        sa.UniqueConstraint(
            "req_item_id", "supplier_id", name="uq_supplier_quotations_req_item_id_supplier_id"
        ),
        sa.CheckConstraint("unit_price > 0", name="ck_supplier_quotations_unit_price"),
        sa.CheckConstraint(
            "lead_time_days BETWEEN 0 AND 730", name="ck_supplier_quotations_lead_time_days"
        ),
        sa.CheckConstraint("min_order_quantity > 0", name="ck_supplier_quotations_min_order_quantity"),
    )
    op.create_index("ix_supplier_quotations_supplier_id", "supplier_quotations", ["supplier_id"])

    op.create_table(
        "approval_rules",
        sa.Column("step_number", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("above_value", MONEY, nullable=False),
        sa.PrimaryKeyConstraint("step_number", name="pk_approval_rules"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.role_id"], name="fk_approval_rules_role_id"),
        sa.UniqueConstraint("role_id", name="uq_approval_rules_role_id"),
        sa.CheckConstraint("step_number >= 1", name="ck_approval_rules_step_number"),
        sa.CheckConstraint(
            "(step_number = 1 AND above_value = 0) OR (step_number > 1 AND above_value > 0)",
            name="ck_approval_rules_above_value",
        ),
    )

    op.create_table(
        "approvals",
        sa.Column("approval_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("document_type", sa.String(30), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("document_version", sa.Integer(), nullable=False),
        sa.Column("step_number", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("approver_id", sa.Integer(), nullable=True),
        sa.Column("comments", sa.String(500), nullable=True),
        sa.Column("decided_at", TIMESTAMP(), nullable=True),
        sa.PrimaryKeyConstraint("approval_id", name="pk_approvals"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.role_id"], name="fk_approvals_role_id"),
        sa.ForeignKeyConstraint(["approver_id"], ["users.user_id"], name="fk_approvals_approver_id"),
        sa.UniqueConstraint(
            "document_type",
            "document_id",
            "document_version",
            "step_number",
            name="uq_approvals_document_type_document_id_document_version_step_number",
        ),
        sa.CheckConstraint(
            "decision IN ('waiting', 'pending', 'approved', 'rejected', 'not_needed')",
            name="ck_approvals_decision",
        ),
        sa.CheckConstraint(
            "(decision IN ('approved', 'rejected') AND approver_id IS NOT NULL AND decided_at IS NOT NULL)"
            " OR (decision NOT IN ('approved', 'rejected') AND approver_id IS NULL AND decided_at IS NULL)",
            name="ck_approvals_approver",
        ),
        sa.CheckConstraint(
            "decision <> 'rejected' OR comments IS NOT NULL", name="ck_approvals_comments"
        ),
    )
    for column in ("role_id", "decision", "approver_id"):
        op.create_index(f"ix_approvals_{column}", "approvals", [column])

    grant_to_app("purchase_requisitions", "SELECT", "INSERT", "UPDATE")
    # Only lines and quotations of a draft are ever removed.
    grant_to_app("requisition_items", "SELECT", "INSERT", "UPDATE", "DELETE")
    grant_to_app("supplier_quotations", "SELECT", "INSERT", "UPDATE", "DELETE")
    grant_to_app("approval_rules", "SELECT", "INSERT", "DELETE")
    grant_to_app("approvals", "SELECT", "INSERT", "UPDATE")

    # Example limits. The Administrator changes them on screen.
    for step, role, above in ((1, "Procurement Manager", 0), (2, "Finance Manager", 100000)):
        op.execute(
            "INSERT INTO approval_rules (step_number, role_id, above_value) "
            f"SELECT {step}, role_id, {above} FROM roles WHERE role_name = '{role}'"
        )


def downgrade() -> None:
    for table in (
        "approvals",
        "approval_rules",
        "supplier_quotations",
        "requisition_items",
        "purchase_requisitions",
    ):
        op.drop_table(table)
