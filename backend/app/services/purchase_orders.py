"""Rules for purchase orders.

An order contains only what was approved: the supplier, at most the quantity, at most the price.
Anything else sends the requisition back for approval.

Every change locks the requisition first and the order second, so two people cannot order the same
goods or change one order at the same time.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.dates import is_past
from app.core.errors import AppError, invalid_field
from app.core.permissions import SEES_PURCHASE_VALUE, PermissionCode
from app.db.types import utc_now
from app.models import GoodsReceipt, PurchaseOrder, PurchaseOrderItem, Requisition, RequisitionItem
from app.repositories import purchase_orders
from app.repositories.records import add, lock
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.master_data import Unit
from app.schemas.orders import (
    EndRequest,
    GoodsReceiptItemOut,
    GoodsReceiptOut,
    GoodsReceiptStatus,
    OrderCreate,
    OrderDocument,
    OrderFilter,
    OrderInput,
    OrderItemOut,
    OrderOut,
    OrderStatus,
    OrderSummary,
    OrderUpdate,
    PartyOut,
)
from app.schemas.requisitions import SeenVersion
from app.services import app_settings, audit, requisitions, suppliers, warehouses
from app.services.materials import check_whole

STATUS_WORDS = {
    OrderStatus.DRAFT: "is still a draft",
    OrderStatus.SENT: "was already sent",
    OrderStatus.PARTIALLY_RECEIVED: "already has deliveries",
    OrderStatus.RECEIVED: "has arrived completely",
    OrderStatus.CLOSED: "is closed",
    OrderStatus.CANCELLED: "is cancelled",
}


def list_orders(
    session: Session, user: CurrentUser, page: PageRequest, filters: OrderFilter
) -> Page[OrderSummary]:
    found, total = purchase_orders.search(session, page, filters)
    return to_page([OrderSummary(**_summary(order, user)) for order in found], total, page)


def get_order(session: Session, user: CurrentUser, po_id: int) -> OrderOut:
    return _to_out(session, find(session, po_id), user)


def get_document(session: Session, user: CurrentUser, po_id: int) -> OrderDocument:
    order = find(session, po_id)
    company = app_settings.get(session)
    supplier, warehouse = order.supplier, order.warehouse
    return OrderDocument(
        order=_to_out(session, order, user),
        buyer=PartyOut(name=company.company_name, address=company.company_address),
        supplier=PartyOut(
            name=supplier.name,
            address=supplier.address,
            contact_person=supplier.contact_person,
            email=supplier.email,
            phone=supplier.phone,
        ),
        deliver_to=PartyOut(name=warehouse.warehouse_name, address=warehouse.location),
        payment_terms=supplier.payment_terms,
    )


# Writing


def create(session: Session, user: CurrentUser, data: OrderCreate) -> OrderOut:
    requisition = requisitions.lock_for_order(session, data.requisition_id)
    order = PurchaseOrder(
        requisition=requisition, status=OrderStatus.DRAFT, version=1, created_by=user.user_id
    )
    _fill(session, order, data)
    add(session, order)
    after = {field: value for field, value in _describe(order).items() if value is not None}
    return _finish(session, user, order, "created", after=after)


def update(session: Session, user: CurrentUser, po_id: int, data: OrderUpdate) -> OrderOut:
    order = _lock_draft(session, po_id, data)
    before = _describe(order)
    _fill(session, order, data)
    if changed := audit.differences(before, _describe(order)):
        order.version += 1
        return _finish(session, user, order, "updated", **changed)
    return _finish(session, user, order)


def send(session: Session, user: CurrentUser, po_id: int, seen: SeenVersion) -> OrderOut:
    """Record that the supplier has the order. From now on goods may arrive."""
    order = _lock_draft(session, po_id, seen)
    # Much can have changed since the draft was written.
    requisitions.require_approval(order.requisition)
    if not order.supplier.is_active:
        raise AppError("not_ready", f"{order.supplier.name} is deactivated.")
    if is_past(order.expected_date):
        raise AppError("not_ready", "The expected date has passed. Change it first.")
    ordered = _ordered_elsewhere(session, order)
    for item in order.items:
        if problem := _problem_with(
            item.requisition_item, order.supplier_id, item.quantity, item.unit_price, ordered
        ):
            _, message = problem
            raise AppError("not_ready", f"{item.material.material_code}: {message}")
    order.status = OrderStatus.SENT
    order.sent_at = utc_now()
    requisitions.orders_changed(session, order.requisition)
    return _finish(session, user, order, "sent", after={"total_value": plain_number(order.total_value)})


def cancel(session: Session, user: CurrentUser, po_id: int, data: EndRequest) -> OrderOut:
    """Possible until the first delivery. What was ordered may then be ordered again."""
    order = _lock(session, po_id)
    if order.status == OrderStatus.PARTIALLY_RECEIVED:
        raise AppError("wrong_status", "This order already has deliveries. Close it instead.")
    if order.status not in (OrderStatus.DRAFT, OrderStatus.SENT):
        raise _wrong_status(order, "cancelled")
    if order.status == OrderStatus.SENT:
        _require_reason(data)
    return _end(session, user, order, OrderStatus.CANCELLED, data)


def close(session: Session, user: CurrentUser, po_id: int, data: EndRequest) -> OrderOut:
    """Nothing more is expected. What did not come may be ordered again."""
    order = _lock(session, po_id)
    if order.status in (OrderStatus.DRAFT, OrderStatus.SENT):
        raise AppError("wrong_status", "Nothing was delivered yet. Cancel this order instead.")
    if order.status not in (OrderStatus.PARTIALLY_RECEIVED, OrderStatus.RECEIVED):
        raise _wrong_status(order, "closed")
    if waiting := _waiting_for_inspection(order):
        raise AppError("not_inspected", f"{waiting[0].number} is waiting for inspection. Inspect it first.")
    if order.status == OrderStatus.PARTIALLY_RECEIVED:
        _require_reason(data)
    return _end(session, user, order, OrderStatus.CLOSED, data)


def _end(
    session: Session, user: CurrentUser, order: PurchaseOrder, status: OrderStatus, data: EndRequest
) -> OrderOut:
    order.status = status
    order.ended_at = utc_now()
    order.end_reason = data.reason
    requisitions.orders_changed(session, order.requisition)
    after = {"reason": data.reason} if data.reason else None
    return _finish(session, user, order, status, after=after)


# Checks


def find(session: Session, po_id: int) -> PurchaseOrder:
    order = purchase_orders.get(session, po_id)
    if order is None:
        raise AppError("not_found", "There is no such order.", status_code=404)
    return order


def _lock(session: Session, po_id: int) -> PurchaseOrder:
    requisitions.lock_for_order(session, find(session, po_id).requisition_id)
    return lock_for_delivery(session, po_id)


def lock_for_delivery(session: Session, po_id: int) -> PurchaseOrder:
    """A delivery does not change the requisition, so it locks only the order."""
    lock(session, PurchaseOrder, po_id)
    # Read again: what was loaded before the lock can be out of date.
    return find(session, po_id)


def _lock_draft(session: Session, po_id: int, seen: SeenVersion) -> PurchaseOrder:
    order = _lock(session, po_id)
    if order.status != OrderStatus.DRAFT:
        raise _wrong_status(order, "changed")
    if order.version != seen.version:
        message = "Someone changed this order while you had it open. Look at it again."
        raise AppError("changed_meanwhile", message)
    return order


def _wrong_status(order: PurchaseOrder, wanted: str) -> AppError:
    return AppError("wrong_status", f"This order {STATUS_WORDS[order.status]}, so it cannot be {wanted}.")


def _require_reason(data: EndRequest) -> None:
    if data.reason is None:
        raise invalid_field("reason", "Say why, so that others understand it later.")


def _ordered_elsewhere(session: Session, order: PurchaseOrder) -> dict[int, Decimal]:
    requisition_id = order.requisition.requisition_id
    return purchase_orders.ordered_by_line(session, requisition_id, except_po_id=order.po_id)


def _problem_with(
    line: RequisitionItem,
    supplier_id: int,
    quantity: Decimal,
    unit_price: Decimal,
    ordered: Mapping[int, Decimal],
) -> tuple[str, str] | None:
    """Compare an order line with what was approved. Returns the field and the message."""
    if not line.material.is_active:
        return "quantity", "This material is deactivated."
    if line.preferred_supplier_id not in (None, supplier_id):
        return "quantity", f"This was approved from {line.preferred_supplier.name} only."
    remaining = line.quantity - ordered.get(line.req_item_id, Decimal(0))
    if remaining <= 0:
        return "quantity", "All of this is already on other orders."
    if quantity > remaining:
        return "quantity", f"Only {plain_number(remaining)} {line.material.unit} are left to order."
    if unit_price > line.estimated_unit_price:
        return "unit_price", (
            f"At most {plain_number(line.estimated_unit_price)} was approved. To pay more, revise"
            " the requisition, so that it is approved again."
        )
    return None


def _fill(session: Session, order: PurchaseOrder, data: OrderInput) -> None:
    requisition: Requisition = order.requisition
    requisitions.require_approval(requisition)
    supplier = suppliers.find_active(session, data.supplier_id, "supplier_id")
    warehouse = warehouses.find_active(session, data.warehouse_id)
    if is_past(data.expected_date):
        raise invalid_field("expected_date", "This date has passed.")

    ordered = _ordered_elsewhere(session, order)
    approved = {line.req_item_id: line for line in requisition.items}
    current = {item.req_item_id: item for item in order.items}
    items = []
    for index, wanted in enumerate(data.items):
        line = approved.get(wanted.req_item_id)
        if line is None:
            raise invalid_field("items", "Choose lines of this requisition only.")
        if problem := _problem_with(line, supplier.supplier_id, wanted.quantity, wanted.unit_price, ordered):
            field, message = problem
            raise invalid_field(f"items.{index}.{field}", message)
        check_whole(line.material.unit, **{f"items.{index}.quantity": wanted.quantity})
        item = current.get(line.req_item_id) or PurchaseOrderItem(
            requisition_item=line, req_item_id=line.req_item_id, material=line.material
        )
        item.quantity = wanted.quantity
        item.unit_price = wanted.unit_price
        items.append(item)
    order.supplier = supplier
    order.warehouse = warehouse
    order.expected_date = data.expected_date
    order.note = data.note
    order.items = items


# How much has arrived


@dataclass
class Progress:
    """What happened to one order line so far."""

    ordered: Decimal
    accepted: Decimal = Decimal(0)
    rejected: Decimal = Decimal(0)
    waiting: Decimal = Decimal(0)

    @property
    def due(self) -> Decimal:
        """Rejected goods do not count, so the supplier still owes them."""
        return max(Decimal(0), self.ordered - self.accepted - self.waiting)

    def receivable(self, unit: str, over_receipt_percent: Decimal) -> Decimal:
        most = self.ordered * (1 + over_receipt_percent / 100)
        most = most.quantize(Decimal(1) if Unit(unit).is_whole else Decimal("0.001"), ROUND_FLOOR)
        return max(Decimal(0), most - self.accepted - self.waiting)


def progress_of(order: PurchaseOrder) -> dict[int, Progress]:
    """By po_item_id."""
    progress = {item.po_item_id: Progress(ordered=item.quantity) for item in order.items}
    for receipt in order.receipts:
        for received in receipt.items:
            line = progress[received.po_item_id]
            if received.inspection is None:
                line.waiting += received.quantity
            else:
                line.accepted += received.inspection.accepted_quantity
                line.rejected += received.inspection.rejected_quantity
    return progress


def _waiting_for_inspection(order: PurchaseOrder) -> list[GoodsReceipt]:
    return [
        receipt for receipt in order.receipts if receipt.status == GoodsReceiptStatus.PENDING_INSPECTION
    ]


# What the audit log records


def _describe(order: PurchaseOrder) -> dict[str, Any]:
    return {
        "requisition": order.requisition.number,
        "supplier": order.supplier.name,
        "deliver_to": order.warehouse.warehouse_code,
        "expected_date": order.expected_date.isoformat(),
        "note": order.note,
        "items": [
            f"{item.material.material_code} {plain_number(item.quantity)} {item.material.unit}"
            for item in order.items
        ],
        "unit_prices": [
            f"{item.material.material_code} {plain_number(item.unit_price)}" for item in order.items
        ],
        "total_value": plain_number(order.total_value),
    }


def _finish(
    session: Session, user: CurrentUser, order: PurchaseOrder, action: str | None = None, **data
) -> OrderOut:
    if action is not None:
        audit.record(
            session,
            user_id=user.user_id,
            action=action,
            entity_type="purchase_order",
            entity_id=order.po_id,
            entity_name=order.number,
            **data,
        )
    session.commit()
    return get_order(session, user, order.po_id)


# Responses


def _summary(order: PurchaseOrder, user: CurrentUser) -> dict[str, Any]:
    return {
        "po_id": order.po_id,
        "number": order.number,
        "status": order.status,
        "requisition_id": order.requisition_id,
        "requisition_number": order.requisition.number,
        "supplier_id": order.supplier_id,
        "supplier_name": order.supplier.name,
        "expected_date": order.expected_date,
        "is_late": order.status in purchase_orders.OPEN and order.expected_date < utc_now().date(),
        "total_value": order.total_value if user.can(*SEES_PURCHASE_VALUE) else None,
        "materials": [item.material.material_code for item in order.items],
        "created_at": order.created_at,
        "sent_at": order.sent_at,
    }


def _to_out(session: Session, order: PurchaseOrder, user: CurrentUser) -> OrderOut:
    over_receipt_percent = app_settings.get(session).over_receipt_percent
    progress = progress_of(order)
    items = [
        _item_out(item, progress[item.po_item_id], over_receipt_percent, user.can(*SEES_PURCHASE_VALUE))
        for item in order.items
    ]
    return OrderOut(
        **_summary(order, user),
        version=order.version,
        warehouse_id=order.warehouse_id,
        warehouse_code=order.warehouse.warehouse_code,
        warehouse_name=order.warehouse.warehouse_name,
        note=order.note,
        created_by_name=order.creator.name,
        ended_at=order.ended_at,
        end_reason=order.end_reason,
        items=items,
        receipts=[receipt_out(receipt) for receipt in order.receipts],
        actions=_actions(order, items, user),
    )


def _actions(order: PurchaseOrder, items: Collection[OrderItemOut], user: CurrentUser) -> list[str]:
    actions = []
    if user.can(PermissionCode.PURCHASE_ORDER_MANAGE):
        if order.status == OrderStatus.DRAFT:
            actions.append("send")
            if user.can(PermissionCode.SUPPLIER_VIEW_PRICES):
                actions.append("edit")
        if order.status in (OrderStatus.DRAFT, OrderStatus.SENT):
            actions.append("cancel")
        has_deliveries = order.status in (OrderStatus.PARTIALLY_RECEIVED, OrderStatus.RECEIVED)
        if has_deliveries and not _waiting_for_inspection(order):
            actions.append("close")
    can_receive = order.status in purchase_orders.OPEN and any(item.receivable_quantity for item in items)
    if can_receive and user.can(PermissionCode.STOCK_MOVE):
        actions.append("receive")
    return actions


def _item_out(
    item: PurchaseOrderItem, progress: Progress, over_receipt_percent: Decimal, sees_value: bool
) -> OrderItemOut:
    return OrderItemOut(
        po_item_id=item.po_item_id,
        req_item_id=item.req_item_id,
        material_id=item.material_id,
        material_code=item.material.material_code,
        material_name=item.material.material_name,
        unit=item.material.unit,
        quantity=item.quantity,
        unit_price=item.unit_price if sees_value else None,
        value=item.value if sees_value else None,
        accepted_quantity=progress.accepted,
        rejected_quantity=progress.rejected,
        waiting_quantity=progress.waiting,
        due_quantity=progress.due,
        receivable_quantity=progress.receivable(item.material.unit, over_receipt_percent),
    )


def receipt_out(receipt: GoodsReceipt) -> GoodsReceiptOut:
    order = receipt.order
    inspection = next((item.inspection for item in receipt.items if item.inspection), None)
    items = []
    for item in receipt.items:
        material, result = item.order_item.material, item.inspection
        items.append(
            GoodsReceiptItemOut(
                receipt_item_id=item.receipt_item_id,
                po_item_id=item.po_item_id,
                material_id=material.material_id,
                material_code=material.material_code,
                material_name=material.material_name,
                unit=material.unit,
                quantity=item.quantity,
                accepted_quantity=result and result.accepted_quantity,
                rejected_quantity=result and result.rejected_quantity,
                reason=result and result.reason,
            )
        )
    return GoodsReceiptOut(
        receipt_id=receipt.receipt_id,
        number=receipt.number,
        status=receipt.status,
        po_id=receipt.po_id,
        po_number=order.number,
        supplier_name=order.supplier.name,
        warehouse_id=receipt.warehouse_id,
        warehouse_code=receipt.warehouse.warehouse_code,
        warehouse_name=receipt.warehouse.warehouse_name,
        received_on=receipt.received_on,
        delivery_note=receipt.delivery_note,
        received_by_name=receipt.receiver.name,
        created_at=receipt.created_at,
        inspected_by_name=inspection and inspection.inspector.name,
        inspected_at=inspection and inspection.inspected_at,
        items=items,
    )
