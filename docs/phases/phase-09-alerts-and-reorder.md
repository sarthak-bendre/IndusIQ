# Phase 9: Alerts, reorder suggestions and slow stock

## Goal

IndusIQ now points things out by itself. It works out when each material must be ordered again and how
much of it. It finds stock that lies still, stock that is more than anyone needs, and prices that rose.
Whoever can do something about it gets an alert, once, and the alert goes away when its reason is gone.

**Gate:** 20 pieces a day, 5 days of delivery time and a safety stock of 30 give a reorder point of 130. A
price of ₹2,450 after ₹2,000 is pointed out as 22.5% more.

## Commands

Phase 8 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0009 -> 0010`, or nothing if it already ran |
| 2. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `planning examples: 5 added`, `orders for them: 2 added`, and `0 added` for what you already had |
| 3. Check the stock | `backend\.venv\Scripts\python backend\scripts\check_stock.py` | `OK: ... and so do the reservations.` |
| 4. Check the figures | `backend\.venv\Scripts\python backend\scripts\check_reports.py` | `OK: all ... figures match.` |

There is nothing new to install and nothing new in `.env`.

Step 2 adds five materials, each of which shows one case. Your other records stay as they are.

| Material | What it shows |
| --- | --- |
| `BRG-6004` | The gate: 20 a day, 5 days, safety stock 30, and exactly 130 left |
| `SPR-GBX-01` | A gearbox kept for emergencies. Slow, but not in excess |
| `FST-M16-90` | In use, but there is far too much. In excess, but not slow |
| `SEA-GLP-40` | Left over from a pump that is no longer made. Both |
| `SEA-MEC-40` | Ordered at ₹2,000, then at ₹2,450 |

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

Sign in as a Procurement Officer, such as Amol Shinde (`amol.shinde@example.com`). Set the password
under Administration, Users.

**The reorder point**

1. Open Stock, **To reorder**, and find `BRG-6004`. The reorder point is 130 pcs, and below it is the
   calculation: `20 a day × 5 days + 30 safety stock`.
2. The suggested order is 600 pcs. That is 30 days of use at 20 a day, and it fits the packs of 50 and
   the minimum order of 100.
3. Choose **Request** in that row. A new requisition opens with the material, the quantity, the supplier
   and the price. The day is 5 days from now, because that is how long the delivery takes. Save the
   draft, submit it, and go back: the row now says that 600 pcs are already requested, and suggests
   nothing more.
4. Choose the code `BRG-6004`. **When to reorder** on the material's page shows every number that the
   calculation used.
5. As an administrator, edit the material and type a reorder level of 50. Now 50 counts instead of the
   calculation, and the material leaves the list. Empty the field again.

**The price increase**

6. Open Reports, **Price increases**. `SEA-MEC-40` cost ₹2,450.00 after ₹2,000.00. That is 22.5% more, and
   ₹13,500.00 for the 30 that were ordered.
7. Raise a requisition for `SEA-MEC-40` at ₹2,800 and submit it. Sign in as the Procurement Manager,
   Madhuri Kulkarni, and open it. Below the price it says `14.3% more than the last time`, with the last
   price and a link to that order.

**Slow and excess**

8. Open Reports, **Slow and excess**. `SPR-GBX-01` is marked as slow and has no excess. `FST-M16-90` has
   4,000 pcs too many, worth ₹96,000, but is not slow. `SEA-GLP-40` is both.
9. Below the figures, **All stock by age** shows how long the stock has been there. The four groups add up
   to the stock value on the dashboard.

**The alerts**

10. As Amol, open **Alerts**. The menu said how many are new. Open the page a second time: the number is
    gone, and the alerts are still there, because nothing was solved yet.
11. Choose one of them. It opens the page on which you can do something about it.
12. As Madhuri, approve a requisition that waits. Open **Alerts** again: that alert is gone. Nobody had to
    tick it off.

**Other roles**

13. A storekeeper finds **To reorder** and **Slow and excess**, but no prices, no values and no button to
    request anything. A storekeeper, a Management Viewer and an administrator get no alerts.

## When to reorder, and how much

| Figure | How it is worked out |
| --- | --- |
| Average use | What was issued in the last 90 days / 90 |
| Reorder point | Average use x delivery time + safety stock. A reorder level typed in on the material counts instead |
| Projected stock | In stock + still to come from suppliers - what confirmed plans still need |
| Time to reorder | The projected stock is down to the reorder point |
| Suggested order | Up to the reorder point plus 30 days of use, minus what is already requested. Then rounded up to the minimum order and to whole packs |
| Lasts | Projected stock / average use |

- **Only issued material is use.** Transfers and counts are not.
- **A new material** counts from its first movement, but over at least 30 days. Otherwise one busy week
  would look like the usual case.
- **The delivery time** is that of the supplier who got the last order for the material and still sells
  it. Without an order, it is that of the cheapest supplier. Without any supplier, only the safety stock
  counts.
- **An order counts as soon as it is sent.** A draft does not.
- **What confirmed plans need is counted on top of the average use.** So a suggestion comes a little too
  early rather than too late.

## Slow and excess

| Figure | How it is worked out |
| --- | --- |
| Slow | It has been in stock for 90 days, and nothing was used in that time |
| Needed | Safety stock or typed-in reorder level + what confirmed plans still need + 180 days of use |
| Excess | In stock - needed |
| Age | The oldest goods leave first. So what is left is the last that came |

- **Slow is not the same as too much.** A spare part within its safety stock is there on purpose.
- **Goods that have just arrived are not slow**, even if nobody has used the material for years.
- **What first came in the last 30 days** is never in excess, because its use cannot be judged yet.
- **Of a deactivated material**, only what plans need is kept. The rest is in excess.
- **Moving stock** from one warehouse to another does not make it younger.

## Price increases

Each price is compared with the last order for the same material that was sent before, whichever supplier
it went to. From 10% more, it is pointed out:

- **to whoever approves**, on the requisition, next to the price. That is the moment when it can still be
  questioned;
- **as an alert**, if the order went out at that price. It stays while the order is open;
- **in the report**, for any period.

IndusIQ points out and never blocks. The market, the quality or a small quantity may explain a price.

## Alerts

| Alert | When | Who gets it | It closes when |
| --- | --- | --- | --- |
| Shortage | A confirmed plan lacks material | Production Planner, Procurement Officer | Nothing is short any more |
| Late order | The agreed day is over, and goods are missing | Procurement Officer, Procurement Manager | Everything arrived, or the order ended |
| Approval | A requisition waits for a decision | Whoever has to decide next | It is decided |
| Price increase | An open order is at least 10% more expensive | Procurement Manager, Finance Manager | The order ends |
| Reorder | It is time to reorder, and nothing is requested | Production Planner, Procurement Officer | Enough is requested or in stock |

- **Never twice.** While an alert is open, the same reason does not raise another one. Oracle enforces
  this too. If the reason goes away and comes back later, that is a new alert.
- **No material twice.** If a plan is short of a material, its reorder alert waits.
- **New is personal.** What Amol has seen is still new to Sneha.
- **The page always checks first.** The number in the menu is up to 5 minutes old. While nobody is signed
  in, nothing runs.

## The limits

An administrator can change them under Administration, Settings. A change applies at once.

| Setting | At the start |
| --- | --- |
| Average use over | 90 days |
| An order should last | 30 days |
| Stock is slow after | 90 days |
| Stock is in excess beyond | 180 days |
| Point out price increases from | 10% |

## Who can do what

| Action | Permission | Roles at the start |
| --- | --- | --- |
| See what to reorder | `stock.view` | Everyone but the Management Viewer |
| Request it with one click | `requisition.create` | Production Planner, Procurement Officer |
| See slow and excess stock | `stock.view` or `spend.view` | Everyone |
| See what that stock is worth | `material.manage`, `supplier.view_prices` or `spend.view` | Everyone but the Store/Warehouse Executive and the Production Planner |
| See price increases | `supplier.view_prices` | Procurement Officer, Procurement Manager, Finance Manager |
| Get alerts | See the table above | |
| Change the limits | `system.manage` | Administrator |

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET /api/analytics/reorder` | Every material that is down to its reorder point, the first to run out first |
| `GET /api/analytics/reorder/{material_id}` | The calculation for one material, also if there is enough |
| `GET /api/analytics/excess-stock` | Slow and excess stock. `show=slow` or `show=excess` gives one of the two |
| `GET /api/analytics/price-increases` | Orders at a price that rose, with `from` and `to` |
| `GET /api/analytics/{reorder,excess-stock,price-increases}/export` | The same list as a file for Excel |
| `GET /api/alerts` | Checks, then lists this person's open alerts. `kind=shortage` gives one kind |
| `GET /api/alerts/count` | How many there are, and how many are new to this person |
| `POST /api/alerts/seen` | Everything up to this alert is no longer new to this person |

`GET /api/inventory/low` from Phase 8 is gone, and so is the page **Low stock**. **To reorder** replaces
both, because it also knows what will arrive and what the plans will take.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0010_alerts.py` | Three tables for alerts, a view of price changes, and the five limits |
| `app/services/stock_facts.py`, `app/repositories/stock_facts.py` | What is in stock, to come, needed and used, for all materials at once |
| `app/services/reorder.py` | The reorder point and the suggested order |
| `app/services/slow_stock.py` | Slow, excess and age |
| `app/services/price_changes.py`, `app/repositories/price_changes.py` | Each price next to the one before |
| `app/services/alerts.py`, `app/repositories/alerts.py` | Raises, updates and closes alerts, and knows who gets which |
| `app/api/alerts.py`, `app/schemas/planning.py` | Endpoints, and what all of this returns |
| `scripts/sample_planning.py`, `scripts/sample_clock.py` | The five sample materials, and dates in the past |
| `scripts/check_reports.py` | Now also checks the new figures with its own SQL |
| `tests/unit/test_reorder.py`, `tests/integration/test_planning.py`, `tests/integration/test_alerts.py` | The formulas with the gate, the lists, and the life of an alert |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/alerts/` | The page, the number in the menu, and the words for each kind |
| `features/inventory/ReorderPage.jsx`, `MaterialReorder.jsx` | The list, and the calculation on a material's page |
| `features/analytics/IdleStockPage.jsx` | Slow and excess stock |
| `features/analytics/PriceIncreasesPage.jsx` | Prices that rose |
| `features/procurement/useRequest.js` | Fills in a requisition, for a shortage or a reorder |

## Known limits

- Alerts are shown in IndusIQ only. There are no emails or messages to a phone.
- The average looks back. IndusIQ does not foresee a season or a large new customer.
- Nothing is ordered automatically. A person requests, and a person approves.
- Prices are compared without looking at the quantity. A small order may cost more for a good reason.
- An alert cannot be put off or ticked off. It goes away when its reason does.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 369: 106 unit and 263 on real Oracle |
| `npm --prefix frontend test` | 125 |

## Common errors

| Message | Fix |
| --- | --- |
| `ORA-00942` or an error on every page of a buyer | The new tables are missing. Run the migration (step 1) |
| `Nobody sells it yet` in the list | No supplier offers the material. Add one on the supplier's page, so that a delivery time is known |
| `Typed in on the material` in place of a calculation | The material has a reorder level of its own. Empty that field to have it calculated |
| A material has run out but is not on the list | It has no use, no safety stock and no plan. So its reorder point is 0, and nobody needs it |
| `Your role cannot open this page` under Alerts | The role cannot act on any kind of alert. An administrator can change that |
| `Enter 7 to 1095 days` | A setting is outside its limits |
| `check_reports.py` says `DIFFERENT` | If someone was working at that moment, run it again. If it stays, a report has a mistake |

## Checklist

- [ ] `BRG-6004` has a reorder point of 130 and a suggested order of 600
- [ ] The price of `SEA-MEC-40` is pointed out as 22.5% more
- [ ] One click fills in a requisition, and afterwards the list suggests nothing more
- [ ] The spare gearbox is slow, but not in excess
- [ ] An alert goes away when its reason is gone, and never comes twice
- [ ] A storekeeper sees no prices and gets no alerts
- [ ] `check_stock.py` and `check_reports.py` say OK
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 9: alerts, reorder suggestions and slow stock`
