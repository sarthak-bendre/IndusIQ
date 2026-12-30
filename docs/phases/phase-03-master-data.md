# Phase 3: Master data

## Goal

IndusIQ knows the materials a factory uses, the warehouses that hold them, the suppliers, and what
each supplier charges. Every later phase refers to these records: stock counts materials, plans
consume them, and purchase orders buy them from suppliers.

**Gate:** create, search and deactivate each one; a duplicate code is rejected.

## Commands

Phase 2 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Run the migrations | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0002 -> 0003` and `0003 -> 0004`, or nothing if they already ran |
| 2. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `materials: 46 added`, `warehouses: 4 added`, `suppliers: 10 added`, `supplier materials: 59 added` |

There are no new packages and no new settings.

Step 2 fills the database with an invented pump factory. It is safe to run twice, but IndusIQ never
deletes records, so skip it if you want to start with only your own data.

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

Sign in as your administrator at <http://localhost:5173>.

1. Open Materials and add one with the code `test-01`. The list shows it as `TEST-01`.
2. Add another with the code `Test-01`. The form says "Another material already has this code."
3. Type `test` in the search box. Only your material is left.
4. Open it and choose **Deactivate**. It stays in the list as Deactivated, and disappears when the
   status filter is Active.
5. Do the same under Warehouses and Suppliers. A supplier has no code, so its name must be unique.
6. Open Administration, Audit log. Every step is there.

To try prices, add a user with the role Procurement Officer under Administration and sign in as
them. Open a supplier: prices are visible, and **Add material** sets what that supplier sells. Your
administrator sees the same page without prices.

## Who may do what

| | Administrator | Planner | Warehouse | Procurement Officer | Procurement Manager | Finance | Viewer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| See materials and warehouses | Yes | Yes | Yes | Yes | Yes | Yes |  |
| Edit materials and warehouses | Yes |  |  |  |  |  |  |
| See standard cost | Yes |  |  | Yes | Yes | Yes |  |
| See suppliers | Yes |  |  | Yes | Yes | Yes |  |
| Edit suppliers | Yes |  |  | Yes | Yes |  |  |
| See supplier prices |  |  |  | Yes | Yes | Yes |  |
| Edit what a supplier sells |  |  |  | Yes | Yes |  |  |

Where someone may see a record but not a price, the API sends `null` for it. The audit log says
"hidden" instead of the price, so an administrator cannot read it there either.

## Endpoints

| Endpoint | Permission |
| --- | --- |
| `GET /api/materials`, `/categories`, `/{id}`; `GET /api/warehouses` | `stock.view` or `material.manage` |
| `POST /api/materials`, `/api/warehouses`; `PATCH /{id}`; `POST /{id}/activate`, `/deactivate` | `material.manage` |
| `GET /api/suppliers`, `/{id}`, `/{id}/materials`; `GET /api/materials/{id}/suppliers` | `supplier.manage` or `supplier.view_prices` |
| `POST /api/suppliers`; `PATCH /{id}`; `POST /{id}/activate`, `/deactivate` | `supplier.manage` |
| `POST /api/suppliers/{id}/materials`; `PATCH /{material_id}`; `POST /{material_id}/activate`, `/deactivate` | `supplier.manage` and `supplier.view_prices` |

Lists take `search`, `is_active`, `page`, `page_size` and `sort`. Materials also take `category`.
Amounts and quantities are text, such as `"180.50"`, because JavaScript numbers lose digits.

## Rules

- **Codes.** Material and warehouse codes are stored in capitals, so `brg-6205` and `BRG-6205` are
  the same. Supplier names ignore capitals too. Oracle enforces this, even when two people save at
  the same moment.
- **Nothing is deleted.** Records are deactivated, and the API's database user has no right to
  delete them. A deactivated material cannot be added to a supplier.
- **Units.** Pieces and sets are whole numbers. Once a supplier quotes a price for a material, its
  unit cannot change: a price per kg would silently become a price per piece.
- **Reorder level.** Leave it empty. Phase 9 calculates it from usage and delivery time; a value
  here overrides that.
- **Categories** are created by typing them. `bearings` becomes `Bearings` if that already exists.
- **Edits** send only the fields that changed, so two people editing different fields of one record
  do not undo each other.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0003_audit_entity_name.py` | The audit log keeps the name a record had at the time |
| `migrations/versions/0004_master_data.py` | Four tables, their rules and grants |
| `app/models/master_data.py` | The four tables as Python classes |
| `app/schemas/master_data.py` | What the API accepts and returns, and the list of units |
| `app/api/access.py` | Reads the caller from the token and checks the permission (moved from `core/permissions.py`) |
| `app/{api,services}/` | `materials.py`, `warehouses.py`, `suppliers.py` |
| `app/services/records.py` | Create, edit and deactivate with an audit entry, shared by every kind of record |
| `scripts/seed_demo.py` | The sample factory |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/masterdata/` | The five pages, their dialogs and form rules |
| `components/FormDialog.jsx` | A dialog with a form that shows the API's errors beside each field |
| `components/ActiveDialog.jsx`, `filters.jsx`, `RowActions.jsx` | Shared with user administration |
| `lib/format.js` | Rupees and quantities in Indian format |

## Known limits

- Stock quantities come in [Phase 4](phase-04-stock.md).
- A supplier has one current price per material. Old prices are only in the audit log, where they
  are hidden from people who may not see prices.
- Amounts are in rupees only.
- Units are a fixed list. To add one, change `Unit` in `schemas/master_data.py` and `UNITS` in
  `features/masterdata/schemas.js`.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 106: 32 unit and 74 on real Oracle |
| `npm --prefix frontend test` | 35 |

The integration tests cover the gate, each role's access, hidden prices, a unit change at the same
moment as a new price, and running the sample data twice.

## Common errors

| Message | Fix |
| --- | --- |
| `ORA-00942` on the Materials page | The tables are missing. Run the migrations (step 1) |
| `This material is already in use, counted in ...` | Its unit is fixed. Add a new material with the right unit |
| `This supplier already has this material.` | Edit the existing row, or activate it again |
| A price column is missing | Your role may not see prices. See the table above |
| Suppliers is missing from the menu | The same: only purchasing, finance and administrators see suppliers |
| `materials: 0 added` from the sample data | It already ran |

## Checklist

- [ ] A material, a warehouse and a supplier can be added, found and deactivated
- [ ] A duplicate code is refused, also with different capitals
- [ ] The administrator does not see supplier prices, and a Procurement Officer does
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 3: materials, warehouses, suppliers and sample data`
