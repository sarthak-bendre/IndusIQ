# Phase 10: The AI assistant

## Goal

People can ask IndusIQ in their own words, such as "Why is material BRG-6205 at risk of shortage?" The
answer shows the figures, which records and days they cover, and a link to the full page.

The AI has two small tasks: it reads the question, and it picks which details to show. Everything else is
done by IndusIQ. So the AI cannot calculate anything, make up a figure, see what a role may not see, or
change a record.

**Gate:** Restricted, unknown and no-data questions are all handled correctly.

## Commands

Phase 9 must be finished and Oracle running. Run these in PowerShell from the project folder.

| Step | Command | Expected result |
| --- | --- | --- |
| 1. Check the AI | `ollama list` | A line with `llama3.2:3b` |
| 2. Get it, if the line is missing | `ollama pull llama3.2:3b` | `success`. This downloads about 2 GB |
| 3. Install what changed | `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt` | `Requirement already satisfied` if you ran the tests before |
| 4. Add the new settings to `.env` (optional) | `backend\.venv\Scripts\python backend\scripts\create_env.py` | Names the three new settings. Without them, IndusIQ uses the same values |

There is no migration in this phase. If PowerShell does not know `ollama`, install it from
<https://ollama.com/download>.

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

Use the people of the sample data. Set their passwords under Administration, Users.

**Answers with their figures**

1. Sign in as the Procurement Manager, Madhuri Kulkarni (`madhuri.kulkarni@example.com`), and open
   **Assistant**. Ask `Which materials are below the reorder point?` The first question takes about 10
   seconds, because the AI has to start. After that it takes about a second.
2. Choose **Open the full page**. **To reorder** lists the same materials. Go back: the answer is still
   there.
3. Ask `What is our procurement spend this quarter?` **Dates** shows the first day of the quarter up to
   today. The full page has the same amount and the same dates.
4. Ask `Which supplier has the best on-time delivery record?` and
   `Why is material BRG-6205 at risk of shortage?`

**A restricted question**

5. Sign in as the storekeeper, Ganesh Jadhav (`ganesh.jadhav@example.com`). Ask
   `How much did we spend this month?` The answer says that the role does not include purchase spending,
   and that nothing was looked up.
6. As an administrator, open Administration, Audit log, and show **Refused requests**. The attempt is
   there: `Refused: needs spend.view`.

**An unknown question**

7. Ask `What is the weather in Pune?` The assistant cannot answer this, and lists what it can answer.
8. Ask `Approve PR-0003`. It only answers questions and cannot approve anything. The requisition stays as
   it was.

**A question without data**

9. As Madhuri, ask `What did we spend at Tata Steel last month?` No material or supplier matches that name.
10. Ask `What will steel cost next year?` The assistant makes no forecasts.

**Without the AI**

11. Quit Ollama: right-click its icon next to the clock and choose **Quit Ollama**. Ask any question. The
    page says that the language model is not answering, and shows no figures. All other pages still work.
12. Start Ollama again from the Start menu.

## How a question is answered

| Step | Who | What happens |
| --- | --- | --- |
| 1 | IndusIQ | Requests such as "Approve ..." or "Delete ..." end here |
| 2 | AI | Picks one topic from the list below, and copies the material or supplier from the question |
| 3 | IndusIQ | Checks both. A topic that is not on the list is not supported. A name that is not in the question does not count |
| 4 | IndusIQ | Checks the role. Without the permission, nothing is looked up, and the audit log gets an entry |
| 5 | IndusIQ | Works out the dates, finds the material or supplier, and gets the figures from the same code as the full page |
| 6 | IndusIQ | Writes the answer, and a few more sentences about the figures |
| 7 | AI | Picks at most 3 of those sentences for this question |
| 8 | IndusIQ | Shows the answer, the sentences, the figures, the dates and the link |

**Why the AI does not write the explanation itself.** That was tried first, with a check that every number
is correct. About one explanation in three was still wrong: a stock that has to be reordered was called
"sufficient", and suppliers were said to have spent what was paid to them. All numbers in them were right,
so a check of the numbers cannot find such mistakes. Now the AI can pick a less useful sentence, but not a
wrong one.

## What it can answer

| Topic | Example | Permission |
| --- | --- | --- |
| What to reorder | Which materials are below the reorder point? | `stock.view` |
| Stock of a material | How many BRG-6205 do we have? | `stock.view` |
| Shortages for production | What is missing for production? | `shortage.view` |
| Slow stock | Which stock has not been used for a long time? | `stock.view` or `spend.view` |
| Excess stock | What do we have too much of? | `stock.view` or `spend.view` |
| Stock value | What is our stock worth? | `spend.view` |
| Purchase spending | What is our procurement spend this quarter? | `spend.view` |
| Supplier scores | Which supplier has the best score? | `supplier.view_scores` |
| Deliveries on time | Which supplier has the best on-time delivery record? | `supplier.view_scores` |
| Quality of deliveries | Which supplier delivers the best quality? | `supplier.view_scores` |
| Price increases | Which prices went up in the last 90 days? | `supplier.view_prices` |
| Late orders | Which orders are late? | The same as the page Orders |
| Open orders | Which orders are still open? | The same as the page Orders |
| Waiting for approval | What is waiting for my approval? | `requisition.approve` or `requisition.approve_high_value` |

- **Everyone may ask** (`assistant.ask`), and gets only what their role may see on the other pages.
- **Times it knows:** today, yesterday, this or last week, month, quarter, year and financial year, "the
  last 90 days", "in November", "since October" and "in 2026". Without a time, it takes this month and the
  five before, like the reports.
- **`All`** next to Material or Supplier means that the figures are not limited to one. If the question
  named one, write its code or its full name.
- **What a question names but a topic cannot follow** is written below the answer. For example, what to
  reorder is only known for today.
- **The question itself is never stored.** The audit log keeps who asked, the topic, and whether there was
  an answer. Questions and answers stay on the page until it is reloaded or the person signs out.

## Settings

| Setting in `backend/.env` | Without it | What it is |
| --- | --- | --- |
| `LLM_URL` | `http://127.0.0.1:11434/v1` | Where the language model runs |
| `LLM_MODEL` | `llama3.2:3b` | Its name |
| `LLM_API_KEY` | Empty | Ollama needs none |

With Ollama, everything is free and stays on this PC. Any service with the chat completions format works
too, if it can follow a JSON schema. **It then receives every question and the sentences of each answer,
with names, quantities and amounts.** Check with the company before you change these settings. A key
belongs in `.env` only, never in the code or on GitHub.

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET /api/assistant` | Whether the AI is running, and example questions for this role |
| `POST /api/assistant/ask` | Answers one question. `status` is `answered`, `no_data`, `not_supported`, `not_allowed` or `unclear`. If the AI is off: 503 with `assistant_unavailable` |

## Files

| File in `backend/` | What it does |
| --- | --- |
| `app/integrations/llm.py` | The only file that knows where the language model runs and how to talk to it |
| `app/services/assistant.py` | The steps above, and the instructions for the AI |
| `app/services/assistant_topics.py` | The list of topics with their permissions |
| `app/services/assistant_stock.py`, `app/services/assistant_purchasing.py` | Get the figures from the existing services, and write the sentences |
| `app/services/assistant_finding.py` | What a topic is asked, and what it returns |
| `app/services/assistant_text.py` | Finds dates, names and requests in a question, without the AI |
| `app/core/words.py` | Writes numbers, amounts and dates as in India |
| `app/api/assistant.py`, `app/schemas/assistant.py` | Endpoints, and what they return |
| `tests/fake_llm.py` | Stands in for the AI, so that the tests need no Ollama |
| `tests/unit/test_assistant*.py`, `tests/unit/test_llm.py`, `tests/unit/test_words.py` | Reading questions, picking sentences, and an AI that is off, slow or unreadable |
| `tests/integration/test_assistant.py` | The gate, and every topic for every role |

| File in `frontend/src/` | What it does |
| --- | --- |
| `features/assistant/AssistantPage.jsx` | The question box and the examples |
| `features/assistant/Answer.jsx` | One answer with its figures |
| `features/assistant/hooks.js` | Asks, and keeps the answers of this visit |

## Known limits

- The AI sometimes picks the wrong topic. **Understood as** shows which one it took. Ask again in other
  words, or use the full page. While building, it understood 27 of 30 questions that it had never seen
  before, and 82 of 83 after its instructions were improved. So expect a wrong topic now and then.
- Each question stands alone. "And last month?" does not work.
- It understands English only.
- It looks back and at today. It makes no forecasts and gives no advice of its own.
- It cannot create, approve or change anything.
- At most four questions are answered at the same time. The fifth person is asked to try again.

## Tests

| Command | Tests at the end of this phase |
| --- | --- |
| `backend\.venv\Scripts\python -m pytest backend` | 476: 179 unit and 297 on real Oracle |
| `npm --prefix frontend test` | 135 |

## Common errors

| Message | Fix |
| --- | --- |
| `The AI is not running` | Start Ollama from the Start menu. Then check with `ollama list` that it has the model of `LLM_MODEL` |
| `The assistant's language model is not answering` | The same. If Ollama is running, the PC may be short of memory: close large programs and ask again |
| The first question takes long | Ollama loads the model into memory. After 5 minutes without a question it unloads it again |
| `No material or supplier matches ...` | Check the spelling, or ask with the code of the material |
| `Your role does not include this topic` | An administrator can change what the role may see |
| `ModuleNotFoundError: No module named 'httpx2'` | Install the requirements (step 3) |

## Checklist

- [ ] An answer shows the same figures and dates as its full page
- [ ] A storekeeper gets no spending, and the attempt is in the audit log
- [ ] The weather and `Approve PR-0003` are not supported
- [ ] An unknown supplier gives no figures
- [ ] With Ollama off, the page says so and makes nothing up
- [ ] All backend and frontend tests pass
- [ ] `git status` does not list `.env`

Commit message: `Phase 10: AI assistant`
