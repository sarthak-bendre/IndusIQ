# Phase 2: Login and roles

## Goal

People sign in, and each role can do only what it is allowed to do. Every login, refusal and change
is recorded.

**Gate:** a wrong password gives 401, and a Viewer calling an Administrator endpoint gives 403.

## Commands

Phase 1 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Install API packages | `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt` | No errors |
| 2. Add the token secret | `backend\.venv\Scripts\python backend\scripts\create_env.py` | `Added JWT_SECRET to backend\.env`, or `Kept existing` if it is already there |
| 3. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0001 -> 0002`, or nothing if it already ran |
| 4. Create your administrator | `backend\.venv\Scripts\python backend\scripts\create_admin.py` | `Created you@example.com as Administrator.` |
| 5. Install page packages | `npm --prefix frontend ci` | `found 0 vulnerabilities` |

Step 4 asks for a name, an email and a password of at least 12 characters. The password does not
appear while you type.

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

1. Open <http://localhost:5173>. The login page appears. Enter your email with a wrong password. The
   page says "The email or password is not correct". That is the 401.
2. Sign in with the right password and open Administration. Add a user with the role Management
   Viewer.
3. Sign out, then sign in as the Viewer. The Administration link is gone, and
   <http://localhost:5173/admin/users> says "Your role cannot open this page".
4. The page only hides things; the API decides. To see the 403 itself, open
   <http://localhost:8000/docs>, run `POST /api/auth/login` as the Viewer, copy `access_token`, choose
   **Authorize**, paste it, and run `GET /api/users`.
5. Sign in as yourself again and open the audit log. The wrong password and the refused request are
   both there.

## What each role may do at the start

| Permission | Administrator | Production Planner | Store/Warehouse Executive | Procurement Officer | Procurement Manager | Finance Manager | Management Viewer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Manage users, roles and settings | Yes |  |  |  |  |  |  |
| Edit materials and warehouses | Yes |  |  |  |  |  |  |
| Edit suppliers | Yes |  |  | Yes | Yes |  |  |
| View stock | Yes | Yes | Yes | Yes | Yes | Yes |  |
| Receive, issue, transfer, adjust and inspect stock |  |  | Yes |  |  |  |  |
| Manage products, BOMs and production plans |  | Yes |  |  |  |  |  |
| View shortages | Yes | Yes |  | Yes | Yes |  |  |
| Create requisitions |  | Yes |  | Yes |  |  |  |
| Approve requisitions, first step |  |  |  |  | Yes |  |  |
| Approve high-value requisitions |  |  |  |  |  | Yes |  |
| Create and send purchase orders |  |  |  | Yes |  |  |  |
| View supplier prices |  |  |  | Yes | Yes | Yes |  |
| View supplier scores |  |  |  | Yes | Yes | Yes | Yes |
| View spend and stock valuation |  |  |  |  | Yes | Yes | Yes |
| View the audit log | Yes |  |  |  |  |  |  |
| Ask the assistant | Yes | Yes | Yes | Yes | Yes | Yes | Yes |

An administrator can change this under Administration, Roles. The Administrator role starts without
the right to approve purchases or move stock, so that running the system stays separate from running
the business.

## Endpoints

| Endpoint | Who may call it |
| --- | --- |
| `POST /api/auth/login`, `/refresh`, `/logout` | Anyone |
| `GET /api/auth/me` | Anyone signed in |
| `GET`, `POST /api/users`; `PATCH /api/users/{id}` | `system.manage` |
| `POST /api/users/{id}/activate`, `/deactivate`, `/password` | `system.manage` |
| `GET /api/roles`, `/api/permissions`; `PUT /api/roles/{id}/permissions` | `system.manage` |
| `GET /api/audit-logs` | `audit.view` |

Lists take `page`, `page_size` and `sort`, and return `items`, `total`, `page` and `page_size`.

A later phase protects its own endpoint like this:

```python
MaterialEditor = Annotated[CurrentUser, Depends(require_permission(PermissionCode.MATERIAL_MANAGE))]


@router.post("/materials")
def create_material(data: MaterialCreate, session: SessionDep, user: MaterialEditor): ...
```

## How a session works

- **Access token.** Lasts 15 minutes and lives only in the page's memory. It holds the user ID and
  expiry, nothing else. Permissions are read from the database on every request, so a role change or
  a deactivated account takes effect at once.
- **Refresh token.** Lasts 7 days in a cookie that JavaScript cannot read. The database keeps only
  its hash. Each token works once: using it gives a new pair.
- **A stolen token.** If a used refresh token comes back, two people hold the same session, so the
  whole session ends and the audit log says so.
- **Guessing passwords.** After 5 wrong passwords in a row for one email, that email waits up to 15
  minutes. The answer is the same whether or not the email exists.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0002_login_and_roles.py` | Six tables, their grants, and the starting roles and permissions |
| `migrations/grants.py` | Gives the API's database user access to one table |
| `app/core/security.py` | Password hashes and tokens |
| `app/core/permissions.py` | The list of permissions. The check each endpoint uses is in `app/api/access.py` since Phase 3 |
| `app/models/` | `access.py`: users, roles, permissions and sessions. `audit.py`: the audit log |
| `app/{api,services,repositories,schemas}/` | One file per layer for login, users, roles and audit |
| `scripts/create_admin.py` | Creates an administrator from the terminal |

| File in `frontend/src/` | What it does |
| --- | --- |
| `api/client.js` | Holds the access token, renews it and sends the request again |
| `auth/` | Login page, session, and the wrapper that protects a page |
| `features/admin/` | Users, roles and audit log |
| `features/account/` | Your own details; the start page until the dashboard in Phase 8 |
| `components/` | Table, dialog, form field, button and messages, for every later phase |
| `lib/useUrlFilters.js` | Keeps filters and page number in the address |

## Rules that protect the system

- Nobody can deactivate their own account or change their own role.
- At least one active user must always be able to manage the system, even if two administrators
  deactivate each other at the same moment.
- Users are deactivated, never deleted, so history keeps its names.
- The API's database user can add to the audit log and read it, but Oracle refuses updates and
  deletes.
- Passwords and tokens are never written to the audit log.

## Known limits

- People cannot change their own password yet. The administrator who sets it knows it.
- Signing out or resetting a password stops the session from being renewed, but an access token
  already in use works until it expires, at most 15 minutes. Deactivating a user has no such delay.
- Someone who knows your email can block your login for 15 minutes by guessing wrong on purpose.
- Roles can be edited but not added or removed.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 74: 32 unit and 42 on real Oracle |
| `npm --prefix frontend test` | 27 |

The integration tests cover the gate, every endpoint without a login and as a Viewer, token reuse,
several requests at the same moment, and the audit log's database rights.

## Common errors

| Message | Fix |
| --- | --- |
| `Field required` for `jwt_secret` | Run `create_env.py` (step 2) |
| `ORA-00942` when you sign in | The tables are missing. Run the migration (step 3) |
| `There are no roles yet` | Run the migration (step 3), then `create_admin.py` again |
| `Too many failed attempts` | Wait for the time shown. Resetting the password does not shorten it |
| No administrator can sign in | Run `create_admin.py` with a new email |
| Signed out after every reload | Open the page as <http://localhost:5173>. Browsers keep this cookie only on `localhost` or with HTTPS |
| `Some chunks are larger than 500 kB` during `npm run build` | Not an error. The page files can be split when the app grows |

## Checklist

- [ ] A wrong password is refused and a Viewer cannot open or call Administration
- [ ] Your own administrator account works
- [ ] The audit log shows both refusals
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 2: login, roles, user administration and audit log`
