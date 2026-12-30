# IndusIQ

Inventory and procurement platform for manufacturers. It connects production plans, stock,
purchasing and supplier performance: a plan is expanded through its bill of materials, shortages
become purchase requests, and inspected deliveries update stock.

**Stack:** React, FastAPI, Oracle AI Database 26ai Free, Docker.

**Status:** Phase 0 of 12 (setup) is complete. There is no application to open yet.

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
```

The last command prints the Oracle version and `Phase 0 gate passed`. The first
`docker compose up` downloads about 0.9 GB.

Details, tests and fixes for common errors: [Phase 0 guide](docs/phases/phase-00-setup.md).

## Everyday commands

| Task | Command |
| --- | --- |
| Start Oracle | `docker compose up -d --wait` |
| Stop Oracle, keep the data | `docker compose down` |
| Run all tests | `backend\.venv\Scripts\python -m pytest backend` |
| Run tests that need no database | `backend\.venv\Scripts\python -m pytest backend -m "not integration"` |

`docker compose down -v` also deletes the database.

## Folders

| Path | Contents |
| --- | --- |
| `backend/app/` | FastAPI service: `api` calls `services`, which call `repositories` |
| `backend/scripts/` | Database setup and checks |
| `backend/tests/` | `unit` needs nothing running; `integration` needs Oracle |
| `database/startup/` | Script the Oracle container runs when it starts |
| `docs/phases/` | One guide per phase |
| `frontend/` | React app, added in Phase 1 |
| `scripts/` | Checks for the development PC |
