"""Rules for deliveries. Goods arrive first, and become stock only after inspection.

This is the only way a delivery for an order reaches stock, so nothing is counted twice.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.dates import is_future
from app.core.errors import AppError, invalid_field
from app.models import GoodsReceipt, GoodsReceiptItem, PurchaseOrder, QualityInspection
from app.repositories import goods_receipts
from app.repositories.purchase_orders import OPEN
from app.repositories.records import add
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.orders import (
    GoodsReceiptCreate,
    GoodsReceiptFilter,
    GoodsReceiptOut,
    GoodsReceiptStatus,
    InspectionCreate,
    OrderStatus,
)
from app.services import app_settings, audit, inventory, purchase_orders, warehouses
from app.services.idempotency import run_once
from app.services.materials import check_whole
from app.services.purchase_orders import STATUS_WORDS, progress_of, receipt_out


def list_receipts(session: Session, page: PageRequest, filters: GoodsReceiptFilter) -> Page[GoodsReceiptOut]:
    found, total = goods_receipts.search(session, page, filters)
    return to_page([receipt_out(receipt) for receipt in found], total, page)


def get_receipt(session: Session, receipt_id: int) -> GoodsReceiptOut:
    return receipt_out(_find(session, receipt_id))


def receive(
    session: Session, user_id: int, po_id: int, request_key: str, data: GoodsReceiptCreate
) -> GoodsReceiptOut:
    """Record what arrived. Stock stays the same until it is inspected."""

    def work() -> GoodsReceiptOut:
        order = purchase_orders.lock_for_delivery(session, po_id)
        if order.status not in OPEN:
            message = f"This order {STATUS_WORDS[order.status]}, so nothing can be received."
            raise AppError("wrong_status", message)
        warehouse = warehouses.find_active(session, data.warehouse_id)
        if is_future(data.received_on):
            raise invalid_field("received_on", "This date is in the future.")
        receipt = GoodsReceipt(
            order=order,
            warehouse=warehouse,
            status=GoodsReceiptStatus.PENDING_INSPECTION,
            received_on=data.received_on,
            delivery_note=data.delivery_note,
            received_by=user_id,
            items=_received_items(session, order, data),
        )
        order.status = OrderStatus.PARTIALLY_RECEIVED
        add(session, receipt)
        arrived = [
            f"{_code(item)} {plain_number(item.quantity)} {item.order_item.material.unit}"
            for item in receipt.items
        ]
        after = {"warehouse": warehouse.warehouse_code, "items": arrived}
        if data.delivery_note:
            after["delivery_note"] = data.delivery_note
        _record(session, user_id, "received", receipt, after)
        return get_receipt(session, receipt.receipt_id)

    return run_once(session, user_id, request_key, data, GoodsReceiptOut, work, about=f"order {po_id}")


def _received_items(session: Session, order: PurchaseOrder, data: GoodsReceiptCreate) -> list[GoodsReceiptItem]:
    over_receipt_percent = app_settings.get(session).over_receipt_percent
    lines = {item.po_item_id: item for item in order.items}
    progress = progress_of(order)
    items = []
    for index, arrived in enumerate(data.items):
        line = lines.get(arrived.po_item_id)
        if line is None:
            raise invalid_field("items", "Choose lines of this order only.")
        field = f"items.{index}.quantity"
        unit = line.material.unit
        check_whole(unit, **{field: arrived.quantity})
        most = progress[line.po_item_id].receivable(unit, over_receipt_percent)
        if arrived.quantity > most:
            message = f"At most {plain_number(most)} {unit} can be received." if most else "Nothing more is due."
            raise invalid_field(field, message)
        items.append(GoodsReceiptItem(order_item=line, quantity=arrived.quantity))
    return items


def inspect(
    session: Session, user_id: int, receipt_id: int, request_key: str, data: InspectionCreate
) -> GoodsReceiptOut:
    """Accept the good part into stock. The rejected part stays on record and is still due."""

    def work() -> GoodsReceiptOut:
        order = purchase_orders.lock_for_delivery(session, _find(session, receipt_id).po_id)
        # Read after the lock, so a second inspection sees the first one.
        receipt = _find(session, receipt_id)
        if receipt.status != GoodsReceiptStatus.PENDING_INSPECTION:
            raise AppError("already_inspected", "This delivery was already inspected.")
        results = {result.receipt_item_id: (index, result) for index, result in enumerate(data.items)}
        if len(results) < len(data.items) or results.keys() != {item.receipt_item_id for item in receipt.items}:
            raise invalid_field("items", "Give one result for each line of this delivery.")

        for item in receipt.items:
            index, result = results[item.receipt_item_id]
            item.inspection = _inspection(user_id, item, result.accepted_quantity, result.reason, index)
        receipt.status = GoodsReceiptStatus.COMPLETED
        accepted = [
            (item.order_item.material, item.inspection.accepted_quantity)
            for item in receipt.items
            if item.inspection.accepted_quantity
        ]
        inventory.add_delivered(session, user_id, receipt.warehouse, accepted, order.number, receipt.number)

        everything_came = all(line.accepted >= line.ordered for line in progress_of(order).values())
        order.status = OrderStatus.RECEIVED if everything_came else OrderStatus.PARTIALLY_RECEIVED
        _record(session, user_id, "inspected", receipt, {"items": [_result(item) for item in receipt.items]})
        session.flush()
        return get_receipt(session, receipt_id)

    return run_once(
        session, user_id, request_key, data, GoodsReceiptOut, work, about=f"delivery {receipt_id}"
    )


def _inspection(
    user_id: int, item: GoodsReceiptItem, accepted: Decimal, reason: str | None, index: int
) -> QualityInspection:
    unit = item.order_item.material.unit
    check_whole(unit, **{f"items.{index}.accepted_quantity": accepted})
    if accepted > item.quantity:
        message = f"Only {plain_number(item.quantity)} {unit} arrived."
        raise invalid_field(f"items.{index}.accepted_quantity", message)
    rejected = item.quantity - accepted
    if rejected and reason is None:
        raise invalid_field(f"items.{index}.reason", "Say what is wrong with the rejected goods.")
    return QualityInspection(
        accepted_quantity=accepted,
        rejected_quantity=rejected,
        reason=reason if rejected else None,
        inspected_by=user_id,
    )


def _find(session: Session, receipt_id: int) -> GoodsReceipt:
    receipt = goods_receipts.get(session, receipt_id)
    if receipt is None:
        raise AppError("not_found", "There is no such delivery.", status_code=404)
    return receipt


def _code(item: GoodsReceiptItem) -> str:
    return item.order_item.material.material_code


def _result(item: GoodsReceiptItem) -> str:
    result = item.inspection
    text = f"{_code(item)} {plain_number(result.accepted_quantity)} accepted"
    if result.rejected_quantity:
        text += f", {plain_number(result.rejected_quantity)} rejected: {result.reason}"
    return text


def _record(session: Session, user_id: int, action: str, receipt: GoodsReceipt, after: dict) -> None:
    audit.record(
        session,
        user_id=user_id,
        action=action,
        entity_type="goods_receipt",
        entity_id=receipt.receipt_id,
        entity_name=f"{receipt.number} for {receipt.order.number}",
        after=after,
    )
