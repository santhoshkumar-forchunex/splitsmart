# SplitSmart – Smart Trip Expense Splitter

A web app where a group of friends records shared expenses during a trip. SplitSmart shows
who owes what and works out **who pays whom with the fewest possible payments**. Each friend
logs in, joins the trip with an invite link, and confirms the payments they receive.

## Features

**Splitting (Level 1)**
- **Trips** with a name and currency; add and remove members.
- **Expenses** with description, amount, payer, date and category (food, travel, stay, fun,
  other), split **equally** among selected members, by **exact amounts**, or by **percentages**.
  Validation: amounts > 0, splits must add up to the total (0.01 rounding allowed),
  percentages must total 100, payer and participants must be members.
- **Balances**: net balance per member (paid minus share), green when owed, red when owing.
- **Settle up**: the minimum number of payments, e.g. "Meera pays Diya 10,572.90". A greedy
  plan plus an exact zero-sum-subgroup search for up to 8 members; the plan with fewer
  payments wins.
- **Summary** (total, cost per person, biggest spender, category chart) and **CSV export**.
- **Demo data**: one button loads "Goa 2026" (5 friends, 12 expenses, all split types).
- Money is stored as **integer cents**, so the balances always sum to exactly 0.

**Sharing and trust (Level 2)**
- **Accounts.** Register and log in. A trip is visible only to the people who joined it: its
  owner, and friends who used its **invite link** (`/#join=CODE`). The owner can make a new
  code to stop the old link working.
- **"This is me"**: each person links their account to their name in the trip. The **You** card
  then shows "you owe …" / "you get back …" and exactly whom to pay.
- **Payment confirmation.** "Mark paid" creates a payment that is **awaiting confirmation**. The
  person who received the money confirms or **rejects** it ("money not received"). The trip
  owner confirms for friends without an account. **Only confirmed payments change balances.**
- **Roles.** Owner: delete the trip, remove members, new invite code. Everyone: add expenses
  and payments. An expense can be edited or deleted by whoever added it, or by the owner.
- **History** of every change: who added, edited or deleted what, and who confirmed or rejected
  which payment.
- **Operations**: automatic database migrations, a login rate limit, security headers,
  `/api/health` (database + schema readiness), and request logs with `X-Request-ID`.

## Screenshots

![Confirming a payment](docs/screenshots/level2-confirm-payment.png)

Asha's view: Ben says he paid her, and she confirms or rejects it. The plan line shows
"awaiting confirmation" until she decides.

More: [demo trip with the You card and history](docs/screenshots/level2-demo-my-view.png),
[login](docs/screenshots/level2-login.png), [Level 1 overview](docs/screenshots/overview.png).

## How to run

Requirements: Python 3.12.

```bash
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000, **create an account**, then click **Load demo data (Goa 2026)**.
You are Diya in the demo. To try several people, open the invite link in another browser or a
private window, create a second account, and click "This is me" on a name.
The API docs are at http://127.0.0.1:8000/docs.

Data is stored in `splitsmart.db`. On startup the schema is migrated automatically. A
database from Level 1 keeps its trips, and the first account registered becomes their owner.

| Environment variable | Purpose | Default |
|---|---|---|
| `SPLITSMART_DB` | database file | `splitsmart.db` |
| `SPLITSMART_SECURE_COOKIES=1` | `Secure` session cookie (use behind HTTPS) | off |
| `SPLITSMART_AUTH_RATE` | login/register attempts per window, per address | `10/300` |
| `SPLITSMART_LOG_LEVEL` | request log level | `INFO` |

## How to test

```bash
pip install -r requirements-dev.txt
pytest                                   # 336 tests: unit, API, migrations, security, 6 browser E2E
pytest --cov=app --cov-fail-under=95     # with coverage (99 %)
ruff check . && ruff format --check .    # lint and formatting
python scripts/real_check.py             # live server on port 8100, 93 checks, then stops it
```

- The **browser E2E tests** (`tests/e2e/`) use Playwright with the installed Microsoft Edge
  and their own server on port 8100. They are skipped if the browser or the port is unavailable.
  Set `SPLITSMART_E2E_BROWSER=chromium` to use Playwright's Chromium
  (`python -m playwright install chromium`).
- `scripts/real_check.py` uses a throw-away `realcheck.db`. It checks the demo against a hand
  calculation, the multi-user flows (invite, join, confirm, reject), the history, headers and
  the rate limit. Its last output is in [docs/real_check_output.txt](docs/real_check_output.txt).
- CI: [.github/workflows/ci.yml](.github/workflows/ci.yml) runs lint, tests with coverage, E2E
  and the real check on every push.

## Project structure

```
app/
  main.py               FastAPI app, routers, health check, static files
  database.py           SQLite engine and session (foreign keys on)
  migrations.py         runs Alembic at startup (stamps Level 1 databases first)
  models.py             User, AuthSession, GroupAccess, Group, Member, Expense, ExpenseShare,
                        Settlement (with status), Activity
  schemas.py            Pydantic request/response models
  security.py           scrypt password hashing, session tokens
  auth.py               current user from the cookie or Bearer token
  ratelimit.py          login/register rate limit
  middleware.py         request log + X-Request-ID, security headers
  routes/               auth, groups (members, invites, "This is me"), expenses,
                        settlements (confirm/reject), reports, activity, demo
  services/             splits, settlement plan, balances, money, activity, demo
migrations/             Alembic revisions 0001 (Level 1) … 0004 (activity)
static/                 index.html, app.js, styles.css, favicon.svg (no build step)
tests/                  unit, API, auth, payments, activity, hardening, migrations; e2e/ (Playwright)
scripts/real_check.py   end-to-end check against a live server
```

## API overview

All `/api/groups…` and `/api/demo` endpoints need a login (cookie or `Authorization: Bearer`).

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | accounts and sessions |
| GET | `/api/auth/me` | the logged-in user |
| GET/POST | `/api/groups` | my trips / create a trip (`my_name` links you) |
| POST | `/api/groups/join` | join with an invite code |
| GET/DELETE | `/api/groups/{gid}` | trip detail / delete (owner) |
| POST | `/api/groups/{gid}/invite` | new invite code (owner) |
| POST | `/api/groups/{gid}/members` | add member |
| POST/DELETE | `/api/groups/{gid}/members/{mid}/claim` | "This is me" / "Not me" |
| DELETE | `/api/groups/{gid}/members/{mid}` | remove member (owner; 409 if still used) |
| GET/POST | `/api/groups/{gid}/expenses` | list / add expense |
| GET/PUT/DELETE | `/api/groups/{gid}/expenses/{eid}` | read / edit / delete expense |
| GET/POST | `/api/groups/{gid}/settlements` | list / record payment |
| POST | `/api/groups/{gid}/settlements/{sid}/confirm`, `…/reject` | receiver's decision |
| DELETE | `/api/groups/{gid}/settlements/{sid}` | delete payment |
| GET | `/api/groups/{gid}/balances`, `/settle-up`, `/summary` | balances, plan, totals |
| GET | `/api/groups/{gid}/export/balances.csv`, `/export/settle-up.csv` | CSV exports |
| GET | `/api/groups/{gid}/activity` | history, newest first |
| POST | `/api/demo` | load the demo trip (replaces your previous demo) |
| GET | `/api/health` | readiness: database and schema (503 when not ready) |

Errors: 401 (log in), 403 (not allowed, e.g. owner-only), 404 (not found, or a trip you have
not joined), 409 (conflict), 422 (invalid input, with a readable `detail`), 429 (too many
login attempts).

## Documents

- [REPORT.md](REPORT.md): Level 1 report. [REPORT-LEVEL2.md](REPORT-LEVEL2.md): Level 2 report.
- [ROADMAP.md](ROADMAP.md): Level 2 candidates and the design notes. [DECISIONS.md](DECISIONS.md): every choice made.
- [docs/level2-review.md](docs/level2-review.md): self-review iterations. [docs/level2-step-c.md](docs/level2-step-c.md): clean install and security pass.
