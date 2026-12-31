# IndusIQ

Inventory and procurement platform for manufacturers. It connects production plans, stock, purchasing and
supplier performance: a plan is expanded through its bill of materials, shortages become purchase requests,
and inspected deliveries update the stock.

**Stack:** React, FastAPI, Oracle AI Database 26ai Free, Nginx, Docker.

![The dashboard of a procurement manager](docs/images/dashboard.png)

## What it does

- **Stock** in several warehouses. Each change is a movement that nobody can edit afterwards.
- **Production plans** with versions of the bill of materials. IndusIQ calculates what is short, and for when.
- **Purchasing** from the request to the inspected delivery. The amount decides who has to approve.
- **Reports** on stock value, spending, price increases, slow stock and how well each supplier delivers.
- **Alerts and reorder suggestions** for what is short, late, waiting or more expensive.
- **An assistant** that answers questions in plain words, with the same figures as the reports. It runs on
  your own PC and is optional.
- **Seven roles.** Each person sees only what their work needs, and an audit log records who changed what.

All 12 phases of the plan are complete. There is [a guide for each one](#guides).

## Start it

You need [Git](https://git-scm.com/downloads) and [Docker Desktop](https://www.docker.com/products/docker-desktop/),
which must be running. Plan for 10 GB of free disk space and 4 GB of free memory. Run these in PowerShell,
one after the other.

1. Get the project:

   ```powershell
   git clone https://github.com/sarthak-bendre/IndusIQ.git
   ```

   ```powershell
   cd IndusIQ
   ```

2. Create the two `.env` files with random passwords. You never need to type these passwords:

   ```powershell
   docker run --rm -v "${PWD}:/indusiq" python:3.13.18-slim-trixie python /indusiq/backend/scripts/create_env.py
   ```

3. Start everything. The first time downloads about 1.2 GB. After that it takes about two minutes:

   ```powershell
   docker compose up -d --wait
   ```

4. Create the administrator. It asks for a name, an email and a password. These are what you sign in with:

   ```powershell
   docker compose exec api python scripts/create_admin.py
   ```

5. Open <http://localhost:8080> and sign in.

**Look around with sample data.** This adds an invented pump factory in Maharashtra, with 46 materials, 10
suppliers and half a year of purchases. All names in it end with `(demo)`, and the menu shows
`Torna Pumps (demo)`. Do this only where no real data will be kept, because it cannot be removed again:

```powershell
docker compose exec api python scripts/seed_demo.py --logins
```

It asks for one password, at least 12 characters long. With it you can sign in as each of these people:

| Email | Role | Try this |
| --- | --- | --- |
| `sneha.patil@example.com` | Production Planner | Production, Shortages: 80 bearings are missing |
| `amol.shinde@example.com` | Procurement Officer | Procurement, Orders: one is late |
| `madhuri.kulkarni@example.com` | Procurement Manager | Dashboard, then the requisition that waits for approval |
| `shantanu.deshmukh@example.com` | Finance Manager | Reports, Spending and Price increases |
| `ganesh.jadhav@example.com` | Store/Warehouse Executive | Stock. They see no price anywhere |
| `rohini.gaikwad@example.com` | Management Viewer | Reports, Supplier scores |

## Everyday commands

Run these from the project folder.

| Task | Command |
| --- | --- |
| Start | `docker compose up -d --wait` |
| Stop, keep the data | `docker compose down` |
| Install a new version | `git pull`, then `docker compose up -d --build --wait` |
| See what runs | `docker compose ps` |
| Read the messages of the API | `docker compose logs api --tail 50` |
| Save a backup now | `docker compose exec backup python scripts/backup.py` |
| Restore a backup | `docker compose run --rm setup python scripts/restore.py NAME.zip` |

**`docker compose down -v` also deletes the database.**

## Backups

IndusIQ saves every record once a day in the folder `backups`, and keeps the last 14 days. People can go on
working meanwhile. A restore first checks the file and saves what is there now. Then it replaces every record
and compares each table with the backup.

A backup on the same disk does not help when that disk breaks. Set `BACKUP_FOLDER` in `.env` to a folder on
another disk, such as `E:/IndusIQ-backups`, and run `docker compose up -d --wait` again. The files hold names,
prices and hashed passwords, so keep them private.

Moving to a new PC, HTTPS for other PCs in the network, and all settings are in the
[guide for phase 12](docs/phases/phase-12-deployment.md).

## How it is built

```mermaid
flowchart LR
    browser["Browser"] -->|"port 8080, or HTTPS"| web["web<br>Nginx with the React page"]
    web -->|"/api"| api["api<br>FastAPI, 3 processes"]
    api --> oracle[("oracle<br>Oracle AI Database")]
    api -.->|"optional"| llm["Ollama on the PC<br>for the assistant"]
    setup["setup<br>brings the tables up to date"] --> oracle
    backup["backup<br>once a day"] --> oracle
    backup --> files["folder backups"]
```

Each box with a small name is a container. Only `web` can be reached from the browser. `api` signs in to
Oracle with an account that cannot change the tables, and cannot edit stock movements or the audit log.

These are the most important of the 33 tables. [All tables are here](docs/database.md).

```mermaid
erDiagram
    products ||--o{ bom_headers : "is built by"
    bom_headers ||--|{ bom_items : lists
    materials ||--o{ bom_items : "is used in"
    products ||--o{ production_plans : "is planned in"
    production_plans ||--o{ material_requirements : needs
    materials ||--o{ material_requirements : "is needed as"
    materials ||--o{ inventory : "is in stock as"
    warehouses ||--o{ inventory : holds
    purchase_requisitions ||--|{ requisition_items : "asks for"
    materials ||--o{ requisition_items : "is asked for in"
    purchase_requisitions ||--o{ purchase_orders : "is ordered with"
    suppliers ||--o{ purchase_orders : receives
    purchase_orders ||--o{ goods_receipts : "arrives in"
```

| Path | Contents |
| --- | --- |
| `backend/app/` | FastAPI service: `api` calls `services`, which call `repositories`. `integrations` talks to the language model |
| `backend/migrations/` | Versioned database changes |
| `backend/scripts/` | Setup, administrator, sample data, backup, restore and checks |
| `backend/tests/` | `unit` needs nothing running; `integration` needs Oracle |
| `database/startup/` | Scripts that the Oracle container runs when it starts |
| `frontend/src/` | React app, with one folder per business feature |
| `frontend/nginx/` | How Nginx serves the page and passes requests to the API |
| `frontend/e2e/` | A whole purchase that a browser does by itself |

## More pictures

| | |
| --- | --- |
| ![Shortages](docs/images/shortages.png) What is short for the confirmed plans | ![Purchase order](docs/images/order.png) An order and what arrived |
| ![Supplier scores](docs/images/suppliers.png) How well each supplier delivers | ![Assistant](docs/images/assistant.png) A question to the assistant |

## Change the code

For this you also need Python 3.12+ and Node.js 22.12+. The first line checks that everything is there. Skip
`create_env.py` and `create_admin.py` if you did them above.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check-environment.ps1
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python backend\scripts\create_env.py
docker compose up -d --wait oracle
backend\.venv\Scripts\python backend\scripts\setup_database.py
backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head
backend\.venv\Scripts\python backend\scripts\create_admin.py
npm --prefix frontend ci
```

Then use two terminals, both starting in the project folder. Changes show up as soon as you save a file.

Terminal 1, the API:

```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:create_app --factory --reload --reload-dir app
```

Terminal 2, the web page:

```powershell
cd frontend
npm run dev
```

Open <http://localhost:5173>. The API reference is at <http://localhost:8000/docs>. Both show the same database
as port 8080.

The assistant needs a language model. Everything else works without it. Install
[Ollama](https://ollama.com/download), then run `ollama pull llama3.2:3b` (about 2 GB).

| Task | Command |
| --- | --- |
| Run all backend tests, about 4 minutes | `backend\.venv\Scripts\python -m pytest backend` |
| Run the backend tests that need no database | `backend\.venv\Scripts\python -m pytest backend -m "not integration"` |
| Run the frontend tests | `npm --prefix frontend test` |
| Let a browser do a whole purchase by itself | `npm --prefix frontend run e2e` |
| Check that stock movements and reservations add up | `backend\.venv\Scripts\python backend\scripts\check_stock.py` |
| Check every figure in the reports against its own SQL | `backend\.venv\Scripts\python backend\scripts\check_reports.py` |
| Measure every page with five years of data | `backend\.venv\Scripts\python backend\scripts\check_speed.py` |
| Look for packages with known security holes | `backend\.venv\Scripts\python backend\scripts\check_packages.py`, then `npm --prefix frontend audit` |

Run the backend tests, the browser test and the speed check one after the other. They share a test part of
the database and empty it. Your own data is in another part, which they never touch.

## Guides

| Phase | Guide |
| --- | --- |
| 0 | [Setup](docs/phases/phase-00-setup.md) |
| 1 | [App skeleton](docs/phases/phase-01-app-skeleton.md) |
| 2 | [Login and roles](docs/phases/phase-02-login-and-roles.md) |
| 3 | [Master data](docs/phases/phase-03-master-data.md) |
| 4 | [Stock](docs/phases/phase-04-stock.md) |
| 5 | [Requisitions and approvals](docs/phases/phase-05-requisitions.md) |
| 6 | [Purchase orders and deliveries](docs/phases/phase-06-orders-and-deliveries.md) |
| 7 | [Production plans and shortages](docs/phases/phase-07-production.md) |
| 8 | [Dashboard and supplier scores](docs/phases/phase-08-dashboard-and-reports.md) |
| 9 | [Alerts and reorder suggestions](docs/phases/phase-09-alerts-and-reorder.md) |
| 10 | [AI assistant](docs/phases/phase-10-ai-assistant.md) |
| 11 | [Security, speed and the end-to-end test](docs/phases/phase-11-hardening.md) |
| 12 | [Deployment](docs/phases/phase-12-deployment.md) |
