# Phase 11: Security, speed and the end-to-end test

## Goal

Nothing new to click in this phase. It proves that what was built can be trusted:

- **Security:** IndusIQ was attacked on purpose, as a stranger and as each role. What was found is fixed,
  and has a test so that it stays fixed.
- **Speed:** the pages were measured with five years of data instead of a few sample records.
- **End to end:** a real browser does a whole purchase by itself, each step signed in as the right person.

**Gate:** All tests pass, and the complete purchase runs without anyone touching it.

## Commands

Phase 10 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Install the end-to-end test | `npm --prefix frontend install` | `found 0 vulnerabilities`. It adds Playwright, about 14 MB, and uses the Edge that Windows brings along |
| 2. Update the package installer | `backend\.venv\Scripts\python -m pip install --upgrade pip` | `Successfully installed pip-...`, or that it is up to date |
| 3. Update the database | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0010 -> 0011` |

## Test the gate

**The purchase that runs by itself**

1. Run this. IndusIQ may stay open, because the test has its own ports and its own part of the database:

   ```powershell
   npm --prefix frontend run e2e
   ```

2. After about 40 seconds it says `1 passed`. To watch the browser while it works:

   ```powershell
   npm --prefix frontend run e2e -- --headed
   ```

This is what happens:

| Step | Who | What they do |
| --- | --- | --- |
| 1 | Production Planner | Plans 50 pumps. They need 200 bearings, 120 are in stock, so 80 are short |
| 2 | Procurement Officer | Requests the 80 bearings for ₹1,20,000. There is no button to approve their own requisition |
| 3 | Finance Manager | Opens it too early, and cannot approve yet |
| 4 | Procurement Manager | Approves it. Above ₹1,00,000 it then goes to Finance |
| 5 | Finance Manager | Approves it |
| 6 | Procurement Officer | Creates the order and marks it as sent |
| 7 | Storekeeper | Records a delivery of 50, and rejects 2 with rust. They see no price anywhere |
| 8 | Production Planner | Sees 168 usable bearings, and no shortage, because the other 32 are due in time |
| 9 | Storekeeper | Records the other 32, all good. The order is complete |
| 10 | Production Planner | Finds nothing short, reserves the 200 bearings and starts production |

The test also fails if any page reports an error on the way. To make sure that it notices mistakes, it ran
against two servers that were broken on purpose. One forgot the deliveries on their way, the other left out
Finance. It failed both times, at the right step.

**The login limit**

3. Sign out and try to sign in six times with a wrong password. The sixth time it says how long to wait. This
   existed before. New is a second limit for one address, which stops somebody who tries one common
   password on every account.

**The checks**

4. Run the package check, and then all tests from the table below:

   ```powershell
   backend\.venv\Scripts\python backend\scripts\check_packages.py
   ```

## What the security review found

About 12,000 strange requests were sent to all endpoints: texts instead of numbers, numbers with 140 digits,
database commands, dates from the year 1. Each finding below is fixed and has a test.

| Found | What could happen | Now |
| --- | --- | --- |
| Only the email counted for the login limit | Somebody could try one common password on every account | After 50 failed logins from one address, that address waits up to 15 minutes. Correct logins do not count |
| A request could have any size, even without a login | A few large ones could fill the memory of the server | More than 1 MB is refused before it is read |
| Numbers with more than 125 digits | "Unexpected error" instead of an explanation | `A number is too large.` |
| Reports that begin in the year 1 | The same | Reports begin in the year 2000 or later |
| Database errors in the log contained the values | Emails and password hashes could end up in the log | The log has the error without the values |
| Browsers could keep a copy of an answer | The next person at the same PC might find it | Every answer says that it must not be kept |
| An old version of `pip` had 12 known holes | It only installs packages, so IndusIQ itself was never affected | Updated |

This was checked too, and was already right:

- All 123 endpoints ask for the permission of the table in the architecture. Only signing in, signing out,
  renewing a login and the system status work without one.
- Tokens that were changed, unsigned, or signed with a guessed key are refused.
- Database commands typed into a search box are only searched for, never run.
- The storekeeper and the planner receive no amount from any endpoint, not even a hidden one. A test reads
  every page as both of them, including pages that a later phase adds.
- An exported file cannot run a formula in Excel.
- No password or key is in the code or in the history on GitHub.

## Speed

`check_speed.py` fills the test part of the database with five years of a busy company: 2,000 materials,
300,000 stock movements, 12,000 requisitions, 11,800 orders and 400,000 entries in the audit log. Then it
opens every page, 77 in all, and measures how long the API takes.

Half of the pages need less than 60 milliseconds. These are the slowest, measured in turn with the
version of phase 10 and of phase 11 on the same records:

| Page | Before | Now |
| --- | --- | --- |
| Alerts | 1.1 s | 1.0 s |
| Reports, Slow and excess | 1.0 s | 0.8 s |
| Dashboard | 0.9 s | 0.7 s |
| Stock, To reorder | 0.9 s | 0.6 s |
| Stock, Movements | 0.23 s | 0.05 s |

Expect up to half as much again while the PC is busy. The first four calculate all 2,000 materials each time
they open, so that they are never out of date. `check_speed.py` reports a problem above 2 seconds.

What was slow, and why:

- **Reading thousands of rows.** The program fetched 100 rows per trip to Oracle, so one report needed
  hundreds of trips. Now it fetches 1,000.
- **The list of movements.** Oracle sorted all 300,000 to show the newest 25. The new index (migration 0011)
  has them in order already. So this page stays fast, however long the history gets.
- **The usual supplier of each material.** All offers were loaded to keep one for each material. Now Oracle
  makes the choice.

This is the only index that was added. The others exist since the earlier phases, and an index that nothing
uses only makes saving slower. Issuing stock takes about 45 ms with all these records.

Measure it yourself, in about a minute and a half:

```powershell
backend\.venv\Scripts\python backend\scripts\check_speed.py
```

Run it, the end-to-end test and the backend tests **one after the other**. They share the test part of the
database, and each one empties it first. Your own data is in another part, which none of them touches.

## The test cases of the blueprint

| Case | Test |
| --- | --- |
| Receive 50 against an open order | `test_fifty_received_and_forty_five_accepted` |
| Receive only a part | `test_a_delivery_can_bring_part_of_the_lines`, and the end-to-end test |
| Issue more than there is | `test_a_crowd_takes_exactly_what_is_there` |
| Two people issue at the same moment | `test_two_simultaneous_issues_cannot_take_the_same_stock` |
| 200 bearings needed, 120 usable | `test_a_hundred_pumps_are_short_of_eighty_bearings`, and the end-to-end test |
| A delivery after the agreed day | `test_a_late_delivery_lowers_the_score` (new) |
| Approving without the permission | `test_other_roles_cannot_decide`, now with the entry in the audit log |
| The assistant is asked for amounts by the storekeeper | `test_a_storekeeper_cannot_ask_about_spending` |
| The assistant finds nothing | `test_nothing_spent_and_nothing_in_stock` |
| More arrives than was ordered | `test_a_small_over_delivery_is_allowed_only_by_the_setting` |

## Settings

| Setting in `backend/.env` | Without it | What it is |
| --- | --- | --- |
| `LOGIN_ADDRESS_LIMIT` | `50` | Failed logins from one address within 15 minutes. A whole office can share one address |
| `REQUEST_SIZE_LIMIT` | `1000000` | The largest request, in bytes |

## Files

| File in `backend/` | What it does |
| --- | --- |
| `app/services/login_limit.py` | Counts the failed logins of each address |
| `app/core/request_size.py` | Refuses requests that are too large |
| `app/core/errors.py` | Explains numbers that are too large, and tells browsers to keep nothing |
| `app/db/session.py` | Leaves values out of errors, and fetches 1,000 rows per trip |
| `app/repositories/stock_facts.py` | Lets Oracle choose the usual supplier |
| `migrations/versions/0011_movement_order.py` | The index for the list of movements |
| `scripts/check_speed.py`, `scripts/sample_volume.py` | Measure every page, and the five years of data for it |
| `scripts/check_packages.py` | Asks the public list osv.dev whether an installed package has a known hole. It sends only names and versions |
| `scripts/serve_e2e.py` | The API for the end-to-end test, with its people and records |
| `scripts/schema_for_tests.py` | Empties the test part of the database, and never another one |
| `tests/integration/test_security.py`, `tests/unit/test_login_limit.py` | One test for each finding above |

| File in `frontend/` | What it does |
| --- | --- |
| `playwright.config.js` | Starts the API on port 8001 and the finished page on port 5174, then Edge |
| `e2e/purchase.e2e.js` | The purchase, step by step |

## Known limits

- **One API process answers about 9 pages per second** if the dashboard is among them, because it
  calculates every material. That is enough for about 100 people who work normally. If 25 people click in
  the same second, they wait about 2 seconds. Phase 12 can start several processes.
- After signing out or a new password, a token that somebody copied before still works for up to 15
  minutes. Deactivating a user works at once.
- The failed logins of an address are counted in memory, so they start at zero when the API restarts. The
  limit for each email is in the database and stays.
- The API reference at `/docs` is open without a login. It shows how the endpoints are called, which is
  public on GitHub anyway, and no data. In phase 12 it is no longer reachable from outside.
- An administrator can give any role any permission. That is their task, and the audit log records it.
- HTTPS, the address of the visitor behind Nginx, and backups belong to phase 12.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 502: 197 unit and 305 on real Oracle |
| `npm --prefix frontend test` | 135 |
| `npm --prefix frontend run e2e` | 1, the whole purchase |

## Common errors

| Message | Fix |
| --- | --- |
| `http://127.0.0.1:5174 is already used` or the same with port 8001 | An earlier run is still open. Close its terminal, or restart the PC |
| `Chromium distribution 'msedge' is not found` | Set another installed browser first: `$env:E2E_BROWSER = 'chrome'` |
| `ORA-` errors, or tests that fail for no reason | Two test runs at the same time. Wait for the first, then start again |
| `Too many failed attempts` for everybody in an office | Wait 15 minutes, or raise `LOGIN_ADDRESS_LIMIT` in `backend/.env` |
| The end-to-end test fails | It names the step. `frontend/e2e/.results/failures` shows what the page looked like |
| `PROBLEM` from `check_speed.py` | Another program may be busy. Run it again with `--keep`. If it stays slow, its first line names the page |

## Checklist

- [ ] `npm --prefix frontend run e2e` says `1 passed`
- [ ] All backend and frontend tests pass
- [ ] `check_packages.py` and `npm audit` find nothing
- [ ] `check_speed.py` says `OK`
- [ ] IndusIQ works as before, and Stock, Movements opens at once
- [ ] `git status` does not list `.env`

Commit message: `Phase 11: Security, speed and end-to-end test`
