"""Materials that show one case each: time to reorder, slow, too much, and a price that rose.

They are new materials with movements of their own, so nothing here changes the stock, the plans or the
shortages of the rest. A material that already exists is left alone.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.types import utc_now
from app.models import Approval, Material, PurchaseOrder, Requisition, Supplier, Warehouse
from app.repositories.requisitions import DOCUMENT_TYPE
from app.schemas.inventory import IssueCreate, ReceiptCreate
from app.schemas.master_data import MaterialCreate, SupplierMaterialCreate
from app.schemas.orders import (
    EndRequest,
    GoodsReceiptCreate,
    InspectedItem,
    InspectionCreate,
    OrderCreate,
    OrderItemInput,
    OrderOut,
    ReceivedItem,
)
from app.schemas.requisitions import (
    ApproveRequest,
    ItemInput,
    RequisitionCreate,
    RequisitionStatus,
    SeenVersion,
)
from app.services import goods_receipts, inventory, materials, purchase_orders, requisitions, suppliers
from scripts.sample_clock import Clock, recorded_at
from scripts.sample_people import OFFICER, PEOPLE, STOREKEEPER, sample_user


@dataclass(frozen=True)
class Purchase:
    quantity: str
    price: str
    sent_days_ago: int
    lead_time: int
    is_delivered: bool


@dataclass(frozen=True)
class Case:
    code: str
    name: str
    category: str
    cost: str
    safety_stock: str
    warehouse: str
    received: tuple[str, int]  # How much, and how many days ago.
    used: tuple[tuple[str, int], ...] = ()
    # The supplier, the price, the lead time in days, the minimum order and the pack size.
    offer: tuple[str, str, int, int, int] | None = None
    purchases: tuple[Purchase, ...] = ()


CASES = (
    # The example of the project: 1,800 in 90 days are 20 a day. 20 x 5 days + 30 = 130, and 130 are left.
    Case(
        *("BRG-6004", "Ball bearing 6004, 20 mm bore", "Bearings", "95", "30", "WH-FAST"),
        received=("2130", 150),
        used=(("200", 100), *(("300", days) for days in (60, 50, 40, 30, 20, 10))),
        offer=("Sahyadri Bearings (demo)", "92", 5, 100, 50),
    ),
    # Never used, but nobody wants to wait for a new one. Slow, and still not too much.
    Case(
        *("SPR-GBX-01", "Gearbox for the yard crane", "Spare parts", "48000", "1", "WH-YARD"),
        received=("1", 300),
    ),
    # Used every month, but there is enough for a year and a half.
    Case(
        *("FST-M16-90", "Hex bolt M16 x 90, zinc plated", "Fasteners", "24", "200", "WH-FAST"),
        received=("7500", 170),
        used=(("600", 110), ("300", 60), ("300", 40), ("300", 20)),
        offer=("Rajgad Fasteners (demo)", "23.5", 3, 200, 100),
    ),
    # Left over from a pump that is no longer made. Slow and too much.
    Case(
        *("SEA-GLP-40", "Gland packing, 40 mm, for the old Bhima pump", "Seals", "650", "0", "WH-FAST"),
        received=("100", 210),
        used=(("20", 140),),
    ),
    # The other example of the project: from 2,000 to 2,450 is 22.5% more.
    Case(
        *("SEA-MEC-40", "Mechanical seal, 40 mm shaft", "Seals", "2000", "4", "WH-FAST"),
        received=("10", 80),
        used=(("4", 60), ("4", 45)),
        offer=("Shivneri Seals (demo)", "2450", 10, 5, 1),
        purchases=(
            Purchase("10", "2000", sent_days_ago=50, lead_time=10, is_delivered=True),
            Purchase("30", "2450", sent_days_ago=2, lead_time=10, is_delivered=False),
        ),
    ),
)


def add_cases(session: Session) -> tuple[int, int]:
    """Return how many materials and orders were added."""
    known = set(session.scalars(select(Material.material_code)))
    warehouse_ids = _active(session, Warehouse, Warehouse.warehouse_code, Warehouse.warehouse_id)
    supplier_ids = _active(session, Supplier, Supplier.name, Supplier.supplier_id)
    new_materials = orders = 0
    for case in CASES:
        has_supplier = case.offer is None or case.offer[0] in supplier_ids
        if case.code in known or case.warehouse not in warehouse_ids or not has_supplier:
            continue
        orders += _Example(session, case, warehouse_ids[case.warehouse], supplier_ids).add()
        new_materials += 1
    return new_materials, orders


def _active(session: Session, model, name, key) -> dict[str, int]:
    return dict(session.execute(select(name, key).where(model.is_active == True)).all())  # noqa: E712


class _Example:
    def __init__(self, session: Session, case: Case, warehouse_id: int, supplier_ids: dict[str, int]):
        self.session, self.case, self.warehouse_id = session, case, warehouse_id
        self.supplier_id = case.offer and supplier_ids[case.offer[0]]
        self.officer = sample_user(session, OFFICER)
        self.keeper = sample_user(session, STOREKEEPER).user_id
        self.clock = Clock()

    def add(self) -> int:
        case = self.case
        data = MaterialCreate(
            material_code=case.code,
            material_name=case.name,
            category=case.category,
            unit="pcs",
            standard_cost=Decimal(case.cost),
            safety_stock=Decimal(case.safety_stock),
        )
        self.material_id = materials.create_material(self.session, None, data).material_id
        if case.offer:
            _, price, lead_time, minimum, pack_size = case.offer
            offer = SupplierMaterialCreate(
                material_id=self.material_id,
                unit_price=Decimal(price),
                lead_time_days=lead_time,
                min_order_quantity=Decimal(minimum),
                pack_size=Decimal(pack_size),
            )
            suppliers.add_material(self.session, None, self.supplier_id, offer)
        with recorded_at(self.session, self.clock):
            quantity, days = case.received
            self._move(inventory.receive, ReceiptCreate, quantity, days, reason="Opening stock")
            # The oldest first, because a balance can never be below zero.
            for quantity, days in case.used:
                self._move(inventory.issue, IssueCreate, quantity, days, reason="Used in production")
            return sum(self._buy(purchase) for purchase in case.purchases)

    def _go_back(self, days: int) -> None:
        self.clock.now = utc_now() - timedelta(days=days)

    def _move(self, action, model, quantity: str, days: int, reason: str) -> None:
        self._go_back(days)
        data = model(
            material_id=self.material_id,
            warehouse_id=self.warehouse_id,
            quantity=Decimal(quantity),
            reason=reason,
        )
        action(self.session, self.keeper, uuid4().hex, data)

    def _buy(self, purchase: Purchase) -> int:
        item = ItemInput(
            material_id=self.material_id,
            quantity=Decimal(purchase.quantity),
            estimated_unit_price=Decimal(purchase.price),
            preferred_supplier_id=self.supplier_id,
        )
        data = RequisitionCreate(justification=f"{self.case.name}, regular purchase", items=[item])
        requisition = requisitions.create(self.session, self.officer, data)
        number = requisition.requisition_id
        seen = SeenVersion(version=requisition.version)
        requisition = requisitions.submit(self.session, self.officer, number, seen)
        while requisition.waiting_for in PEOPLE:
            approver = sample_user(self.session, requisition.waiting_for)
            seen = ApproveRequest(version=requisition.version)
            requisition = requisitions.approve(self.session, approver, number, seen)
        if requisition.status != RequisitionStatus.APPROVED:
            return 0  # The approval rules were changed, and nobody of the sample may decide.
        (line,) = requisition.items
        wanted = OrderItemInput(
            req_item_id=line.req_item_id, quantity=line.quantity, unit_price=line.estimated_unit_price
        )
        data = OrderCreate(
            requisition_id=number,
            supplier_id=self.supplier_id,
            warehouse_id=self.warehouse_id,
            expected_date=date.today() + timedelta(days=purchase.lead_time),
            items=[wanted],
        )
        order = purchase_orders.create(self.session, self.officer, data)
        order = purchase_orders.send(
            self.session, self.officer, order.po_id, SeenVersion(version=order.version)
        )
        arrives = purchase.sent_days_ago - purchase.lead_time
        if purchase.is_delivered:
            self._go_back(arrives)
            self._deliver(order)
        self._date(order, purchase, arrives)
        return 1

    def _deliver(self, order: OrderOut) -> None:
        (line,) = order.items
        data = GoodsReceiptCreate(
            warehouse_id=self.warehouse_id,
            received_on=self.clock.now.date(),
            delivery_note=f"Challan {100 + order.po_id}",
            items=[ReceivedItem(po_item_id=line.po_item_id, quantity=line.quantity)],
        )
        receipt = goods_receipts.receive(self.session, self.keeper, order.po_id, uuid4().hex, data)
        (arrived,) = receipt.items
        good = InspectedItem(receipt_item_id=arrived.receipt_item_id, accepted_quantity=arrived.quantity)
        inspection = InspectionCreate(items=[good])
        goods_receipts.inspect(self.session, self.keeper, receipt.receipt_id, uuid4().hex, inspection)
        purchase_orders.close(self.session, self.officer, order.po_id, EndRequest())

    def _date(self, order: OrderOut, purchase: Purchase, arrives: int) -> None:
        """The services allow nothing in the past, so change the dates afterwards."""
        now = utc_now()
        record = self.session.get(PurchaseOrder, order.po_id)
        record.created_at = record.sent_at = now - timedelta(days=purchase.sent_days_ago)
        record.expected_date = date.today() - timedelta(days=arrives)
        if record.ended_at:
            record.ended_at = now - timedelta(days=arrives)
        requisition = self.session.get(Requisition, order.requisition_id)
        requisition.created_at = requisition.submitted_at = record.sent_at - timedelta(days=2)
        requisition.needed_by = record.expected_date
        decisions = select(Approval).where(
            Approval.document_type == DOCUMENT_TYPE, Approval.document_id == requisition.requisition_id
        )
        for decision in self.session.scalars(decisions):
            decision.decided_at = record.sent_at - timedelta(days=1)
        self.session.commit()
