"""An index in the order of the movement list.

The list is sorted by time and then by number. The old index held only the time, so Oracle sorted all
movements to show the newest 25. With 300,000 of them that took 0.25 seconds, and more every year.

Revision: 0011
Follows: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

BY_TIME = "ix_stock_movements_created_at"
BY_TIME_AND_NUMBER = "ix_stock_movements_created_at_movement_id"


def upgrade() -> None:
    op.create_index(BY_TIME_AND_NUMBER, "stock_movements", ["created_at", "movement_id"])
    op.drop_index(BY_TIME, table_name="stock_movements")


def downgrade() -> None:
    op.create_index(BY_TIME, "stock_movements", ["created_at"])
    op.drop_index(BY_TIME_AND_NUMBER, table_name="stock_movements")
