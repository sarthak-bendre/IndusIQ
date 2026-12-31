# IndusIQ

Inventory and procurement platform for manufacturers. It connects production plans, stock,
purchasing and supplier performance: a plan is expanded through its bill of materials, shortages
become purchase requests, and inspected deliveries update stock.

**Stack:** React, FastAPI, Oracle AI Database 26ai Free, Docker.

**Status:** Phases 0 (setup), 1 (app skeleton), 2 (login and roles), 3 (master data), 4 (stock), 5
(requisitions and approvals), 6 (purchase orders and deliveries), 7 (production plans and
shortages), 8 (dashboard and supplier scores), 9 (alerts and reorder suggestions), 10 (AI assistant)
and 11 (security, speed and the end-to-end test) of the 0 to 12 roadmap are complete. People can sign in and, depending on their role,
manage users, materials, warehouses and suppliers, receive, issue, transfer and count stock, plan
production and see what is short for it, raise and approve requisitions, order what was approved,
inspect what arrives, and see what the stock is worth, what was spent and how well each supplier
delivers. IndusIQ points out what is short, late, waiting or more expensive, says when and how much
to reorder, and finds stock that nobody needs. The assistant answers questions in plain words with
the same figures as the reports. A browser test does a whole purchase by itself, from the shortage to
the start of production. Deployment comes next: everything in Docker, with backups.

## Set up on Windows

You need Python 3.12+, Node.js 22.12+, Git and Docker Desktop (running). Run these in PowerShell
from the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check-environment.ps1
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python backend\scripts\create_env.py
docker compose up -d --wait
backend\.venv\Scripts\python backend\scripts\setup_database.py
backend\.venv\Scripts\python backend\scripts\check_oracle.py
backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head
backend\.venv\Scripts\python backend\scripts\create_admin.py
npm --prefix frontend ci
```

The assistant needs a language model. It runs on your own PC, and everything else works without it:
install [Ollama](https://ollama.com/download), then run `ollama pull llama3.2:3b` (about 2 GB).

The first `docker compose up` downloads about 0.9 GB. `create_admin.py` asks for the name, email and
password you will sign in with.

## Run it

Start Oracle with `docker compose up -d --wait`, then use two terminals, both starting in the
project folder.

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

Open <http://localhost:5173>. The API reference is at <http://localhost:8000/docs>.

## Everyday commands

Run these from the project folder.

| Task | Command |
| --- | --- |
| Start Oracle | `docker compose up -d --wait` |
| Stop Oracle, keep the data | `docker compose down` |
| Apply new migrations | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` |
| Add an administrator from the terminal | `backend\.venv\Scripts\python backend\scripts\create_admin.py` |
| Add the sample factory (invented data) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` |
| Check that stock movements and reservations add up | `backend\.venv\Scripts\python backend\scripts\check_stock.py` |
| Check every figure in the reports against its own SQL | `backend\.venv\Scripts\python backend\scripts\check_reports.py` |
| Run all backend tests | `backend\.venv\Scripts\python -m pytest backend` |
| Run backend tests that need no database | `backend\.venv\Scripts\python -m pytest backend -m "not integration"` |
| Run frontend tests | `npm --prefix frontend test` |
| Let a browser do a whole purchase by itself | `npm --prefix frontend run e2e` |
| Measure every page with five years of data | `backend\.venv\Scripts\python backend\scripts\check_speed.py` |
| Look for packages with known security holes | `backend\.venv\Scripts\python backend\scripts\check_packages.py`, then `npm --prefix frontend audit` |

Run the backend tests, the browser test and the speed check one after the other. They share a test part of
the database and empty it. Your own data is in another part, which they never touch.

`docker compose down -v` also deletes the database.

## Folders

| Path | Contents |
| --- | --- |
| `backend/app/` | FastAPI service: `api` calls `services`, which call `repositories`. `integrations` talks to the language model |
| `backend/migrations/` | Versioned database changes |
| `backend/scripts/` | Database setup and checks, creating an administrator, and sample data |
| `backend/tests/` | `unit` needs nothing running; `integration` needs Oracle |
| `database/startup/` | Script the Oracle container runs when it starts |
| `docs/phases/` | One guide per phase: [0, setup](docs/phases/phase-00-setup.md), [1, app skeleton](docs/phases/phase-01-app-skeleton.md), [2, login and roles](docs/phases/phase-02-login-and-roles.md), [3, master data](docs/phases/phase-03-master-data.md), [4, stock](docs/phases/phase-04-stock.md), [5, requisitions and approvals](docs/phases/phase-05-requisitions.md), [6, purchase orders and deliveries](docs/phases/phase-06-orders-and-deliveries.md), [7, production plans and shortages](docs/phases/phase-07-production.md), [8, dashboard and supplier scores](docs/phases/phase-08-dashboard-and-reports.md), [9, alerts and reorder suggestions](docs/phases/phase-09-alerts-and-reorder.md), [10, AI assistant](docs/phases/phase-10-ai-assistant.md) and [11, security, speed and the end-to-end test](docs/phases/phase-11-hardening.md) |
| `frontend/src/` | React app, with one folder per business feature |
| `frontend/e2e/` | The purchase that a browser does by itself |
| `scripts/` | Checks for the development PC |
