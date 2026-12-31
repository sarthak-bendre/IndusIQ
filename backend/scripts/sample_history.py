"""Half a year of purchases and use, so that the reports and supplier scores have something to show.

All of it happens in an old store that has closed since. Its goods were moved and counted in at the new
stores, where the other sample data starts. So nothing here changes today's stock, and every balance is
right on every day, also in a database that already holds the sample.

The services allow nothing in the past, so the dates are set afterwards, or when a record is written if
it can never be changed again. The audit log keeps the real time: it says when something was recorded.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_FLOOR, Decimal
from uuid import uuid4

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.core.dates import COMPANY_TIME
from app.db.types import utc_now
from app.models import (
    Approval,
    GoodsReceipt,
    Inventory,
    Material,
    PurchaseOrder,
    QualityInspection,
    Requisition,
    StockMovement,
    Supplier,
    Warehouse,
)
from app.repositories.requisitions import DOCUMENT_TYPE
from app.schemas.inventory import AdjustmentCreate, IssueCreate, ReceiptCreate
from app.schemas.master_data import WarehouseCreate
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
from app.services import goods_receipts, inventory, purchase_orders, requisitions, warehouses
from scripts.sample_people import OFFICER, PEOPLE, STOREKEEPER, sample_user

OLD_STORE = WarehouseCreate(
    warehouse_code="WH-OLD", warehouse_name="Old store, now closed", location="Pimpri plant"
)
OPENED = 190
# Production takes from the store on these days.
USED_ON = (160, 130, 100, 70, 40, 10)


@dataclass(frozen=True)
class Delivery:
    """On which day after the agreed one it arrives, and how much of each line."""

    days_late: int
    arrived: tuple[int, ...]
    rejected: tuple[int, ...] = ()
    reason: str | None = None


@dataclass(frozen=True)
class PastOrder:
    """expected is in days before the store closed, lead_time in days before that."""

    expected: int
    lead_time: int
    supplier: str
    lines: tuple[tuple[str, int, str], ...]  # material code, quantity, price
    deliveries: tuple[Delivery, ...] = ()  # Empty: everything arrives on the agreed day, and is good.
    closed_because: str | None = None


ORDERS = (
    PastOrder(
        *(172, 3, "Rajgad Fasteners (demo)"), (("FST-M8-30", 2000, "4.5"), ("FST-NUT-M12", 3000, "3.2"))
    ),
    # Its bearings are good, apart from some rust.
    PastOrder(
        *(170, 5, "Sahyadri Bearings (demo)"),
        (("BRG-6205", 100, "172"), ("BRG-6206", 50, "228")),
        (Delivery(-1, (100, 50)),),
    ),
    # Its seals become more expensive every time.
    PastOrder(
        *(165, 10, "Shivneri Seals (demo)"), (("SEA-MEC-25", 30, "1840"), ("SEA-GSK-01", 200, "44"))
    ),
    # Cheap, but late with nearly every order.
    PastOrder(
        *(160, 4, "Panchganga Traders (demo)"),
        (("SEA-ORG-50", 400, "11"), ("FST-M10-40", 2000, "7")),
        (Delivery(5, (400, 2000)),),
    ),
    # Slow and not cheap, but always on time and never anything to reject.
    PastOrder(
        *(155, 21, "Konkan Precision Parts (demo)"),
        (("SHF-SS-25", 30, "890"), ("SHF-SLV-25", 40, "265")),
    ),
    # Rarely has everything ready.
    PastOrder(
        *(150, 18, "Deccan Foundry Works (demo)"),
        (("CST-CAS-50", 40, "1450"), ("CST-IMP-160", 40, "985")),
        (Delivery(0, (25, 40)), Delivery(9, (15, 0))),
    ),
    PastOrder(*(145, 4, "Maratha Steel Centre (demo)"), (("SHT-MS-5", 1000, "67.2"),)),
    PastOrder(
        *(140, 14, "Vidyut Electricals (demo)"),
        (("ELE-MOT-1.5", 10, "7850"),),
        (Delivery(-2, (10,)),),
    ),
    PastOrder(
        *(135, 5, "Indrayani Industrial Supplies (demo)"),
        (("LUB-OIL-68", 200, "183"), ("PNT-ENM-BLU", 80, "318")),
    ),
    PastOrder(
        *(128, 7, "Sahyadri Bearings (demo)"),
        (("BRG-6205", 100, "172"), ("BRG-6305", 40, "305")),
        (Delivery(0, (100, 40), (4, 0), "Rust on the races"),),
    ),
    PastOrder(
        *(120, 3, "Rajgad Fasteners (demo)"), (("FST-M12-50", 2000, "11.5"), ("FST-WSH-M10", 4000, "0.85"))
    ),
    PastOrder(
        *(118, 4, "Panchganga Traders (demo)"),
        (("FST-NUT-M10", 3000, "2"),),
        (Delivery(3, (3000,), (250,), "Damaged threads"),),
    ),
    PastOrder(*(110, 10, "Godavari Castings (demo)"), (("CST-CVR-01", 30, "560"),)),
    PastOrder(
        *(105, 10, "Shivneri Seals (demo)"),
        (("SEA-MEC-25", 30, "1920"), ("SEA-OIL-35", 150, "39")),
        (Delivery(1, (30, 150)),),
    ),
    PastOrder(
        *(100, 21, "Konkan Precision Parts (demo)"),
        (("SHF-SS-32", 20, "1195"), ("BRG-NU206", 20, "630")),
    ),
    PastOrder(
        *(95, 15, "Deccan Foundry Works (demo)"),
        (("CST-IMP-200", 30, "1410"), ("CST-BRK-01", 30, "615")),
        (Delivery(0, (30, 30), (0, 3), "Blow holes in the casting"),),
    ),
    PastOrder(
        *(90, 4, "Maratha Steel Centre (demo)"), (("BAR-MS-40", 600, "71.75"), ("SHT-MS-3", 1000, "68.5"))
    ),
    PastOrder(
        *(88, 14, "Vidyut Electricals (demo)"),
        (("ELE-MOT-3.7", 6, "12990"), ("ELE-STR-01", 10, "1640")),
        (Delivery(4, (6, 10)),),
    ),
    PastOrder(
        *(83, 4, "Panchganga Traders (demo)"),
        (("SEA-ORG-80", 400, "17"), ("FST-M10-40", 2000, "7")),
        (Delivery(2, (400, 500)), Delivery(8, (0, 1500))),
    ),
    PastOrder(
        *(80, 8, "Indrayani Industrial Supplies (demo)"),
        (("PCK-CRT-01", 40, "475"), ("LUB-GRS-EP2", 40, "415")),
    ),
    PastOrder(
        *(79, 5, "Sahyadri Bearings (demo)"),
        (("BRG-6205", 100, "176"), ("BRG-6206", 50, "236")),
        (Delivery(2, (100, 50)),),
    ),
    PastOrder(*(75, 6, "Rajgad Fasteners (demo)"), (("FST-STD-M12", 600, "26"),)),
    PastOrder(*(62, 21, "Konkan Precision Parts (demo)"), (("SHF-SS-25", 30, "890"),)),
    PastOrder(
        *(55, 10, "Shivneri Seals (demo)"), (("SEA-MEC-25", 30, "2000"), ("SEA-MEC-32", 20, "2650"))
    ),
    PastOrder(
        *(48, 18, "Deccan Foundry Works (demo)"),
        (("CST-CAS-50", 40, "1450"),),
        (Delivery(0, (30,)),),
        closed_because="The foundry could not cast the rest",
    ),
    PastOrder(
        *(45, 4, "Maratha Steel Centre (demo)"),
        (("SHT-MS-5", 1000, "67.2"),),
        (Delivery(0, (1000,), (50,), "Bent at the edges"),),
    ),
    PastOrder(
        *(40, 3, "Panchganga Traders (demo)"), (("PCK-FOM-01", 200, "52"),), (Delivery(0, (200,)),)
    ),
    PastOrder(
        *(38, 8, "Indrayani Industrial Supplies (demo)"),
        (("PNT-PRM-RED", 80, "212"), ("PCK-CRT-01", 40, "475")),
        (Delivery(1, (80, 40)),),
    ),
    PastOrder(
        *(35, 14, "Vidyut Electricals (demo)"), (("ELE-MOT-1.5", 10, "7850"), ("ELE-CBL-2.5", 400, "91.5"))
    ),
    PastOrder(
        *(33, 7, "Sahyadri Bearings (demo)"), (("BRG-6205", 100, "180"), ("BRG-51105", 20, "279"))
    ),
    PastOrder(
        *(30, 6, "Rajgad Fasteners (demo)"), (("FST-M8-30", 2000, "4.5"), ("SHF-KEY-08", 400, "14"))
    ),
    PastOrder(*(25, 12, "Godavari Castings (demo)"), (("CST-IMP-160", 20, "1010"),)),
    PastOrder(
        *(20, 21, "Konkan Precision Parts (demo)"),
        (("SHF-SLV-25", 40, "265"), ("SHF-SS-32", 20, "1195")),
    ),
    PastOrder(*(15, 10, "Shivneri Seals (demo)"), (("SEA-MEC-25", 30, "2000"),)),
)


def add_history(session: Session, opening: Mapping[str, Decimal], closing: Mapping[str, Decimal]) -> int:
    """Return how many orders were added.

    opening and closing say how much of each material the store holds on its first and its last day.
    Production uses the difference and everything that is delivered.
    """
    query = select(Warehouse.warehouse_id).where(Warehouse.warehouse_code == OLD_STORE.warehouse_code)
    if session.scalar(query):
        return 0
    return _History(session, opening, closing).run()


class _History:
    def __init__(self, session: Session, opening: Mapping[str, Decimal], closing: Mapping[str, Decimal]):
        self.session = session
        self.opening, self.closing = opening, closing
        self.materials = {
            material.material_code: material
            for material in session.scalars(select(Material).where(Material.material_code.in_(opening)))
            if material.is_active
        }
        self.suppliers = {
            supplier.name: supplier.supplier_id
            for supplier in session.scalars(select(Supplier))
            if supplier.is_active
        }
        self.people = {role: sample_user(session, role) for role in PEOPLE}
        # The other stores count their goods in after this one has closed.
        ids = [material.material_id for material in self.materials.values()]
        first = session.scalar(
            select(func.min(StockMovement.created_at)).where(StockMovement.material_id.in_(ids))
        )
        self.closed_at = (first or utc_now()) - timedelta(minutes=1)
        self.now = self.closed_at
        self.orders = 0

    def run(self) -> int:
        self.warehouse_id = warehouses.create_warehouse(self.session, None, OLD_STORE).warehouse_id
        steps: list[tuple[int, Callable[[], None]]] = [(OPENED, self.open)]
        steps += [(day, lambda left=left: self.use(left)) for left, day in enumerate(reversed(USED_ON), 1)]
        steps += [(order.expected + order.lead_time, lambda order=order: self.order(order)) for order in ORDERS]
        # Deliveries are added while the orders before them are placed, so look for the next step each time.
        self.steps = steps
        event.listen(self.session, "before_flush", self._set_dates)
        try:
            while self.steps:
                step = max(self.steps, key=lambda each: each[0])
                self.steps.remove(step)
                day, action = step
                self.now = datetime.combine(self._day(day), time(10, 30), COMPANY_TIME)
                action()
            self.now = self.closed_at
            self.close()
        finally:
            event.remove(self.session, "before_flush", self._set_dates)
        return self.orders

    def _day(self, days_before: int) -> date:
        return self.closed_at.astimezone(COMPANY_TIME).date() - timedelta(days=days_before)

    def _set_dates(self, session: Session, *_) -> None:
        """For the records that nobody can change once they are written."""
        for record in session.new:
            if isinstance(record, GoodsReceipt | StockMovement):
                record.created_at = self.now
            elif isinstance(record, QualityInspection):
                record.inspected_at = self.now

    # What happens in the store

    def _on_hand(self) -> dict[str, Decimal]:
        query = select(Inventory.material_id, Inventory.quantity_on_hand)
        found = dict(self.session.execute(query.where(Inventory.warehouse_id == self.warehouse_id)).all())
        return {code: found.get(material.material_id, 0) for code, material in self.materials.items()}

    def _act(self, action, data) -> None:
        action(self.session, self.people[STOREKEEPER].user_id, uuid4().hex, data)

    def open(self) -> None:
        for code, material in self.materials.items():
            data = ReceiptCreate(
                material_id=material.material_id,
                warehouse_id=self.warehouse_id,
                quantity=self.opening[code],
                reason="Opening stock",
            )
            self._act(inventory.receive, data)

    def use(self, times_left: int) -> None:
        """An even share of what the store holds and still expects, above what must be left at the end."""
        still_due = self._still_due()
        for code, on_hand in self._on_hand().items():
            spare = on_hand + still_due.get(code, 0) - self.closing[code]
            quantity = min(on_hand, (spare / times_left).to_integral_value(ROUND_FLOOR))
            if times_left == 1:
                quantity = min(on_hand, spare)
            if quantity > 0:
                data = IssueCreate(
                    material_id=self.materials[code].material_id,
                    warehouse_id=self.warehouse_id,
                    quantity=quantity,
                    reason="Used in production",
                    reference=f"Job card {2040 - times_left}",
                )
                self._act(inventory.issue, data)

    def _still_due(self) -> dict[str, Decimal]:
        """What will still be accepted, by material."""
        due: dict[str, Decimal] = {}
        for order in ORDERS:
            if not self._is_possible(order):
                continue
            for delivery in order.deliveries or (_everything(order),):
                if self._day(order.expected - delivery.days_late) >= self.now.date():
                    for index, (code, *_) in enumerate(order.lines):
                        good = delivery.arrived[index] - (delivery.rejected[index] if delivery.rejected else 0)
                        due[code] = due.get(code, Decimal(0)) + good
        return due

    def close(self) -> None:
        for code, on_hand in self._on_hand().items():
            if on_hand:
                data = AdjustmentCreate(
                    material_id=self.materials[code].material_id,
                    warehouse_id=self.warehouse_id,
                    counted_quantity=Decimal(0),
                    expected_quantity=on_hand,
                    reason="Moved to the stores in Chakan and counted in there",
                )
                self._act(inventory.adjust, data)
        warehouses.set_active(self.session, None, self.warehouse_id, is_active=False)

    # Orders

    def _is_possible(self, order: PastOrder) -> bool:
        return order.supplier in self.suppliers and all(code in self.materials for code, *_ in order.lines)

    def order(self, past: PastOrder) -> None:
        if not self._is_possible(past):
            return
        officer = self.people[OFFICER]
        requisition = requisitions.create(
            self.session,
            officer,
            RequisitionCreate(
                justification=f"Regular purchase from {past.supplier.removesuffix(' (demo)')}",
                items=[
                    ItemInput(
                        material_id=self.materials[code].material_id,
                        quantity=Decimal(quantity),
                        estimated_unit_price=Decimal(price),
                        preferred_supplier_id=self.suppliers[past.supplier],
                    )
                    for code, quantity, price in past.lines
                ],
            ),
        )
        number = requisition.requisition_id
        requisition = requisitions.submit(
            self.session, officer, number, SeenVersion(version=requisition.version)
        )
        while requisition.waiting_for in PEOPLE:
            approver = self.people[requisition.waiting_for]
            seen = ApproveRequest(version=requisition.version)
            requisition = requisitions.approve(self.session, approver, number, seen)
        if requisition.status != RequisitionStatus.APPROVED:
            return  # The approval rules were changed, and nobody of the sample may decide.
        data = OrderCreate(
            requisition_id=number,
            supplier_id=self.suppliers[past.supplier],
            warehouse_id=self.warehouse_id,
            expected_date=date.today(),
            items=[
                OrderItemInput(
                    req_item_id=item.req_item_id,
                    quantity=item.quantity,
                    unit_price=item.estimated_unit_price,
                )
                for item in requisition.items
            ],
        )
        order = purchase_orders.create(self.session, officer, data)
        order = purchase_orders.send(self.session, officer, order.po_id, SeenVersion(version=order.version))
        self._date_order(order, past)
        self.orders += 1
        deliveries = past.deliveries or (_everything(past),)
        for delivery in deliveries:
            is_last = delivery is deliveries[-1]
            self.steps.append(
                (
                    past.expected - delivery.days_late,
                    lambda delivery=delivery, is_last=is_last: self.deliver(order, past, delivery, is_last),
                )
            )

    def _date_order(self, order: OrderOut, past: PastOrder) -> None:
        record = self.session.get(PurchaseOrder, order.po_id)
        record.created_at = record.sent_at = self.now
        record.expected_date = self._day(past.expected)
        requisition = self.session.get(Requisition, order.requisition_id)
        requisition.created_at = requisition.submitted_at = self.now - timedelta(days=2)
        requisition.needed_by = record.expected_date
        decisions = select(Approval).where(
            Approval.document_type == DOCUMENT_TYPE, Approval.document_id == requisition.requisition_id
        )
        for decision in self.session.scalars(decisions):
            decision.decided_at = self.now - timedelta(days=1)
        self.session.commit()

    def deliver(self, order: OrderOut, past: PastOrder, delivery: Delivery, is_last: bool) -> None:
        keeper = self.people[STOREKEEPER].user_id
        data = GoodsReceiptCreate(
            warehouse_id=self.warehouse_id,
            received_on=self.now.date(),
            delivery_note=f"Challan {100 + order.po_id}",
            items=[
                ReceivedItem(po_item_id=item.po_item_id, quantity=Decimal(arrived))
                for item, arrived in zip(order.items, delivery.arrived, strict=True)
                if arrived
            ],
        )
        receipt = goods_receipts.receive(self.session, keeper, order.po_id, uuid4().hex, data)
        self.now += timedelta(hours=3)
        rejected = dict(zip((code for code, *_ in past.lines), delivery.rejected, strict=False))
        results = [
            InspectedItem(
                receipt_item_id=item.receipt_item_id,
                accepted_quantity=item.quantity - rejected.get(item.material_code, 0),
                reason=delivery.reason,
            )
            for item in receipt.items
        ]
        inspection = InspectionCreate(items=results)
        goods_receipts.inspect(self.session, keeper, receipt.receipt_id, uuid4().hex, inspection)
        if is_last:
            reason = past.closed_because or (delivery.reason and "Not needed any more")
            officer = self.people[OFFICER]
            purchase_orders.close(self.session, officer, order.po_id, EndRequest(reason=reason))
            self.session.get(PurchaseOrder, order.po_id).ended_at = self.now
            self.session.commit()


def _everything(order: PastOrder) -> Delivery:
    return Delivery(0, tuple(quantity for _, quantity, _ in order.lines))
