"""The only code that changes stock.

Every change is one transaction: lock the balances, check the rule, update the balance, write the
movement and the audit entry, commit. If any step fails, none of it happened.
"""

from collections.abc import Iterable
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.errors import AppError, invalid_field
from app.models import Inventory, Material, StockMovement, Warehouse
from app.repositories import inventory
from app.repositories.records import lock as lock_row
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.inventory import (
    AdjustmentCreate,
    BalanceOut,
    IssueCreate,
    MaterialStock,
    MovementFilter,
    MovementOut,
    MovementType,
    ReceiptCreate,
    StockAction,
    StockChange,
    TransferCreate,
)
from app.services import audit, records
from app.services.idempotency import run_once
from app.services.materials import MATERIAL, check_whole


def list_balances(
    session: Session,
    page: PageRequest,
    sort: str,
    search: str | None,
    warehouse_id: int | None,
    in_stock: bool | None,
) -> Page[BalanceOut]:
    found, total = inventory.search_balances(session, page, sort, search, warehouse_id, in_stock)
    return to_page([_balance_out(balance) for balance in found], total, page)


def get_material_stock(session: Session, material_id: int) -> MaterialStock:
    material = records.find(session, MATERIAL, material_id)
    balances = inventory.balances_of_material(session, material_id)
    on_hand = sum((balance.quantity_on_hand for balance in balances), Decimal(0))
    return MaterialStock(
        quantity_on_hand=on_hand,
        quantity_available=sum((balance.quantity_available for balance in balances), Decimal(0)),
        is_below_safety_stock=on_hand < material.safety_stock,
        warehouses=[_balance_out(balance) for balance in balances],
    )


def list_movements(session: Session, page: PageRequest, filters: MovementFilter) -> Page[MovementOut]:
    found, total = inventory.search_movements(session, page, filters)
    return to_page([_movement_out(movement) for movement in found], total, page)


def receive(session: Session, user_id: int, request_key: str, data: ReceiptCreate) -> StockChange:
    """Stock that arrives without a purchase order, such as opening stock."""

    def work() -> StockChange:
        material, (warehouse,) = _find(session, data, warehouse_id=data.warehouse_id)
        (balance,) = _lock_balances(session, material, warehouse)
        _require_active(material_id=material, warehouse_id=warehouse)
        check_whole(material.unit, quantity=data.quantity)
        movement = _move(session, user_id, balance, MovementType.RECEIPT, data.quantity, data)
        return _finish(session, user_id, "received", data, [movement])

    return run_once(session, user_id, request_key, data, StockChange, work)


def issue(session: Session, user_id: int, request_key: str, data: IssueCreate) -> StockChange:
    def work() -> StockChange:
        material, (warehouse,) = _find(session, data, warehouse_id=data.warehouse_id)
        (balance,) = _lock_balances(session, material, warehouse)
        check_whole(material.unit, quantity=data.quantity)
        movement = _move(session, user_id, balance, MovementType.ISSUE, -data.quantity, data)
        return _finish(session, user_id, "issued", data, [movement])

    return run_once(session, user_id, request_key, data, StockChange, work)


def transfer(session: Session, user_id: int, request_key: str, data: TransferCreate) -> StockChange:
    def work() -> StockChange:
        if data.from_warehouse_id == data.to_warehouse_id:
            raise invalid_field("to_warehouse_id", "Choose a different warehouse.")
        material, (source, target) = _find(
            session, data, from_warehouse_id=data.from_warehouse_id, to_warehouse_id=data.to_warehouse_id
        )
        from_balance, to_balance = _lock_balances(session, material, source, target)
        # A deactivated material may still move, so that a warehouse can be emptied.
        _require_active(to_warehouse_id=target)
        check_whole(material.unit, quantity=data.quantity)

        group = uuid4().hex
        out = _move(session, user_id, from_balance, MovementType.TRANSFER_OUT, -data.quantity, data, group)
        into = _move(session, user_id, to_balance, MovementType.TRANSFER_IN, data.quantity, data, group)
        return _finish(session, user_id, "transferred", data, [out, into])

    return run_once(session, user_id, request_key, data, StockChange, work)


def adjust(session: Session, user_id: int, request_key: str, data: AdjustmentCreate) -> StockChange:
    """Set the balance to what someone counted."""

    def work() -> StockChange:
        material, (warehouse,) = _find(session, data, warehouse_id=data.warehouse_id)
        (balance,) = _lock_balances(session, material, warehouse)
        check_whole(material.unit, counted_quantity=data.counted_quantity)
        on_hand = balance.quantity_on_hand
        if on_hand != data.expected_quantity:
            raise AppError(
                "stock_changed",
                f"Stock changed while you were counting. It is now {plain_number(on_hand)} {material.unit}."
                " Close this and count again.",
            )
        if on_hand == data.counted_quantity:
            message = "This is already the recorded stock, so there is nothing to correct."
            raise AppError("no_difference", message, fields={"counted_quantity": message})
        change = data.counted_quantity - on_hand
        movement = _move(session, user_id, balance, MovementType.ADJUSTMENT, change, data)
        return _finish(session, user_id, "adjusted", data, [movement])

    return run_once(session, user_id, request_key, data, StockChange, work)


def add_delivered(
    session: Session,
    user_id: int,
    warehouse: Warehouse,
    accepted: Iterable[tuple[Material, Decimal]],
    order_number: str,
    receipt_number: str,
) -> None:
    """Add what passed inspection. The caller commits, so stock and inspection succeed or fail together.

    A material or warehouse may be deactivated by now: the goods are there, so stock must say so.
    """
    for material, quantity in sorted(accepted, key=lambda line: line[0].material_id):
        (balance,) = _lock_balances(session, material, warehouse)
        data = StockAction(
            material_id=material.material_id, reason=f"Delivered for {order_number}", reference=receipt_number
        )
        _move(
            session, user_id, balance, MovementType.RECEIPT, quantity, data, reference_type="goods_receipt"
        )


# The five steps


def _find(session: Session, data: StockAction, **warehouse_ids: int) -> tuple[Material, list[Warehouse]]:
    material = session.get(Material, data.material_id)
    if material is None:
        raise invalid_field("material_id", "Choose a material from the list.")
    warehouses = []
    for field, warehouse_id in warehouse_ids.items():
        warehouse = session.get(Warehouse, warehouse_id)
        if warehouse is None:
            raise invalid_field(field, "Choose a warehouse from the list.")
        warehouses.append(warehouse)
    return material, warehouses


def _lock_balances(session: Session, material: Material, *warehouses: Warehouse) -> list[Inventory]:
    """Lock one balance per warehouse until commit, creating it at zero the first time.

    Everyone locks in the same order: the material if needed, then its balances by warehouse. Two
    transfers in opposite directions would otherwise wait for each other forever.
    """
    wanted = sorted(warehouse.warehouse_id for warehouse in warehouses)
    if len(inventory.warehouses_with_balance(session, material.material_id, wanted)) < len(wanted):
        # Whoever holds the material creates the balance; anyone else then finds it. Editing the
        # material takes the same lock, so its unit cannot change just as the first stock arrives.
        lock_row(session, Material, material.material_id)
        existing = inventory.warehouses_with_balance(session, material.material_id, wanted)
        for warehouse_id in wanted:
            if warehouse_id not in existing:
                session.add(Inventory(material_id=material.material_id, warehouse_id=warehouse_id))
        session.flush()
    locked = {
        warehouse_id: inventory.lock_balance(session, material.material_id, warehouse_id)
        for warehouse_id in wanted
    }
    return [locked[warehouse.warehouse_id] for warehouse in warehouses]


def _move(
    session: Session,
    user_id: int,
    balance: Inventory,
    movement_type: MovementType,
    change: Decimal,
    data: StockAction,
    transfer_group_id: str | None = None,
    reference_type: str = "document",
) -> StockMovement:
    """Change a locked balance, and write the movement that explains it."""
    if balance.quantity_available + change < 0:
        available = f"{plain_number(balance.quantity_available)} {balance.material.unit}"
        message = f"Only {available} available in {balance.warehouse.warehouse_code}."
        raise AppError("not_enough_stock", message, fields={"quantity": message})
    balance.quantity_on_hand += change
    movement = StockMovement(
        material=balance.material,
        warehouse=balance.warehouse,
        movement_type=movement_type,
        quantity=change,
        balance_after=balance.quantity_on_hand,
        reason=data.reason,
        reference_type=reference_type if data.reference else None,
        reference_id=data.reference,
        transfer_group_id=transfer_group_id,
        performed_by=user_id,
    )
    session.add(movement)
    session.flush()
    return movement


def _finish(
    session: Session, user_id: int, action: str, data: StockAction, movements: list[StockMovement]
) -> StockChange:
    first = movements[0]
    material, place, quantity = first.material, f"in {first.warehouse.warehouse_code}", first.quantity
    if first.other_half:
        target = first.other_half.warehouse
        place = f"from {first.warehouse.warehouse_code} to {target.warehouse_code}"
        quantity = abs(quantity)
    audit.record(
        session,
        user_id=user_id,
        action=action,
        entity_type="stock",
        entity_id=first.movement_id,
        entity_name=f"{material.material_code} {place}",
        after={"quantity": f"{plain_number(quantity)} {material.unit}", "reason": data.reason},
    )
    return StockChange(movements=[_movement_out(movement) for movement in movements])


def _require_active(**records_by_field: Material | Warehouse) -> None:
    for field, record in records_by_field.items():
        if not record.is_active:
            kind = "material" if isinstance(record, Material) else "warehouse"
            message = f"This {kind} is deactivated, so nothing can be added to it."
            raise AppError("inactive", message, fields={field: message})


def _balance_out(balance: Inventory) -> BalanceOut:
    return BalanceOut(
        material_id=balance.material_id,
        material_code=balance.material.material_code,
        material_name=balance.material.material_name,
        unit=balance.material.unit,
        warehouse_id=balance.warehouse_id,
        warehouse_code=balance.warehouse.warehouse_code,
        warehouse_name=balance.warehouse.warehouse_name,
        warehouse_is_active=balance.warehouse.is_active,
        quantity_on_hand=balance.quantity_on_hand,
        quantity_reserved=balance.quantity_reserved,
        quantity_available=balance.quantity_available,
    )


def _movement_out(movement: StockMovement) -> MovementOut:
    other = movement.other_half
    return MovementOut(
        movement_id=movement.movement_id,
        created_at=movement.created_at,
        material_id=movement.material_id,
        material_code=movement.material.material_code,
        material_name=movement.material.material_name,
        unit=movement.material.unit,
        warehouse_id=movement.warehouse_id,
        warehouse_code=movement.warehouse.warehouse_code,
        movement_type=movement.movement_type,
        quantity=movement.quantity,
        balance_after=movement.balance_after,
        other_warehouse_code=other and other.warehouse.warehouse_code,
        reason=movement.reason,
        reference_type=movement.reference_type,
        reference_id=movement.reference_id,
        user_name=movement.user.name,
    )
