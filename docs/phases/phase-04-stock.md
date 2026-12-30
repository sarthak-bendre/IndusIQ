# Phase 4: Stock

## Goal

IndusIQ knows how much of each material is in each warehouse, and can explain every number. Stock
changes in four ways only: it is received, issued, transferred or counted. Each one leaves a
permanent line that says who, when, how much and why.

**Gate:** two simultaneous issues cannot make stock negative, and the movements add up to the
balance.

## Commands

Phase 3 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0004 -> 0005`, or nothing if it already ran |
| 2. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `stock movements: 55 added`, and `0 added` for what you already had |
| 3. Check the books | `backend\.venv\Scripts\python backend\scripts\check_stock.py` | `OK: 55 movements add up to all 49 balances.` |

There are no new packages and no new settings.

Step 2 gives opening stock to every sample material and adds one account, Ganesh Jadhav (demo), with
the role Store/Warehouse Executive. Every movement must name a person, and the sample has nobody
else. Nobody knows that account's password; set one under Administration to use it.
Movements can never be deleted, so skip step 2 if you want only your own data.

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

Your administrator can see stock but not move it. So first open Administration, Users, and either
set a password for Ganesh Jadhav (demo) or add a user with the role Store/Warehouse Executive. Then
sign in as that person at <http://localhost:5173>.

1. Open Stock and choose **Receive stock**. Receive 10 of any material.
2. Choose **Issue** beside it and enter 11. The form says "Only 10 pcs available".
3. Open the same page in two browser windows. In both, choose **Issue** and enter 7. Press the button
   in one, then in the other. The first works, and the second says "Only 3 pcs available".
4. Choose **Transfer** and move 2 to another warehouse. Movements shows two lines, out and in.
5. Choose **Count** and enter a different number. Movements shows the difference.
6. Run step 3 above. It confirms that the movements add up to every balance.

People cannot press two buttons in the same millisecond, so the automated tests do that part. They
send up to 40 requests at once, and they fail if the row locks are taken out.

## Endpoints

| Endpoint | Permission |
| --- | --- |
| `GET /api/inventory`, `/api/inventory/movements` | `stock.view` |
| `GET /api/materials/{id}/stock` | `stock.view` |
| `POST /api/inventory/receipts`, `/issues`, `/transfers`, `/adjustments` | `stock.move` |

At the start only the Store/Warehouse Executive has `stock.move`.

Every `POST` needs an `Idempotency-Key` header: a new random value for each action, 8 to 80
characters. Sending the same request with the same key again changes nothing and returns the first
answer.

## How a change to stock works

Everything happens in one database transaction, in `services/inventory.py`:

1. Save the request key. A second copy of the same request waits here, then gets the first answer.
2. Lock the balances with `SELECT ... FOR UPDATE`, always in the same order. Anyone else who wants
   the same stock waits.
3. Check the rule against the locked number.
4. Update the balance.
5. Write the movement and the audit entry.
6. Commit. If any step failed, none of it happened.

## Rules

- **Stock is never typed over.** Even a count records the difference as a movement.
- **History cannot be rewritten.** The API's database user may add movements but not change or delete
  them; Oracle refuses. Correct a mistake with a new movement.
- **Oracle refuses negative stock too**, in case a future bug gets past the first check.
- **A count is compared with the number you saw.** If someone moved stock while you counted, IndusIQ
  asks you to count again instead of wiping out their change.
- **Every movement has a reason.** The document number is optional.
- **Deactivated materials and warehouses** cannot receive stock, but what is there can be issued,
  counted or moved out. That is how a warehouse is emptied.
- **A material's unit** cannot change once it has stock.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0005_inventory.py` | Three tables: balances, movements and request keys |
| `app/models/inventory.py` | The three tables as Python classes |
| `app/services/inventory.py` | The four actions. The only code that changes stock |
| `app/services/idempotency.py` | Runs a request once. Phase 6 uses it for deliveries |
| `app/repositories/inventory.py` | Locks, searches, and the check that movements equal balances |
| `app/{api,schemas}/inventory.py` | Endpoints, and what they accept and return |
| `scripts/check_stock.py` | Runs that check from the terminal |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/inventory/` | Stock and Movements pages, the four dialogs, and stock on a material's page |
| `lib/records.js` | Loads and changes records (moved from `features/masterdata/hooks.js`) |
| `lib/formRules.js` | Form rules that several features share |
| `components/Tabs.jsx` | The tab bar, shared with Administration |

The architecture plans 32 tables. `IDEMPOTENCY_KEYS` is one more, because the plan asks that a
repeated request returns the first result, and that result has to be stored somewhere.

## Known limits

- Deliveries against purchase orders come in Phase 6. **Receive stock** is for everything else, such
  as opening stock.
- Reserved stock is always 0 until production plans arrive in Phase 7, so the page does not show it.
- Stock value comes in Phase 8. Low stock is shown on a material's page, but alerts come later.
- One action moves one material. There is no list form yet.
- Request keys are kept forever. They are small, but a later phase can clear old ones.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 140: 32 unit and 108 on real Oracle |
| `npm --prefix frontend test` | 42 |

## Common errors

| Message | Fix |
| --- | --- |
| `ORA-00942` on the Stock page | The tables are missing. Run the migration (step 1) |
| No **Receive stock** button | Your role may not move stock. Sign in as a Store/Warehouse Executive |
| `Only ... available in ...` | Someone took it first, or the count is wrong. Check Movements |
| `Stock changed while you were counting` | Close the form and count again |
| `This form was already saved once with different values` | The first try did work. Close the form and look at Movements |
| `Field required` for `Idempotency-Key` in `/docs` | Type any new value of at least 8 characters |
| `These balances do not match their movements` | Someone changed the table directly in Oracle. Count those materials again |

## Checklist

- [ ] Issuing more than there is gets refused
- [ ] A transfer shows two lines in Movements
- [ ] `check_stock.py` says OK
- [ ] The administrator sees stock but has no buttons to move it
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 4: stock balances, movements and simultaneous issues`
