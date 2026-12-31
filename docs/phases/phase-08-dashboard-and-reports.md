# Phase 8: Dashboard, reports and supplier scores

## Goal

IndusIQ now shows what the recorded data means. The start page is a dashboard that says what needs
attention, with cards that depend on the role. Reports show what the stock is worth and what was spent,
for any period. Every supplier gets a score from 0 to 100, always together with the orders and
deliveries it comes from.

**Gate:** each figure is the same as that of a separate SQL query, and each card opens the records it was
counted from.

## Commands

Phase 7 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Install the chart library | `npm --prefix frontend ci` | `found 0 vulnerabilities` |
| 2. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0008 -> 0009`, or nothing if it already ran |
| 3. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `orders of the last half year: 34 added`, and `0 added` for what you already had |
| 4. Check the stock | `backend\.venv\Scripts\python backend\scripts\check_stock.py` | `OK: ... and so do the reservations.` |
| 5. Check the figures | `backend\.venv\Scripts\python backend\scripts\check_reports.py` | `OK: all 64 figures match.` The number depends on how many suppliers there are |

Stop the web page before step 1 and start it again afterwards. There is nothing new in `.env`.

Step 3 adds half a year of purchases to the sample factory, because a score needs a past:

- 34 orders from the ten sample suppliers, some late, some with rejected goods, some more expensive than
  they should be. They were delivered to an old store, `WH-OLD`.
- Production used materials from that store every month. In the end it was emptied and closed.
- **Your stock of today stays as it is.** The old store holds nothing any more.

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

Sign in as a Procurement Manager, such as Madhuri Kulkarni (`madhuri.kulkarni@example.com`). That role
sees the most. Set the password under Administration, Users.

1. The dashboard opens. Choose each card in the first group. The list that opens has as many records as
   the card says, for example `1 to 3 of 3` for 3 open orders.
2. Choose **Stock value**. The first figure is the same amount. Below it is every material in stock, with
   quantity, standard cost and value.
3. Choose **Spent this month** on the dashboard. The report opens for this month, with the same amount
   and every delivered line behind it.
4. Run step 5 from the table above. It works every figure out a second time, with its own SQL on the
   original tables. The columns **App** and **SQL** must be the same on every line.

**A supplier score, by hand**

5. Under Reports, open **Supplier scores** and then Panchganga Traders. With only the sample data, it has
   69.4 points.
6. Count in the list of orders: 1 of 5 arrived on time, which gives 20 points for delivery.
7. Add up the last column: 7 + 29.73 + 20 + 12.63 = 69.36, shown as 69.4.

**Other weights**

8. As an administrator, open Administration, Settings. Set Delivery to 50 and save: refused, because the
   four add up to 115. Set Quality to 15 as well and save.
9. As Madhuri, open Panchganga Traders again: 57.5 points, because late deliveries now count more. Put the
   weights back to 35 and 30.

**Other roles**

10. A storekeeper sees deliveries to inspect, late orders, low stock and open orders, but no money and no
    reports. A Management Viewer sees the money, but no supplier prices and no links to pages that role
    cannot open.

## What each figure means

| Figure | How it is worked out |
| --- | --- |
| Stock value | Quantity in stock x standard cost |
| Used in the period | What was issued x standard cost. Transfers and counts are not use |
| Average stock | The value at the start of the period and at the end of each month in it, divided by how many there are |
| Turnover | Used / average stock |
| Lasts for | Days in the period x average stock / used |
| Spending | Accepted goods x the price on the order, on the day they arrived. Rejected goods cost nothing |
| Above or below standard cost | (Price paid - standard cost) x accepted quantity |
| Low stock | What is free is down to the reorder level or, without one, to the safety stock |
| Late orders | The agreed day is over, and something is still to come |

## The supplier score

| Part | Weight | Points from 0 to 100 |
| --- | --- | --- |
| Delivery | 35% | Orders that had arrived completely by the agreed day, out of all that were due |
| Quality | 30% | Accepted goods, out of all that were inspected, by value |
| Cost | 20% | Standard cost, out of the price paid. At or below the standard cost is 100 |
| Reliability | 15% | What arrived at all, out of what was ordered, by value |

- **It takes 3 orders that were due.** With fewer there is no score, because one late lorry would decide
  everything. The parts are still shown.
- **An order counts once its agreed day is over**, or as soon as everything has arrived. Drafts and
  cancelled orders never count.
- **Goods count for delivery when they arrive.** Whether they were any good is a matter of quality.
- **A part without data is left out**, and the others share its weight. No data is not a zero.
- Orders belong to the period of their agreed day, goods to that of their arrival.

## Who can do what

| Action | Permission | Roles at the start |
| --- | --- | --- |
| Open the dashboard | a login | Everyone. The cards depend on the role |
| See stock value and spending, and download them | `spend.view` | Procurement Manager, Finance Manager, Management Viewer |
| See supplier scores, and download them | `supplier.view_scores` | Procurement Officer, Procurement Manager, Finance Manager, Management Viewer |
| See prices in these reports | also `supplier.view_prices` | Procurement Officer, Procurement Manager, Finance Manager |
| See what is low in stock | `stock.view` | Everyone but the Management Viewer |
| Change the weights | `system.manage` | Administrator |

A value divided by its quantity is the price. So people without that permission get a percentage in
place of the quantity.

## Endpoints

| Endpoint | What it returns |
| --- | --- |
| `GET /api/analytics/dashboard` | The figures for the cards. Those the role may not see are empty |
| `GET /api/analytics/inventory`, `/inventory/materials` | Stock value, and the materials behind it |
| `GET /api/analytics/procurement`, `/procurement/purchases` | Spending, and the delivered lines behind it |
| `GET /api/analytics/suppliers` | All scores with their parts, best first |
| `GET /api/suppliers/{id}/performance`, `.../orders`, `.../goods` | One score, and the orders and goods behind it |
| `GET /api/analytics/{inventory,procurement,suppliers}/export` | The same list as a file for Excel |
| `GET /api/inventory/low` | What is low in stock. Phase 9 replaced it |

The reports take `from` and `to`, such as `?from=2026-10-01&to=2026-12-31`. Without them they cover this
month and the five before it.

## How a figure keeps one meaning

Three database views hold the facts: `v_inspected_goods`, `v_order_deliveries` and `v_material_stock`.
Every report only filters these and adds them up. So "spending" is worked out in one place, for the
dashboard, the report, the file and the score.

`check_reports.py` does not use the views. It reads the original tables with its own SQL, so a mistake in
one of the two shows up as a difference.

The value on an earlier day is today's stock minus every movement since. That works because movements are
never changed or deleted (Phase 4).

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0009_reporting.py` | The three views, and the four weights in the settings |
| `app/models/reporting.py` | The views as Python tables |
| `app/services/supplier_scores.py` | The score and its parts |
| `app/services/analytics.py`, `app/repositories/analytics.py` | The dashboard, the reports, and their queries |
| `app/api/analytics.py`, `app/schemas/analytics.py` | Endpoints, and what they accept and return |
| `app/core/dates.py` | Days and months of the company, in Indian time |
| `app/core/csv_file.py` | Files that Excel opens correctly, and in which no cell can start a formula |
| `scripts/check_reports.py` | The gate |
| `scripts/sample_history.py` | The sample purchases of the last half year |
| `tests/unit/test_supplier_scores.py`, `tests/integration/test_analytics.py` | The formulas, and every figure against numbers worked out by hand |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/analytics/` | Dashboard, reports, scores, charts |
| `features/inventory/LowStockPage.jsx` | What is low in stock. Phase 9 replaced it with **To reorder** |
| `components/KpiCard.jsx` | A figure that opens its records |
| `components/DownloadButton.jsx` | Fetches a file with the login of the page |
| `lib/usePeriod.js` | The dates of a report, kept in the address so it can be shared |
| `auth/` | After signing out, the next person starts at the dashboard, not at the last page |

Charts use Recharts. Browsers load it only with the first chart, so the login page stays small.

## Known limits

- Past stock is valued at today's standard cost. IndusIQ does not keep earlier standard costs.
- Values have no tax, freight or invoices.
- The sample purchases are dated in the past, but the audit log shows when they were really added.
- Goods that never move, suggestions for what to reorder, and alerts come in Phase 9.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 299: 63 unit and 236 on real Oracle |
| `npm --prefix frontend test` | 106 |

## Common errors

| Message | Fix |
| --- | --- |
| `Failed to resolve import "recharts"` | The chart library is missing. Do step 1, then start the page again |
| `ORA-00942` on the dashboard | The views are missing. Run the migration (step 2) |
| `The four weights must add up to 100.` | Change the other weights too, then save |
| `Choose at most three years.` | Choose a shorter period |
| `This date is in the future.` | End the period today or earlier |
| `Too few orders` in place of a score | Fewer than 3 orders were due. Choose a longer period |
| `There are no figures for the role ...` | The role has none of the permissions above. An administrator can change that |
| `check_reports.py` says `DIFFERENT` | If someone was working at that moment, run it again. If it stays, a report has a mistake |

## Checklist

- [ ] Each card on the dashboard opens a list with the same number
- [ ] `check_reports.py` says that all figures match
- [ ] The parts of a supplier score add up to the score
- [ ] A supplier with fewer than 3 orders due has no score
- [ ] A storekeeper sees no money, and a viewer no prices
- [ ] The file for Excel has the same lines as the list
- [ ] `check_stock.py` says OK
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 8: dashboard, reports and supplier scores`
