"""Keep the name of the changed record in the audit log.

Revision: 0003
Follows: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_logs", sa.Column("entity_name", sa.String(254), nullable=True))
    for entity_type, table, key, name in (("user", "users", "user_id", "name"), ("role", "roles", "role_id", "role_name")):
        op.execute(
            f"UPDATE audit_logs a SET entity_name = "
            f"(SELECT t.{name} FROM {table} t WHERE TO_CHAR(t.{key}) = a.entity_id) "
            f"WHERE a.entity_type = '{entity_type}'"
        )


def downgrade() -> None:
    op.drop_column("audit_logs", "entity_name")
