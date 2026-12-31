# Phase 1: App skeleton

## Goal

A FastAPI service and a React page that talk to each other and to Oracle.

**Gate:** a browser page shows live API and database health, and stopping Oracle turns it red.

## Commands

Phase 0 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Install API packages | `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt` | No errors |
| 2. Add the test users | `backend\.venv\Scripts\python backend\scripts\setup_database.py` | `INDUSIQ_TEST_OWNER: created` and `INDUSIQ_TEST_APP: created` |
| 3. Run the migrations | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade  -> 0001` |
| 4. Install page packages | `npm --prefix frontend ci` | `found 0 vulnerabilities` |

If you created `backend\.env` during Phase 0, change its `DB_DSN` to `127.0.0.1:1521/FREEPDB1`.
With `localhost`, Windows tries IPv6 first and each new connection takes 2 seconds longer.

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

1. Open <http://localhost:5173>. The green lamp is lit and the page says "Everything is running".
2. Run `docker compose stop oracle`. Within about 10 seconds the red lamp lights and the page says
   "The database is not answering". The API still says "Answering".
3. Run `docker compose up -d --wait oracle`. The page turns green by itself.
4. Press Ctrl+C in the API terminal. The page says "The API is not answering".

Keep the page visible while you test: browsers slow down pages in hidden tabs.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `app/main.py` | Creates the API |
| `app/core/config.py` | Reads settings. The API's settings leave out the schema owner's password |
| `app/core/errors.py` | The error format, request IDs and the handlers that produce them |
| `app/db/base.py` | Base class for tables, with fixed constraint names |
| `app/db/connect.py` | Logs in to Oracle with a time limit |
| `app/db/session.py` | Connection pool, and one session per request |
| `app/{api,services,repositories,schemas}/health.py` | `GET /api/health`, one file per layer |
| `alembic.ini`, `migrations/` | Migrations, run as the schema owner |

| File in `frontend/` | What it does |
| --- | --- |
| `vite.config.js` | Dev server on port 5173; sends `/api` to FastAPI |
| `src/main.jsx`, `src/App.jsx` | Start React; list the routes |
| `src/index.css` | Tailwind and the design colours and font |
| `src/api/client.js` | Axios instance that turns every failure into one `ApiError` |
| `src/layouts/AppLayout.jsx` | Sidebar and page area |
| `src/components/` | `StatusBadge` and the page for unknown addresses |
| `src/features/system/` | The status page |

## How errors look

Every failed request returns the same shape:

```json
{ "error": { "code": "validation_error", "message": "...", "fields": { "lines.0.quantity": "..." }, "request_id": "..." } }
```

`request_id` is also in the `X-Request-ID` header and in the API's log. Unexpected errors return
code 500 and never show internal details.

`GET /api/health` answers 200 even when Oracle is down, because the request itself worked. The body
then says `"status": "degraded"`.

## Choices made in this phase

- **Time limits on Oracle.** The Oracle driver has no time limit on login, so a frozen database left
  requests hanging. Logins now stop after 4 seconds, idle connections are tested with a short limit,
  and queries have a longer one. A health check answers in about 8 seconds at worst.
- **Separate test schema.** Tests run migrations down and up again, so they use their own pair of
  database users and never touch development data.
- **Empty first migration.** No tables are needed until login. Migration `0001` proves that
  migrations run in both directions.
- **Packages wait until they are used.** React Hook Form, Zod and Recharts arrive with the first
  form and chart.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 37: 26 unit and 11 on real Oracle |
| `npm --prefix frontend test` | 9 |

New in this phase: the error format for each kind of failure, a stopped and a frozen Oracle, pool
recovery, migrations down and up, and the page turning red and green.

## Common errors

| Message | Fix |
| --- | --- |
| `Field required` for `db_dsn` or `db_app_user` | `backend\.env` is missing. Run `create_env.py`, then `setup_database.py` |
| `ORA-01017` in the tests | The test users are missing. Run `setup_database.py` |
| `Found another Vite dev process for this project` | The page is already being served. Open <http://localhost:5173> |
| `Port 5173 is already in use` | Another program uses the port. Close it |
| `[Errno 10048]` when the API starts | Port 8000 is taken. Close the other program, or add `--port 8001` and set `API_PROXY_TARGET` in `frontend\.env` |
| `No module named 'app'` | Start the API from the `backend` folder |

## Checklist

- [ ] The page is green, turns red when Oracle stops, and recovers by itself
- [ ] <http://localhost:8000/docs> opens
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`, `.venv`, `node_modules` or `dist`

Commit message: `Phase 1: API skeleton, Oracle pool, migrations and status page`
