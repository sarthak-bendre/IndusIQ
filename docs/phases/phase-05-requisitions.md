# Phase 5: Requisitions and approvals

## Goal

Nothing is bought because one person decided so. Someone writes a requisition that says what is
needed and why, Procurement compares what suppliers offer, and the right people approve it. Everything
that was decided stays readable afterwards: who, when, and with which comment.

**Gate:** a high-value request needs two approvals, and self-approval is refused.

## Commands

Phase 4 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Run the migration | `backend\.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head` | `Running upgrade 0005 -> 0006`, or nothing if it already ran |
| 2. Add sample data (optional) | `backend\.venv\Scripts\python backend\scripts\seed_demo.py` | `requisitions: 5 added`, and `0 added` for what you already had |

There are no new packages and no new settings.

Step 2 adds one requisition at each stage: a draft with quotations, one waiting for the Procurement
Manager, one waiting for the Finance Manager, one approved and one rejected. Each needs people to
raise and approve it, so it also adds these accounts, all marked (demo):

| Name | Role | Email |
| --- | --- | --- |
| Sneha Patil | Production Planner | `sneha.patil@example.com` |
| Amol Shinde | Procurement Officer | `amol.shinde@example.com` |
| Madhuri Kulkarni | Procurement Manager | `madhuri.kulkarni@example.com` |
| Shantanu Deshmukh | Finance Manager | `shantanu.deshmukh@example.com` |

Nobody knows their passwords. Set one under Administration, Users to sign in as them.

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

The administrator can neither raise nor approve requisitions. So first set passwords for Amol,
Madhuri and Shantanu. A private browser window for each person saves signing in and out.

**Two approvals**

1. As Amol, open Procurement and choose **New requisition**. Enter a reason, the material
   `SEA-MEC-25`, the quantity 60 and the supplier Shivneri Seals. The price fills itself in.
2. Choose **Save draft**. The value is ₹1,20,000, and the page says it needs the Procurement Manager
   and then the Finance Manager. Choose **Submit**.
3. As Madhuri, open it under **To approve** and choose **Approve**. It is not approved yet: it now
   waits for the Finance Manager.
4. As Shantanu, approve it too. Now it is approved.

**Self-approval**

5. As Amol, submit another requisition. As the administrator, change Amol's role to Procurement
   Manager, then sign in as Amol again.
6. The requisition is not in Amol's list **To approve**. Its page has no **Approve** button and says
   "You raised this requisition, so someone else must decide." The API refuses it too.
7. Give Amol the role Procurement Officer back.

**Reject and revise**

8. As Madhuri, reject a requisition. A reason is required.
9. As the person who raised it, choose **Revise**, change it and submit it again. The approvals start
   from the beginning, and the earlier decision stays on the page.

## Who can do what

| Action | Permission | Roles at the start |
| --- | --- | --- |
| Raise, edit and submit | `requisition.create` | Production Planner, Procurement Officer |
| Compare quotations, set prices | also `supplier.view_prices` | Procurement Officer |
| Approve, first step | `requisition.approve` | Procurement Manager |
| Approve, later steps | `requisition.approve_high_value` | Finance Manager |
| Change the approval rules | `system.manage` | Administrator |

Someone may change a draft if they raised it, or if they may compare quotations. Production Planners
see quantities, suppliers and decisions, but no prices. In the audit log, prices and values are hidden
from anyone who may not see them, including the administrator.

## Endpoints

All paths start with `/api/procurement/requisitions` unless they are written in full.

| Endpoint | What it does |
| --- | --- |
| `GET`, `POST` | Lists and adds. `waiting_for_me=true` is the approval queue |
| `GET`, `PUT /{id}` | One requisition, and saving a draft |
| `POST /{id}/submit`, `/approve`, `/reject`, `/revise` | Moves it to the next stage |
| `POST /{id}/items/{line}/quotations` | Adds a quotation to a line |
| `PUT`, `DELETE /{id}/quotations/{quotation}` | Changes or removes one |
| `POST /{id}/quotations/{quotation}/choose` | Takes over its supplier and price |
| `GET`, `PUT /api/approval-rules` | The approval rules |

## Rules

- **Stages.** Draft, waiting for approval, then approved or rejected. Only a draft can be changed. A
  rejected requisition becomes a draft again with **Revise**.
- **The approval rules** start as the Procurement Manager for everything, then the Finance Manager
  above ₹1,00,000. Exactly ₹1,00,000 needs one approval. The amounts are examples; change them under
  Administration, Approval rules.
- **The steps are fixed when it is submitted.** Changing the rules later does not touch what is
  already waiting.
- **Nobody approves twice, or approves their own.** You cannot decide on a requisition that you
  raised, sent for approval, or approved at an earlier step, whatever your role is.
- **You approve what you saw.** Every request carries the version that was on screen. If the
  requisition changed since, IndusIQ refuses and asks you to look again.
- **Prices.** An empty price is filled in from the chosen supplier's usual price, or else from the
  standard cost. If there is neither, it cannot be submitted.
- **Quotations.** One per supplier for each line. The page warns when the minimum order is more than
  requested, when delivery would be too late, and when the offer has expired. These are warnings only:
  the cheapest offer is not always the right one, so a person chooses.
- **A role in use keeps its permission.** You cannot take the right to approve from a role that is
  named in the rules, or that a requisition is waiting for.
- **A material's unit** cannot change once the material is on a requisition.

## How a decision works

Everything happens in one database transaction, in `services/requisitions.py`:

1. Lock the requisition with `SELECT ... FOR UPDATE`. A second decision at the same moment waits.
2. Check that it is still waiting, and that its version is the one on the approver's screen.
3. Check that it is this role's turn, and that this person has no part in it yet.
4. Record the decision, and open the next step or finish.
5. Write the audit entry and commit. If any step failed, none of it happened.

## Files

| File in `backend/` | What it does |
| --- | --- |
| `migrations/versions/0006_requisitions.py` | Five tables: requisitions, their lines, quotations, approval rules and approvals |
| `app/models/procurement.py` | The five tables as Python classes |
| `app/services/requisitions.py` | Every step from draft to decision, and who may take it |
| `app/services/approval_rules.py` | Reads, checks and changes the approval rules |
| `app/repositories/{requisitions,approval_rules}.py` | Searches, the approval queue and locks |
| `app/{api,schemas}/requisitions.py`, `app/api/approval_rules.py` | Endpoints, and what they accept and return |
| `tests/integration/test_requisitions.py` | The gate, each role's access, and decisions at the same moment |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/procurement/` | The list, the approval queue, one requisition, its form and its quotations |
| `features/admin/ApprovalRulesPage.jsx` | The approval rules |
| `components/{Table,ConfirmDialog}.jsx`, `lib/showApiError.js` | Parts that were inside other files and are now shared |

`vite.config.js` now puts the libraries in a file of their own, so browsers can keep it when only
IndusIQ changes.

## Known limits

- An approved requisition is the end for now. Purchase orders and deliveries come in Phase 6.
- Requisitions are written by hand. Phase 7 creates them from shortages.
- Nobody gets a message when something waits for them. They see the number beside **To approve**.
- A draft cannot be deleted, and a submitted requisition cannot be taken back. An approver can
  reject it with the reason.
- If the only person with a role raised the requisition, it waits until someone else gets that role.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 175: 32 unit and 143 on real Oracle |
| `npm --prefix frontend test` | 52 |

## Common errors

| Message | Fix |
| --- | --- |
| `ORA-00942` on the Procurement page | The tables are missing. Run the migration (step 1) |
| Procurement is missing from the menu | Your role may neither raise nor approve requisitions. The administrator's cannot |
| `You raised this requisition, so someone else must decide.` | This is the rule working. Someone else with that role must approve |
| `This requisition is waiting for the ...` | It is another role's turn |
| `Someone changed this requisition while you had it open.` | Close the form, read it again, then decide |
| `... has no price.` | Enter a price or choose a quotation, or set a standard cost on the material |
| `... approves step ... Change the approval rules first.` | Put another role in the rules, then change this one |
| `This material is already in use, counted in ...` | Its unit is fixed. Add a new material with the right unit |

## Checklist

- [ ] A requisition above ₹1,00,000 is approved only after two people agreed
- [ ] The person who raised it cannot approve it, even with the right role
- [ ] A rejected requisition can be revised and submitted again
- [ ] A Production Planner sees no prices
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 5: requisitions, quotations and approval rules`
