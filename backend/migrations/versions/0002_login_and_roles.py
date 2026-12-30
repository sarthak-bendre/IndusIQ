"""Login and roles: users, roles, permissions, sessions and the audit log.

Revision: 0002
Follows: 0001
"""

import sqlalchemy as sa
from alembic import op
from migrations.grants import grant_to_app
from sqlalchemy.dialects.oracle import TIMESTAMP

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ADMIN = "Administrator"
WAREHOUSE = "Store/Warehouse Executive"
PLANNER = "Production Planner"
OFFICER = "Procurement Officer"
MANAGER = "Procurement Manager"
FINANCE = "Finance Manager"
VIEWER = "Management Viewer"
ROLES = (ADMIN, WAREHOUSE, PLANNER, OFFICER, MANAGER, FINANCE, VIEWER)

# The starting permissions. After this the Administrator changes them on screen.
PERMISSIONS = (
    ("system.manage", "Manage users, roles and settings", (ADMIN,)),
    ("material.manage", "Edit materials and warehouses", (ADMIN,)),
    ("supplier.manage", "Edit suppliers", (ADMIN, OFFICER, MANAGER)),
    ("stock.view", "View stock", (ADMIN, WAREHOUSE, PLANNER, OFFICER, MANAGER, FINANCE)),
    ("stock.move", "Receive, issue, transfer, adjust and inspect stock", (WAREHOUSE,)),
    ("production.manage", "Manage products, BOMs and production plans", (PLANNER,)),
    ("shortage.view", "View shortages", (ADMIN, PLANNER, OFFICER, MANAGER)),
    ("requisition.create", "Create requisitions", (PLANNER, OFFICER)),
    ("requisition.approve", "Approve requisitions, first step", (MANAGER,)),
    ("requisition.approve_high_value", "Approve high-value requisitions", (FINANCE,)),
    ("purchase_order.manage", "Create and send purchase orders", (OFFICER,)),
    ("supplier.view_prices", "View supplier prices", (OFFICER, MANAGER, FINANCE)),
    ("supplier.view_scores", "View supplier scores", (OFFICER, MANAGER, FINANCE, VIEWER)),
    ("spend.view", "View spend and stock valuation", (MANAGER, FINANCE, VIEWER)),
    ("audit.view", "View the audit log", (ADMIN,)),
    ("assistant.ask", "Ask the assistant", ROLES),
)


def upgrade() -> None:
    roles = op.create_table(
        "roles",
        sa.Column("role_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("role_name", sa.String(60), nullable=False),
        sa.PrimaryKeyConstraint("role_id", name="pk_roles"),
        sa.UniqueConstraint("role_name", name="uq_roles_role_name"),
    )
    permissions = op.create_table(
        "permissions",
        sa.Column("permission_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.PrimaryKeyConstraint("permission_id", name="pk_permissions"),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.role_id"], name="fk_role_permissions_role_id"),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.permission_id"], name="fk_role_permissions_permission_id"
        ),
    )
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])
    op.create_table(
        "users",
        sa.Column("user_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_users"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.role_id"], name="fk_users_role_id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = LOWER(email)", name="ck_users_email_lowercase"),
    )
    op.create_index("ix_users_role_id", "users", ["role_id"])
    op.create_table(
        "refresh_tokens",
        sa.Column("token_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.String(32), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.Column("expires_at", TIMESTAMP(), nullable=False),
        sa.Column("used_at", TIMESTAMP(), nullable=True),
        sa.Column("revoked_at", TIMESTAMP(), nullable=True),
        sa.PrimaryKeyConstraint("token_id", name="pk_refresh_tokens"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], name="fk_refresh_tokens_user_id"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_session_id", "refresh_tokens", ["session_id"])
    op.create_table(
        "audit_logs",
        sa.Column("audit_id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("entity_type", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(254), nullable=True),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("before_data", sa.JSON(), nullable=True),
        sa.Column("after_data", sa.JSON(), nullable=True),
        sa.Column("created_at", TIMESTAMP(), nullable=False),
        sa.PrimaryKeyConstraint("audit_id", name="pk_audit_logs"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], name="fk_audit_logs_user_id"),
    )
    op.create_index("ix_audit_logs_entity_type_entity_id", "audit_logs", ["entity_type", "entity_id"])
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    grant_to_app("roles", "SELECT")
    grant_to_app("permissions", "SELECT")
    grant_to_app("role_permissions", "SELECT", "INSERT", "DELETE")
    grant_to_app("users", "SELECT", "INSERT", "UPDATE")
    grant_to_app("refresh_tokens", "SELECT", "INSERT", "UPDATE", "DELETE")
    # No UPDATE or DELETE: history cannot be rewritten through the API.
    grant_to_app("audit_logs", "SELECT", "INSERT")

    op.bulk_insert(roles, [{"role_name": name} for name in ROLES])
    op.bulk_insert(permissions, [{"code": code, "description": text} for code, text, _ in PERMISSIONS])
    for code, _, role_names in PERMISSIONS:
        names = ", ".join(f"'{name}'" for name in role_names)
        op.execute(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.role_id, p.permission_id FROM roles r CROSS JOIN permissions p "
            f"WHERE p.code = '{code}' AND r.role_name IN ({names})"
        )


def downgrade() -> None:
    for table in ("audit_logs", "refresh_tokens", "users", "role_permissions", "permissions", "roles"):
        op.drop_table(table)
