# Phase 12: Deployment

## Goal

Until now IndusIQ ran in two terminals on the PC where it was developed. Now one command starts all of it, on
any PC that has Docker:

- **Containers** for the web page, the API and the backups, next to the one for Oracle. They start again by
  themselves after a crash or a restart of the PC.
- **Nginx** in front. It serves the page, passes requests to the API and hides everything else.
- **Backups** once a day, and a restore that proves that every row is back.
- **Complete demo data**, marked as invented on every page, and a [README](../../README.md) for people who
  have never seen the project.

**Gate:** A fresh clone runs by following only the README, and a backup restores successfully.

## Commands

Run these in PowerShell from the project folder. Docker Desktop must be running.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Save what you have | `backend\.venv\Scripts\python backend\scripts\backup.py` | `Saved ... rows of 32 tables in ...` |
| 2. Add the new settings | `backend\.venv\Scripts\python backend\scripts\create_env.py` | `Added WEB_PORT, BACKUP_FOLDER to .env`, or `Kept existing` |
| 3. Start everything | `docker compose up -d --wait` | Every container is `Healthy`. The first time takes some minutes |
| 4. Look at it | `docker compose ps` | `api`, `backup`, `oracle` and `web` are `(healthy)` |
| 5. Add the new sample plans | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `production plans: 5 added` |

Step 3 replaces the Oracle container once. Your data stays, because it is in a Docker volume and not in the
container.

IndusIQ is then at <http://localhost:8080>. The two terminals for development still work, at
<http://localhost:5173>, with the same database. You only need them to change the code.

## Test the gate

Test it in a second copy with its own database, so that yours is not touched. Oracle then runs twice, which
needs about 5 GB of memory for Docker.

**A fresh clone runs from the README**

1. Get the project again, into another folder, and follow the README up to step 2:

   ```powershell
   git clone https://github.com/sarthak-bendre/IndusIQ.git D:\IndusIQ-test
   ```

   ```powershell
   cd D:\IndusIQ-test
   ```

   ```powershell
   docker run --rm -v "${PWD}:/indusiq" python:3.13.18-slim-trixie python /indusiq/backend/scripts/create_env.py
   ```

2. Your own IndusIQ already uses the names and ports. Open `D:\IndusIQ-test\.env`, change these two lines, and
   add the third:

   ```text
   ORACLE_PORT=1531
   WEB_PORT=8090
   COMPOSE_PROJECT_NAME=indusiq-test
   ```

3. Go on with step 3 of the README, up to the sample data. Open <http://127.0.0.1:8090> instead of port 8080.
   With `127.0.0.1` instead of `localhost`, the browser keeps the two logins apart.
4. Sign in as `sneha.patil@example.com`. The menu shows `Torna Pumps (demo)`, and Production, Shortages says that 80
   `BRG-6205` are missing.

**A backup restores**

5. Save a backup, and note the name of the file:

   ```powershell
   docker compose exec backup python scripts/backup.py
   ```

6. Delete the database of this copy. **Look at the folder first: it must be `D:\IndusIQ-test`:**

   ```powershell
   docker compose down -v
   ```

7. Start again, with an empty database. Nobody can sign in now:

   ```powershell
   docker compose up -d --wait
   ```

8. Restore the backup, with the name from step 5. Type `yes` when it asks:

   ```powershell
   docker compose run --rm setup python scripts/restore.py indusiq-YYYY-MM-DD-HHMMSS.zip
   ```

   It ends with `OK: every table has exactly the rows of the backup.`

9. Sign in again. Everything is back. Two checks prove it:

   ```powershell
   docker compose exec api python scripts/check_stock.py
   ```

   ```powershell
   docker compose exec api python scripts/check_reports.py
   ```

10. Remove the test copy. **Again, only in `D:\IndusIQ-test`:**

    ```powershell
    docker compose down -v
    ```

    ```powershell
    docker image rm indusiq-test-web indusiq-test-backend
    ```

    Then delete the folder.

## The five containers

| Container | What it does | What it may do |
| --- | --- | --- |
| `web` | Nginx: the page, and the way to the API | The only one that a browser reaches. Knows no password |
| `api` | FastAPI in three processes | Signs in to Oracle as `INDUSIQ_APP`, which cannot change tables |
| `setup` | Creates the database users and updates the tables, then ends. `Exited (0)` is right | The only one with the administrator password, and only while it runs |
| `backup` | Saves every record once a day | Reads as the owner of the tables, and writes only in the backup folder |
| `oracle` | The database | Can be reached from this PC only |

The first four cannot change their own files, do not run as administrator, and keep only the latest messages,
so the disk does not fill up.

Three processes answer more than one, because Python uses one processor core for each. Measured on the
development PC with the sample data, through Nginx:

| People who click at the same moment | One process | Three processes |
| --- | --- | --- |
| 1 | 23 pages per second | 21 pages per second |
| 10 | 52 pages per second | 114 pages per second |
| 30 | 51 pages per second | 121 pages per second |

## Backups

The container `backup` looks every five minutes whether today's file is there. So a PC that is off at night
saves as soon as it is on. `docker compose ps` calls it `unhealthy` if there is no file of today or yesterday.

| File in `backups` | When | Deleted |
| --- | --- | --- |
| `daily-2026-12-31.zip` | Once a day | When there are more than 14 |
| `indusiq-2026-12-31-181608.zip` | When you ask for it | Never |
| `before-restore-2026-12-31-181620.zip` | Before each restore | Never |

A file is a ZIP with one table for each CSV file and a checksum for each. It holds the rows, not the tables
themselves. Those come from the migrations, so an old backup also fits into a newer IndusIQ. Signed-in
sessions are not saved, so everyone signs in again after a restore.

- **Save now:** `docker compose exec backup python scripts/backup.py`
- **Only check a file:** `docker compose run --rm setup python scripts/restore.py NAME.zip --check`
- **Restore:** `docker compose run --rm setup python scripts/restore.py NAME.zip`

During a restore IndusIQ is closed for everyone, for about 15 seconds with the sample data. If something goes
wrong in the middle, it stays closed, so nobody works with half of the records. Run the restore again then.

**Move to another PC, or replace a broken one:** follow the README there up to step 3. Copy the backup file into
the folder `backups`, and restore it. You need no password from the old PC, only the file.

**Another disk:** set this in `.env`, with forward slashes, and run `docker compose up -d --wait`:

```text
BACKUP_FOLDER=E:/IndusIQ-backups
```

The files hold names, prices and hashed passwords, and are not encrypted. Keep them as safe as the database.

## Other PCs in the network

Port 8080 answers only on the PC where IndusIQ runs. The login needs HTTPS as soon as another PC is involved, so
that nobody in the network can read passwords.

1. Get a certificate for the name of this PC, such as `indusiq.example.com`, from the person who looks after your
   network. Put it into a new folder `certificates` as `indusiq.crt`, and its key as `indusiq.key`. Git ignores
   this folder.
2. Add this line to `.env`. On Linux, write `:` instead of `;`:

   ```text
   COMPOSE_FILE=docker-compose.yml;docker-compose.https.yml
   ```

3. Run `docker compose up -d --wait`. IndusIQ is then at `https://` and the name, on the usual ports 80 and 443.
   Windows may ask whether Docker may use the network.

Replace the files before the certificate ends, then run `docker compose restart web`.

## Demo data

| The blueprint asks for | The sample factory has |
| --- | --- |
| 40 to 60 materials | 46 |
| 3 to 5 warehouses | 4 |
| 8 to 12 suppliers | 10 |
| 10 products with a BOM | 10, with 12 versions |
| 3 to 6 months of movements and orders | 6 months, 41 orders |
| 10 to 20 production plans | 12. Five are new in this phase |
| Too little stock | `BRG-6205`, 80 are missing |
| Too much stock | Reports, Slow and excess stock |
| A late supplier | Panchganga Traders, 1 of 5 orders in time |
| A delivery of only a part | Two orders are partly received |
| Good quality, but a long way | Konkan Precision Parts: nothing rejected, and the longest delivery time |
| A price that rose | Reports, Price increases |

All names are invented and end with `(demo)`. New in this phase: the menu shows the company name from
Administration, Settings, on every page. For the sample it is `Torna Pumps (demo)`, so nobody takes its figures for
real ones.

There is no fixed password for the sample people, because everyone can read this project on GitHub.
`seed_demo.py --logins` asks for one. It also replaces the password if such a person has one already.

## Settings

| Setting in `.env` | Without it | What it is |
| --- | --- | --- |
| `WEB_PORT` | `8080` | Where IndusIQ answers on this PC |
| `ORACLE_PORT` | `1521` | Where Oracle answers on this PC, for development |
| `BACKUP_FOLDER` | `backups` | Where the backups go |
| `API_PROCESSES` | `3` | Processes of the API. More than processor cores are of no use |
| `DOCKER_LLM_URL` | Ollama on this PC | The language model for the API in Docker. For development it is `LLM_URL` in `backend/.env` |
| `COMPOSE_FILE` | `docker-compose.yml` | Add `docker-compose.https.yml` for HTTPS |

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml`, `docker-compose.https.yml` | The five containers, and the changes for HTTPS |
| `backend/Dockerfile`, `frontend/Dockerfile` | How the two images are built |
| `backend/requirements-app.txt`, `backend/constraints.txt` | What the API needs without the tests, and the exact version of every package |
| `frontend/nginx/site.conf` | The page, the way to the API and the rules for browsers |
| `frontend/nginx/default.conf`, `https.conf`, `health.conf` | The ports: without a certificate, with one, and for Docker's own check |
| `backend/scripts/backup.py`, `restore.py`, `backup_file.py` | Save, restore, and the format of the file |
| `database/startup/keep-logs-small.sh` | Stops Oracle from keeping every change log until the disk is full |
| `frontend/src/lib/zodSetup.js` | Lets the form checks work with the strict rules for browsers |
| `docs/database.md` | All tables and how they belong together |

## Known limits

- **A restore goes back to the backup.** What was recorded after it is lost. With one backup a day that is up to
  one day. Save one by hand before risky work.
- **It is one PC.** If it is off, IndusIQ is off.
- **With Docker Desktop, all PCs look like one address.** So the limit of 50 failed logins within 15 minutes
  counts for everybody together. The limit for each email is not affected. On a Linux server each PC has
  its own address.
- **Oracle Free** uses at most 2 processor cores and 2 GB of memory, and stores up to 12 GB.
- **The image of Oracle has no program for backups of its own.** That is why IndusIQ has one. It reads all rows, so
  it fits a database of this size, not one with hundreds of millions of rows.
- The assistant uses Ollama on the PC itself. On Linux, Ollama must also accept requests from Docker. See
  `OLLAMA_HOST` in its documentation.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 507: 201 unit and 306 on real Oracle |
| `npm --prefix frontend test` | 136 |
| `npm --prefix frontend run e2e` | 1, the whole purchase |

The first command did not start since phase 10, because two pairs of test files had the same name. The tests
themselves were run in two parts and passed. Now the command works as written.

Oracle cannot read all tables as of one moment if one of them was changed a few seconds before. This happens at
the very first start, when the first backup follows the new tables. The backup then waits and tries again. A
test covers it.

## Common errors

| Message | Fix |
| --- | --- |
| `Run python backend/scripts/create_env.py first` | The file `.env` is missing. Do step 2 of the README |
| `ports are not available` or `port is already allocated` | Another program uses the port. Change `WEB_PORT` or `ORACLE_PORT` in `.env` |
| `The process cannot access the file because it is being used by another process` while building | Windows held a file for a moment. Run the same command again |
| `service "setup" didn't complete successfully` | `docker compose logs setup` says why |
| `Can't locate revision` in those messages | The database is newer than the image. Run `docker compose up -d --build --wait` |
| `container ...-web-1 is unhealthy` with HTTPS | `docker compose logs web` names the file of the certificate that is missing or wrong |
| The page is old after `git pull` | Build it again: `docker compose up -d --build --wait` |
| `Not restored: ...` | The rest of the line says why. Before `This replaces every record` nothing was changed |
| The API says that the database is down after a failed restore | It stays closed on purpose. Run the restore again |
| `The assistant's language model is not answering` only at port 8080 | Ollama does not run on the PC, or `DOCKER_LLM_URL` is wrong |

## Checklist

- [ ] `docker compose ps` shows four containers, all `(healthy)`
- [ ] <http://localhost:8080> opens, and you can sign in as before
- [ ] The folder `backups` has a file of today
- [ ] In the test copy: the README was enough to start, and the backup brought everything back
- [ ] The test copy is removed
- [ ] `git status` lists no `.env`, no backup and no certificate

Commit message: `Phase 12: Deployment, backups, demo data and README`
