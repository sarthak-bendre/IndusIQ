# Phase 6: Purchase orders and deliveries

## Goal

An approved requisition becomes an order, and an order becomes stock. A buyer orders only what was
approved. The store records what really arrives, someone inspects it, and only the good part is added
to stock. The order always shows what the supplier still owes.

**Gate:** 50 received, 45 accepted: stock rises by 45 and the order shows the balance due.

## Commands

Phase 5 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0006 -> 0007`, or nothing if it already ran |
| 2. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `orders: 5 added`, and `0 added` for what you already had |

There are no new packages and nothing new in `.env`.

Step 2 adds five approved requisitions, each with an order at another stage:

| Material | Supplier | Stage |
| --- | --- | --- |
| FST-M10-40 and FST-WSH-M10 | Rajgad Fasteners | Everything came, closed |
| BRG-6305 | Sahyadri Bearings | 60 ordered, 50 came, 45 accepted, 15 still due |
| SEA-ORG-50 and FST-NUT-M10 | Panchganga Traders | Sent, and late |
| LUB-OIL-68 | Indrayani Industrial Supplies | 60 litres wait for inspection |
| SHT-MS-3 | Maratha Steel Centre | Draft |

It also enters the company name "Torna Pumps (demo)", if you have none. Change it under
Administration, Settings: it is printed on every order.

Then start the API in one terminal:

```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:create_app --factory --reload --reload-dir app
```

And the page in another:

```powershell
cd frontend
npm run dev
```

## Test the gate

You need a Procurement Officer, such as Amol Shinde, and a storekeeper, such as Ganesh Jadhav
(`ganesh.jadhav@example.com`). Set their passwords under Administration, Users. A private browser
window for each saves signing in and out.

1. As Amol, open Procurement and the approved requisition for 60 `SEA-MEC-25`. In the sample data it is
   "Mechanical seals are below the safety stock". Choose **Create order**.
2. The supplier, the quantity and the price are filled in. Try the price 2100: IndusIQ refuses, because
   2000 was approved. Put 2000 back, choose the warehouse `WH-FAST` and a date, and save the draft.
3. Choose **Print** to see the order as the supplier gets it. Go back and choose **Mark as sent**.
4. As Ganesh, look up `SEA-MEC-25` under Stock and note the quantity.
5. Open the order under Procurement and choose **Record a delivery**. Enter 50. The stock is still the
   same, because nobody has inspected the goods.
6. Enter 45 as accepted. The page asks what is wrong with the other 5. Write it down and choose
   **Finish inspection**.
7. The stock is 45 higher. The order shows 45 accepted, 5 rejected and **15 still due**: the 10 that did
   not come, and the 5 that were not good.

**The rest of the story**

8. Record another delivery of 15 and accept all of it. The order is now received. As Amol, close it.
9. On another order that is partly received, choose **Close order**. It lists what is missing and wants a
   reason. The missing part can then be ordered again from the requisition.
10. On an approved requisition, choose **Revise** and raise the price. It has to be approved again before
    anything more in it can be ordered.

## Who can do what

| Action | Permission | Roles at the start |
| --- | --- | --- |
| Write and edit an order | `purchase_order.manage` and `supplier.view_prices` | Procurement Officer |
| Mark as sent, cancel, close | `purchase_order.manage` | Procurement Officer |
| Print an order | `supplier.view_prices` | Procurement Officer, Procurement Manager, Finance Manager |
| Record and inspect a delivery | `stock.move` | Store/Warehouse Executive |
| Look at orders and deliveries | any of the above, or raising or approving requisitions | everyone except Administrator and Management Viewer |
| Change the settings | `system.manage` | Administrator |

Storekeepers and Production Planners see what was ordered, but no prices. In the audit log, prices and
values are hidden from anyone who may not see them.

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET`, `POST /api/procurement/purchase-orders` | Lists and adds. `late=true` lists the overdue ones |
| `GET`, `PUT .../purchase-orders/{id}` | One order, and saving a draft |
| `POST .../purchase-orders/{id}/send`, `/cancel`, `/close` | Moves it to the next stage |
| `GET .../purchase-orders/{id}/document` | What the printed order shows |
| `POST .../purchase-orders/{id}/receipts` | Records a delivery |
| `GET /api/procurement/receipts`, `/{id}` | Deliveries |
| `POST /api/procurement/receipts/{id}/inspect` | Accepts and rejects, and adds to stock |
| `GET`, `PUT /api/settings` | Company name, company address and the allowed over-delivery |

Recording a delivery and inspecting it need an `Idempotency-Key` header, like every other stock action.

## Rules

**Ordering**

- **Only what was approved.** An order comes from one approved requisition and goes to one supplier. It
  can ask for less or pay less, but not for more. If a line was approved for one supplier, only that
  supplier can get it. For anything else, revise the requisition.
- **Nothing is ordered twice.** A draft order already holds its quantity, so a second buyer sees only
  the rest.
- **A draft is checked again when it is sent**, because the requisition may have been revised since.
- **A sent order cannot be edited.** Cancel it and write a new one.
- **Revising keeps what is ordered.** A line that was ever put on an order has to stay. Its quantity
  can drop to what suppliers were already asked for.

**Stages of an order**

- Draft, sent, partly received, received, closed. Or cancelled.
- It can be cancelled until the first delivery. After that it is closed instead.
- Cancelling a sent order needs a reason, and so does closing one that is not complete.
- An order cannot be closed while a delivery waits for inspection.

**Deliveries**

- **Goods are not stock until they are inspected.** Every line of a delivery is inspected at once, and
  the result cannot be changed. If it was wrong, correct the stock with a count.
- **Still due** is what was ordered, minus what was accepted, minus what waits for inspection. So
  rejected goods are still due.
- **More than ordered** is refused. The administrator can allow a little more, up to 50 percent.
  Pieces are rounded down: 5 percent of 50 pieces allows 52.
- **A deactivated material** cannot be ordered, but an order that is already sent can still arrive.
- **The same request twice counts once**, so a double click or a lost connection adds no extra stock.

## How an inspection works

Everything happens in one database transaction, in `services/goods_receipts.py`:

1. Lock the order with `SELECT ... FOR UPDATE`. A second person at the same moment waits.
2. Check that the delivery still waits for inspection.
3. Record accepted, rejected and the reason for each line.
4. Add the accepted part to stock, with one movement for each material. The movement names the order and
   the delivery. This is the only way a delivery reaches stock.
5. Set the order to received if everything is accepted, or else to partly received.
6. Write the audit entry and commit. If any step failed, none of it happened.

Locks are always taken in the same order (requisition, order, stock), so two people never wait for each
other.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0007_orders.py` | Six tables: orders, their lines, deliveries, their lines, inspections and settings |
| `app/models/{orders,app_settings}.py` | The six tables as Python classes |
| `app/services/purchase_orders.py` | Writing, sending, cancelling and closing, and what is still due |
| `app/services/goods_receipts.py` | Deliveries and inspections |
| `app/services/app_settings.py` | The settings |
| `app/services/requisitions.py` | Now also knows what was ordered, and revises approved requisitions |
| `app/{api,repositories}/{purchase_orders,goods_receipts}.py`, `app/schemas/orders.py` | Endpoints, searches, and what they accept and return |
| `app/core/dates.py` | Compares a typed date with today in every time zone |
| `tests/integration/test_orders.py` | The gate, each rule, each role, and people acting at the same moment |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/orders/` | Orders, their form, the printed page, deliveries and inspections |
| `features/admin/SettingsPage.jsx` | The settings |
| `features/procurement/RequisitionPage.jsx` | Now shows its orders and what is still to order |
| `components/FormButtons.jsx`, `features/masterdata/MaterialName.jsx`, `features/procurement/MaterialCodes.jsx` | Parts that several pages share |

## Known limits

- IndusIQ sends no email. Print the order or save it as a PDF, and send it yourself.
- The order has no taxes. The printed total says so.
- An order comes from one requisition. Two requisitions for the same supplier need two orders.
- The printed page shows the supplier's address and terms as they are today, not as they were when the
  order was sent.
- The same person may record a delivery and inspect it.
- Late orders are marked in the list, but nobody gets a message. Alerts come in Phase 9.
- Requisitions are still written by hand. Phase 7 creates them from shortages.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 209: 32 unit and 177 on real Oracle |
| `npm --prefix frontend test` | 72 |

## Common errors

| Message | Fix |
| --- | --- |
| `ORA-00942` on the Procurement page | The tables are missing. Run the migration (step 1) |
| `At most ... was approved.` | Order at the approved price, or revise the requisition |
| `Only ... are left to order.` | The rest is on another order, perhaps a draft. The requisition's page lists them |
| `This was approved from ... only.` | Order it from that supplier, or revise the requisition |
| `... is on an order, so its line has to stay.` | An order points to it, perhaps a cancelled one. Lower its quantity instead |
| `... is a draft, so nothing can be ordered.` | The requisition is being revised. It has to be approved again |
| `The expected date has passed. Change it first.` | Edit the draft and enter a new date |
| `At most ... can be received.` | More came than was ordered. Send the rest back, or let the administrator allow a little more |
| `... is waiting for inspection. Inspect it first.` | Finish the inspection, then close the order |
| `This delivery was already inspected.` | Someone was faster. Reload the page to see the result |
| `Your company name is missing on this page.` | The administrator enters it under Administration, Settings |

## Checklist

- [ ] 50 received and 45 accepted add 45 to stock, and the order shows what is still due
- [ ] A price above the approved one is refused
- [ ] The printed order shows your company, the supplier and the total
- [ ] A storekeeper sees no prices
- [ ] Closing an incomplete order asks for a reason, and the rest can be ordered again
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 6: purchase orders, deliveries and inspection`
