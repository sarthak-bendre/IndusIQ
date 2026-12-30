"""Check that movements add up to the stock, and reservations to what is reserved.

Changes nothing. Run it any time you want proof that no stock changed without a record.
"""

import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import Settings
from app.core.errors import first_line
from app.db.session import create_db_engine
from app.models import Inventory, Material, StockMovement, Warehouse
from app.repositories.inventory import find_mismatches, find_wrong_reservations


def main() -> int:
    try:
        with Session(create_db_engine(Settings())) as session:
            balances = session.scalar(select(func.count(Inventory.inventory_id)))
            movements = session.scalar(select(func.count(StockMovement.movement_id)))
            wrong_stock = _names(session, find_mismatches(session))
            wrong_reserved = _names(session, find_wrong_reservations(session))
    except SQLAlchemyError as error:
        print(f"Database error: {first_line(error)}", file=sys.stderr)
        return 1
    if wrong_stock:
        print("These balances do not match their movements: " + ", ".join(wrong_stock), file=sys.stderr)
    if wrong_reserved:
        print("These do not match what plans reserved: " + ", ".join(wrong_reserved), file=sys.stderr)
    if wrong_stock or wrong_reserved:
        return 1
    print(f"OK: {movements} movements add up to all {balances} balances, and so do the reservations.")
    return 0


def _names(session: Session, keys: list[tuple[int, int]]) -> list[str]:
    return [
        f"{session.get(Material, material_id).material_code} in "
        f"{session.get(Warehouse, warehouse_id).warehouse_code}"
        for material_id, warehouse_id in keys
    ]


if __name__ == "__main__":
    sys.exit(main())
