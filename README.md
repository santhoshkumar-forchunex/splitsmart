# SplitSmart – Smart Trip Expense Splitter

A web app where a group of friends records shared expenses during a trip. SplitSmart shows
who owes what and works out **who pays whom with the fewest possible payments**.

## Features

- **Trips (groups)** with a name and currency; add and remove members.
- **Expenses** with description, amount, payer, date and category (food, travel, stay, fun,
  other), split **equally** among selected members, by **exact amounts**, or by **percentages**.
  Validation: amounts > 0, splits must add up to the total (0.01 rounding allowed),
  percentages must total 100, payer and participants must be members.
- **Edit and delete** expenses; balances update immediately.
- **Balances**: net balance per member (paid minus share), green when owed, red when owing.
- **Settle up**: the minimum number of payments, e.g. "Meera pays Diya 10572.90".
  Greedy max-creditor/max-debtor plus an exact zero-sum-subgroup search for up to
  8 members; the plan with fewer payments wins. One click records a planned payment.
- **Settlements**: record any payment between members; balances update.
- **Summary**: total trip cost, cost per person, biggest spender, spend-by-category bar chart.
- **CSV export** of balances and of the settle-up plan.
- **Demo data**: one button loads "Goa 2026" (5 friends, 12 expenses, all split types).
- Money is stored as **integer cents**, so the balances always sum to exactly 0.

## Screenshots

![SplitSmart with the Goa 2026 demo trip](docs/screenshots/overview.png)

The screenshot shows the demo trip: members, balances (green/red), the 4-payment settle-up
plan, the expense form, the expense list, and the summary with the category chart.

## How to run

Requirements: Python 3.12.

```bash
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and click **Load demo data (Goa 2026)**.
The API docs are at http://127.0.0.1:8000/docs.

Data is stored in `splitsmart.db` in the project folder. Set the `SPLITSMART_DB`
environment variable to use another file.

## How to test

```bash
pip install -r requirements-dev.txt
pytest                         # 258 unit, API and frontend-consistency tests
pytest --cov=app               # with coverage
ruff check . && ruff format --check .   # lint and formatting
python scripts/real_check.py   # starts a real server, calls every endpoint, stops it
```

`scripts/real_check.py` uses a throw-away `realcheck.db`, checks the demo trip against a
hand calculation, confirms that the balances sum to exactly 0, loads the page in headless
Edge/Chrome (skipped if neither is installed) to check what it renders, and exits with
code 0 when every check passes. Its last output is in [docs/real_check_output.txt](docs/real_check_output.txt).

## Project structure

```
app/
  main.py               FastAPI app, routers, static files
  database.py           SQLite engine and session (foreign keys on)
  models.py             SQLAlchemy models (Group, Member, Expense, ExpenseShare, Settlement)
  schemas.py            Pydantic request/response models
  routes/               groups, expenses, settlements, reports (balances, settle-up, summary, CSV), demo
  services/
    splits.py           equal / exact / percent splits in cents
    settlement.py       greedy + exact minimum-payment planner
    balances.py         balances and summary
    money.py            decimal <-> cents helpers
    demo.py             "Goa 2026" demo data
static/                 index.html, app.js, styles.css (no build step)
tests/                  pytest unit and API tests
scripts/real_check.py   end-to-end check against a live server
```

## API overview

| Method | Path | Purpose |
|--------|------|---------|
| GET/POST | `/api/groups` | list / create groups |
| GET/DELETE | `/api/groups/{gid}` | group detail / delete |
| POST | `/api/groups/{gid}/members` | add member |
| DELETE | `/api/groups/{gid}/members/{mid}` | remove member (409 if still used) |
| GET/POST | `/api/groups/{gid}/expenses` | list / add expense |
| GET/PUT/DELETE | `/api/groups/{gid}/expenses/{eid}` | read / edit / delete expense |
| GET/POST | `/api/groups/{gid}/settlements` | list / record payment |
| DELETE | `/api/groups/{gid}/settlements/{sid}` | delete payment |
| GET | `/api/groups/{gid}/balances` | net balances |
| GET | `/api/groups/{gid}/settle-up` | minimum payment plan |
| GET | `/api/groups/{gid}/summary` | totals, per person, by category, biggest spender |
| GET | `/api/groups/{gid}/export/balances.csv` | balances as CSV |
| GET | `/api/groups/{gid}/export/settle-up.csv` | settle-up plan as CSV |
| POST | `/api/demo` | load the demo trip |

Errors: 404 (not found), 422 (invalid input, with a readable `detail`), 409 (conflict).
