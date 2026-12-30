# Phase 7: Products, BOMs, production plans and shortages

## Goal

IndusIQ now knows why materials are needed. A product has a bill of materials (BOM), which says what
goes into one piece. A production plan says how many pieces are made and when. From these two, IndusIQ
works out what is needed, compares it with the stock and with what is on its way, and shows what is
short before production starts. A shortage becomes a requisition with one click.

**Gate:** 100 pumps need 200 bearings. With 120 usable, the shortage is 80. With a safety stock of 30 it
is 110, and both numbers are shown.

## Commands

Phase 6 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0007 -> 0008`, or nothing if it already ran |
| 2. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `products: 10 added`, `BOM versions: 12 added`, `production plans: 7 added`, and `0 added` for what you already had |
| 3. Check the stock | `backend\.venv\Scripts\python backend\scripts\check_stock.py` | `OK: ... and so do the reservations.` |

There are no new packages and nothing new in `.env`.

Step 2 adds ten pumps, named after rivers in Maharashtra, and one plan at each stage:

| Plan | Product | Stage |
| --- | --- | --- |
| 100 for the dealers in Nashik | KRS-MB-50, Krishna monoblock pump | Confirmed, and short of materials. This is the gate |
| 10 | TNS-BB-80, Tansa booster pump | Confirmed |
| 5 | BHM-ES-50, Bhima end suction pump | Confirmed, with everything reserved |
| 6 | KYN-SP-50, Koyna self-priming pump | In progress |
| 10 | NIR-OW-25, Nira openwell pump | Completed |
| 4 | VST-VT-80, Vashishti vertical turbine pump | Draft |
| 8 | SVT-GR-32, Savitri gear pump | Cancelled |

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

You need a Production Planner, such as Sneha Patil (`sneha.patil@example.com`), and a storekeeper, such
as Ganesh Jadhav (`ganesh.jadhav@example.com`). Set their passwords under Administration, Users. A
private browser window for each saves signing in and out.

1. As Ganesh, look up `BRG-6205` under Stock. The sample factory starts with 120. If you have used some
   since, bring the total back to 120 with **Receive stock** or **Count**.
2. As Sneha, open Production and then the plan for 100 pumps, "Pumps for the dealers in Nashik".
3. Look at `BRG-6205`: **200 needed, 120 usable, shortage 80, with safety stock 110**. Below it you see
   that 100 are already requested.
4. Open **Shortages**. It shows the same for all confirmed plans together, and the day from which each
   material is short.
5. Choose **Request 10 pcs** next to the bearing: 110, minus the 100 that are already requested. The new
   requisition is filled in, and needed by the day before production starts. Save it. The bearing now
   has nothing left to request.

**A plan from start to end**

6. Under Production, choose **New plan**: 3 of `KRS-MB-50`, starting next week. Save the draft. It
   already shows what it would need.
7. Choose **Confirm plan**, then **Reserve stock**, then **Start production**.
8. As Ganesh, look up `BRG-6205` again: 6 are reserved. Try to issue all of them from that warehouse in
   the usual way: IndusIQ refuses, because 6 are held for the plan.
9. Open the plan under Production and choose **Issue materials**. Change the bearings to 7: refused. Enter
   4 and issue. The stock drops by 4, and 2 stay reserved.
10. As Sneha, choose **Complete plan**. It says that 2 bearings were never issued and become free.

**A new BOM version**

11. Under Products, open `KRS-MB-50` and choose **New BOM version**. It starts as a copy of version 2.
    Change something, let it apply from a day next month, save it and **Activate** it.
12. Version 2 now ends the day before. The plan for 100 pumps still shows version 2, because it was
    confirmed with it.

## How the shortage is worked out

```text
needed   = quantity for one piece x pieces planned x (1 + scrap %), rounded up
usable   = in stock - reserved for other plans
incoming = ordered and not yet accepted, on sent orders that are due before production starts

shortage                   = needed - usable - incoming                  (at least 0)
shortage with safety stock = needed - usable - incoming + safety stock   (at least 0)
```

- The first number stops production. The second one also refills the safety stock, so it is the one to
  buy.
- **Draft orders do not count** as incoming, and neither do late ones or those due on the start day or
  after it. Goods that wait for inspection do count.
- **Requests are shown, not subtracted.** A requisition can still be rejected. IndusIQ only subtracts it
  when it suggests how much to request.
- **The page of one plan** looks at that plan alone, and says how much the other plans want. **The
  Shortages page** takes all confirmed plans in the order in which they start, so the same bearing is
  never counted twice.
- **Pieces and sets are rounded up** to whole numbers. Kilograms, litres and metres keep three decimals.

## Who can do what

| Action | Permission | Roles at the start |
| --- | --- | --- |
| Write products, BOMs and plans, reserve, start, complete | `production.manage` | Production Planner |
| See shortages | `shortage.view` | Production Planner, Procurement Officer, Procurement Manager, Administrator |
| Issue materials to a plan | `stock.move` | Store/Warehouse Executive |
| Look at products and plans | any of the above | |
| Turn a shortage into a requisition | `requisition.create` and `shortage.view` | Production Planner, Procurement Officer |

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET`, `POST /api/products`; `GET`, `PATCH /api/products/{id}`; `POST .../activate`, `/deactivate` | Products |
| `GET`, `POST /api/production/boms`; `GET`, `PUT .../boms/{id}` | BOM versions. Only a draft can be changed |
| `POST .../boms/{id}/activate`, `/retire` | Puts a version to use, or ends it |
| `GET`, `POST /api/production/plans`; `GET`, `PUT .../plans/{id}` | Plans. Only a draft can be changed |
| `GET .../plans/{id}/requirements` | What the plan needs, and what is short |
| `POST .../plans/{id}/confirm`, `/reserve`, `/release`, `/start`, `/complete`, `/cancel` | Moves it to the next stage |
| `POST .../plans/{id}/issues` | Hands reserved materials over to production |
| `GET /api/production/shortages` | What is short for all confirmed plans together |

Issuing needs an `Idempotency-Key` header, like every other stock action.

## Rules

**BOMs**

- **An active BOM never changes.** For a change, make a new version. So it always stays clear what a
  pump was built from.
- **One version applies on any day.** Activating a version ends the one before it on the day before.
- **One draft at a time** for each product.
- **A plan uses the version that applies on its start day**, and keeps it once it is confirmed.
- Retiring a version leaves the product without a BOM until another one applies.

**Stages of a plan**

- Draft, confirmed, in progress, completed. Or cancelled.
- **Only a draft can be changed.** Confirming fixes the BOM version and the quantities.
- **It starts only when everything is reserved**, so production does not stop halfway.
- It is completed only after something was issued. What is still reserved then becomes free.
- Cancelling frees what is reserved. It needs a reason, except for a draft.

**Reserved stock**

- **It belongs to the plan.** The usual issues, transfers and counts cannot take it.
- Reserving takes what there is. If something is short, reserve again when it has arrived.
- IndusIQ picks the warehouses, starting with the one that has most.
- **The storekeeper moves the goods, the planner only reserves them.** So every change of stock still
  has someone from the store behind it.

## How reserving works

Everything happens in one database transaction, in `services/production_plans.py`:

1. Lock the plan with `SELECT ... FOR UPDATE`.
2. Lock the stock of its materials, always in the same order. A second plan that wants the same bearing
   waits here, and then sees what is really left.
3. Reserve as much as is missing and available, and write it down for each plan and warehouse.
4. Write the audit entry and commit. If any step failed, none of it happened.

Shortages are never stored. They are worked out each time, so they are always right, also a second after
a delivery was accepted.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0008_production.py` | Six tables: products, BOM versions, their lines, plans, their materials and reserved stock |
| `app/models/production.py` | The six tables as Python classes |
| `app/services/shortages.py` | The formulas above |
| `app/services/boms.py`, `products.py` | BOM versions and products |
| `app/services/production_plans.py` | The stages of a plan, reserving and issuing |
| `app/services/inventory.py` | Now also reserves, releases and issues reserved stock |
| `app/api/{products,boms,production_plans}.py`, `app/repositories/{boms,production_plans}.py`, `app/schemas/production.py` | Endpoints, searches, and what they accept and return |
| `scripts/check_stock.py` | Now also checks that reservations add up |
| `tests/unit/test_shortages.py` | The formulas, with the gate |
| `tests/integration/test_production.py` | The gate, each rule, each role, and people acting at the same moment |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/production/` | Plans, shortages, products, BOMs, and issuing to a plan |
| `features/procurement/RequisitionFormPages.jsx` | Can start with the materials that are short |
| `features/inventory/` | Shows what is reserved, and for which plan |
| `layouts/AppLayout.jsx` | The new link, and a new page now opens at its top |
| `components/ReasonDialog.jsx` | The question why something ends, shared by orders and plans |

## Known limits

- A confirmed plan cannot be changed. Cancel it and plan again.
- A plan is started and completed as a whole. Part of a batch needs a plan of its own.
- Extra parts beyond the plan, for example after a breakage, go out with the usual **Issue** under Stock.
- Finished pumps are not kept in stock.
- A BOM lists materials only. A part that you make yourself cannot have its own BOM inside another.
- Nobody gets a message about a shortage. Alerts, and suggestions for what to reorder without a plan,
  come in Phase 9.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 253: 48 unit and 205 on real Oracle |
| `npm --prefix frontend test` | 90 |

## Common errors

| Message | Fix |
| --- | --- |
| `ORA-00942` on the Production page | The tables are missing. Run the migration (step 1) |
| `... has no active BOM on ...` | Open the product and activate a version that applies on the plan's start day |
| `Version ... is still a draft. Change that one instead.` | Each product has one draft at a time. Edit it or activate it |
| `Version ... already applies from a later day.` | Let the new version start on that day or later, or retire the other one |
| `Version ... was already activated.` | Make a new version |
| `The start date has passed. Change it first.` | Edit the draft and enter a new date |
| `Someone changed this plan while you had it open.` | Reload the page and look at it again |
| `Not reserved yet: ...` | Reserve again after the materials have arrived, then start |
| `Nothing of what is missing is in stock` | Order it first. The plan's page shows how much |
| `... are reserved for production plans.` | The stock is held. The material's page lists the plans. A planner can release it |
| `Only ... are reserved here for this plan.` | Issue at most that much. Take the rest with the usual **Issue** |
| `No materials were issued to this plan yet.` | The storekeeper issues them first |

## Checklist

- [ ] 100 pumps need 200 bearings. With 120 usable, the plan shows a shortage of 80, and 110 with safety stock
- [ ] A shortage becomes a requisition, and is then not suggested again
- [ ] Reserved stock cannot be issued in the usual way
- [ ] A plan starts only when everything is reserved
- [ ] A confirmed plan keeps its BOM version when a new one is activated
- [ ] `check_stock.py` says OK
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 7: products, BOMs, production plans and shortages`
