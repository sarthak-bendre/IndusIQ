# Phase 0: Setup

## Goal

A Git repository, the project folders, an Oracle database in Docker and two database users.

**Gate:** a Python script connects to Oracle and prints its version.

## Commands

Run these in PowerShell from the project folder, with Docker Desktop running.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Check the PC | `powershell -ExecutionPolicy Bypass -File scripts\check-environment.ps1` | Every line says `[ OK ]` |
| 2. Create the Python environment | `python -m venv backend\.venv` | No output |
| 3. Install packages | `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt` | `Successfully installed ...` |
| 4. Create passwords | `backend\.venv\Scripts\python backend\scripts\create_env.py` | `Created .env` and `Created backend\.env` |
| 5. Start Oracle | `docker compose up -d --wait oracle` | `Container indusiq-oracle Healthy` |
| 6. Create the database users | `backend\.venv\Scripts\python backend\scripts\setup_database.py` | `INDUSIQ_OWNER: created` and `INDUSIQ_APP: created` |
| 7. Run the gate | `backend\.venv\Scripts\python backend\scripts\check_oracle.py` | Oracle version, then `Phase 0 gate passed` |

Steps 4 to 7 are safe to repeat. Existing `.env` files and data are kept.

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | Runs Oracle on `localhost:1521`, reachable from this PC only, with data in a Docker volume |
| `database/startup/mark-ready.sh` | Tells the health check that the administrator password is set |
| `.env.example` | Template for the Oracle administrator password |
| `backend/.env.example` | Template for the two application users |
| `backend/scripts/create_env.py` | Creates both `.env` files with random passwords |
| `backend/scripts/setup_database.py` | Creates the tablespace and the two users |
| `backend/scripts/check_oracle.py` | The gate |
| `scripts/check-environment.ps1` | Checks tool versions, Docker and the port |

## The two users

| User | Used by | Can do |
| --- | --- | --- |
| `INDUSIQ_OWNER` | Migrations | Create tables, views, sequences, procedures and triggers |
| `INDUSIQ_APP` | The API | Log in only. Each migration grants it what it needs on each table |

This is what later makes `STOCK_MOVEMENTS` and `AUDIT_LOGS` append-only: the API's user will get
insert and read on them, and never update or delete.

The administrator password is in the root `.env`, not in `backend/.env`, so the API never holds it.
Neither file is committed.

Phase 1 added a second pair, `INDUSIQ_TEST_OWNER` and `INDUSIQ_TEST_APP`, for the automated tests.

## Choices made in this phase

- **Lite image.** Oracle's lite image is a 0.9 GB download instead of 2.1 GB. It leaves out the
  `expdp`, `impdp` and `rman` programs. The `DBMS_DATAPUMP` package is there and opens an export job
  from SQL, so the Phase 12 backup can use that.
- **Own tablespace.** The image's default tablespace is `SYSTEM`, so tables go in `INDUSIQ_DATA`
  instead. It grows up to 10 GB, below the 12 GB limit of Oracle Free.
- **Own health check.** The image reports healthy just before it sets the administrator password,
  which made the first login fail. The health check waits for both.

## Tests

This phase added 17 tests. `backend\.venv\Scripts\python -m pytest backend` runs them, along with the
tests from later phases:

- 12 unit tests: password generation, `.env` files are never overwritten, unsafe names are rejected.
- 5 integration tests on real Oracle: both users connect, tables stay out of `SYSTEM`, the app user
  can only log in, it cannot create a table, and it cannot see the owner's tables.

## Common errors

| Message | Fix |
| --- | --- |
| `failed to connect to the docker API` | Start Docker Desktop and wait until it says it is running |
| `Cannot connect to Oracle: DPY-6005` | Oracle is stopped. Run `docker compose up -d --wait oracle` |
| `ORA-01017: invalid credential` | The passwords in `.env` changed. Run `docker compose up -d --wait oracle`, then `setup_database.py`. Data is kept |
| `port is already allocated` | Change `ORACLE_PORT` in `.env` and the port in `DB_DSN` in `backend\.env` |
| `Run python backend/scripts/create_env.py first` | Do step 4 |

## Checklist

- [ ] The environment check shows no `[FAIL]`
- [ ] `docker compose ps` shows `healthy`
- [ ] The gate prints `Phase 0 gate passed`
- [ ] All tests pass
- [ ] `git status` does not list any `.env` file

Commit message: `Phase 0: project setup, Oracle container and database users`
