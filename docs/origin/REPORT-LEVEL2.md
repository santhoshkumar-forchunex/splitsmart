# SplitSmart – Level 2 report

Date: 2026-12-12. Branch `main`, last Level 1 commit `55adf87`, Level 2 commits `adccdc2` … `02868c5`.
Nothing was pushed. The user's demo server on port 8000 kept running during the work. Its database was backed up first, then migrated in place to schema `0004` with all 12 expenses kept.

## 1. Summary

Level 1 was a single-user trip splitter: anyone who opened the page could see and change every trip. Level 2 turns it into a small **multi-user** app that a group of friends can actually share.

- **Accounts and private trips.** Each person logs in. A trip is visible only to people who joined it with its invite link. Each person marks "This is me" on their own name.
- **Payments need the receiver's confirmation.** "I paid" no longer settles a debt on its own: the person who got the money confirms or rejects it. This answers the Level 1 question "what if someone says they paid but the money never came?".
- **History** of every change: who added, edited or deleted what, and who confirmed or rejected which payment.
- **Production basics.** Versioned database migrations, login rate limiting, security headers, a readiness health check, request logs with request ids, real-browser end-to-end tests, and a CI workflow.

All 8 chosen upgrades were delivered; none was cut. Tests went from **259 to 336** (all passing), coverage stayed at **99 %**, the live check grew from **65 to 93** checks (all passing), and ruff is clean. Three self-review iterations found and fixed **11 issues**.

## 2. Roadmap decision

ROADMAP.md lists 18 candidates, each scored for value, effort and risk. Eight were chosen, in dependency order:

| # | Upgrade | Why it was chosen |
|---|---|---|
| 1 | Database migrations (Alembic) | Every later upgrade changes the schema. The user's existing demo database had to be upgraded in place, not recreated. |
| 2 | Accounts + per-trip access | The biggest gap: Level 1 had no privacy at all. Every multi-user feature needs it. |
| 3 | Payment confirmation + "my view" | The question the user asked directly. It makes the balances trustworthy. |
| 4 | Activity history | Accountability once several people edit the same trip. |
| 5 | Auth hardening | Accounts without rate limits and headers would be a step backwards. |
| 6 | Health/readiness + request logging | Needed to run it as a service and to debug reports. |
| 7 | Browser end-to-end tests | The UI grew a lot. Level 1 only checked the logged-out page in a browser. |
| 8 | CI workflow | Keeps all of the above green on every push. |

Not chosen (reasons in ROADMAP.md): Docker (the engine is not running here, and starting it would change things outside this folder), multi-currency, receipts/OCR, email/push notifications (need paid or external services), recurring expenses, offline PWA, PostgreSQL, i18n, and others.

## 3. Each upgrade

**1. Migrations** (`alembic.ini`, `migrations/`, `app/migrations.py`)
- Startup runs `upgrade head`. A Level 1 database (tables but no `alembic_version`) is first stamped `0001`, then upgraded, so its data is kept.
- Batch mode keeps SQLite's AUTOINCREMENT when tables are rebuilt.
- Tests check that a fresh migrated schema equals the models, that a real Level 1 database is upgraded with its data intact, and (iteration 2) that every migration can be downgraded and re-applied.

**2. Accounts and per-trip access** (`app/security.py`, `app/auth.py`, `app/routes/auth.py`, migration `0002`)
- Register, log in, log out and "me". scrypt password hashes. A random session token, stored only as SHA-256, in an HttpOnly SameSite=Strict cookie or as a Bearer header for API clients.
- Every trip endpoint checks access. A trip you cannot see answers 404 (its existence is not revealed). Owner-only actions answer 403: delete trip, remove member, new invite code.
- An expense can be edited or deleted only by the person who added it or by the owner.
- Joining uses a 10-character invite code, or the link `/#join=CODE`. "This is me" links your account to a member. The first account registered adopts the Level 1 trips.

**3. Payment confirmation** (migration `0003`, `app/routes/settlements.py`)
- Payments are `pending`, `confirmed` or `rejected`. The receiver confirms. For a friend without an account, the trip owner confirms on their behalf.
- A payment recorded by someone who may confirm it is confirmed at once.
- **Only confirmed payments change balances**, the plan and the CSVs. Old payments were migrated as confirmed.
- UI: "awaiting confirmation" tags, Confirm/Reject buttons, and a "You" card with your balance, your own payments and the confirmations waiting for you.

**4. Activity history** (migration `0004`, `app/services/activity.py`, `GET /api/groups/{id}/activity`)
- Every change writes one plain-sentence line in the same transaction, e.g. "Asha confirmed payment Ben → Asha 100.00 INR". A failed request leaves no line.
- A collapsible History panel shows the last 50.

**5. Auth hardening** (`app/ratelimit.py`, `app/middleware.py`)
- 10 login/register attempts per 5 minutes per address, then 429 with `Retry-After`.
- A strict CSP and the other security headers on every response. The CSP is not sent on `/docs` and `/redoc` so Swagger keeps working.
- `Cache-Control: no-store` on the API.

**6. Health and request logging** (`/api/health`, `app/middleware.py`)
- Health runs `SELECT 1` and compares the database's schema revision with the code's: 200 when ready, 503 otherwise.
- One log line per request: method, path, status, duration and request id. No query strings, bodies or tokens. `X-Request-ID` is on every response.

**7. Browser E2E** (`tests/e2e/`)
- Playwright drives the installed Edge against a real uvicorn on port 8100 with a throw-away database. The tests skip if the browser or the port is unavailable.
- 6 flows: logged-out page; demo + "You" card + add expense + history; invite → join → "This is me" → pay → confirm; reject; stale invite link; owner confirming for an offline friend.
- Every flow fails on any script error, CSP violation or unexpected failed request. This caught a missing favicon and a time-zone bug (below).

**8. CI** (`.github/workflows/ci.yml`)
- GitHub-hosted Ubuntu, Python 3.12: ruff lint and format check, pytest with coverage (fails under 95 %), E2E with Playwright's Chromium, and the real check.
- Read-only token, no secrets. Not run on GitHub (no push allowed); `tests/test_ci.py` keeps it in step with the repo.

Screenshots from the E2E run: [docs/screenshots/level2-confirm-payment.png](docs/screenshots/level2-confirm-payment.png), [level2-demo-my-view.png](docs/screenshots/level2-demo-my-view.png), [level2-login.png](docs/screenshots/level2-login.png).

## 4. Before and after

| | Level 1 | Level 2 |
|---|---|---|
| Who can see a trip | anyone who opens the page | only people who joined it |
| Users | none | accounts, sessions, roles (owner/member) |
| "I paid" | settles the debt immediately | waits for the receiver's confirmation; can be rejected |
| Who did what | unknown | history of every change |
| Schema changes | `create_all` only (no upgrades) | Alembic migrations, automatic, reversible |
| API operations (OpenAPI) | 21 | 32 |
| Database tables | 5 | 9 (`users`, `sessions`, `group_access`, `activity`) |
| Login protection | – | scrypt, rate limit, generic errors |
| Security headers | none | CSP, nosniff, frame DENY, referrer, COOP, no-store |
| Health check | `{"status":"ok"}` always | database + schema readiness, 503 when not ready |
| Request logs | uvicorn default | one line per request with a request id |
| Tests | 259 | **336** (+77: auth 26, payments 8, activity 6, hardening 11, operations 7, migrations 4, review fixes 6, CI 3, E2E 6; the Level 1 test files kept their count) |
| Browser tests | 1 headless page load (logged-out) | 6 Playwright flows with two users |
| Coverage | 99 % | 99 % (99.33 % in the clean install) |
| Real check | 65 checks | 93 checks |
| CI | none | GitHub Actions workflow |

## 5. Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["index.html + app.js<br/>login, trips, You card,<br/>confirm/reject, history"]
    end
    subgraph Server["FastAPI (uvicorn)"]
        MW["middleware<br/>request log + X-Request-ID<br/>security headers"]
        AUTH["auth: register / login<br/>rate limit, sessions"]
        ACC["access check<br/>404 not a member · 403 not owner"]
        R["routes: groups, members, invites,<br/>expenses, settlements (+confirm/reject),<br/>reports, activity, demo"]
        S["services: splits, settlement plan,<br/>balances (confirmed only), activity"]
        H["/api/health<br/>SELECT 1 + schema revision"]
    end
    DB[("SQLite<br/>users · sessions · group_access<br/>groups · members · expenses · shares<br/>settlements(status) · activity")]
    MIG["Alembic migrations<br/>0001 → 0004 at startup"]

    UI -- "JSON + HttpOnly cookie" --> MW --> AUTH
    MW --> ACC --> R --> S --> DB
    MW --> H --> DB
    MIG --> DB
```

## 6. Iterations

Full tables: [docs/level2-review.md](docs/level2-review.md). Step C (clean install, security pass): [docs/level2-step-c.md](docs/level2-step-c.md).

| Iteration | Findings | Fixed | Highlights |
|---|---|---|---|
| During the build | 4 | 4 | E2E found a missing favicon (404 on every page). History said "5 h ago" for fresh changes: SQLite drops the time zone, so UTC was read as local time. Payment rows wrapped badly. The real check froze once request logging filled an unread pipe. |
| 1 | 6 | 6 | Expired sessions were never deleted. A stale invite link at login hid the user's own trips. Two "This is me" race conditions (one silent, one a 500). A join race (500). Amounts without thousands separators. Logout left the last user's data in the page and showed "Create account". |
| 2 | 3 | 3 | Migration downgrades were untested (now a round-trip test). An owner who had not pressed "This is me" never saw confirmation requests. Confirming for an offline friend asked "Did *you* receive this money?". |
| 3 | 2 | 2 | The history endpoint loaded the whole trip just to check access (9 → 3 queries); a no-N+1 test now covers the Level 2 endpoints. A hung headless browser could crash the whole real check. |

Total: **11 issues found and fixed in the review loop**, plus 4 found and fixed while building. Each fix has a test.

## 7. How to run and test

```bash
python -m venv .venv
.venv\Scripts\activate                  # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload           # http://127.0.0.1:8000
```

Create an account, click **Load demo data (Goa 2026)**, and copy the invite link to a second browser (or a private window) to try the multi-user flow.

```bash
pip install -r requirements-dev.txt
pytest                                   # 336 tests, including 6 browser E2E tests (Edge; skipped if missing)
pytest --cov=app --cov-fail-under=95     # coverage
ruff check . && ruff format --check .    # lint
python scripts/real_check.py             # live server on port 8100, 93 checks
```

Settings (environment variables):

| Variable | Purpose | Default |
|---|---|---|
| `SPLITSMART_DB` | database file | `splitsmart.db` |
| `SPLITSMART_SECURE_COOKIES=1` | `Secure` cookies (set behind HTTPS) | off |
| `SPLITSMART_AUTH_RATE` | login rate limit | `10/300` |
| `SPLITSMART_LOG_LEVEL` | log level | `INFO` |
| `SPLITSMART_E2E_BROWSER` | E2E browser | `msedge` |

## 8. Limitations and Level 3

Limitations:
- **No email.** There is no email verification and no password reset. Registration reveals whether an email already has an account (409).
- **In-memory rate limit**, per process. Several workers or servers would need a shared store.
- **Trust inside a trip.** Any member can add an expense. History shows who did it, but there is no approval step for expenses.
- **Membership management.** A member cannot leave a trip, the owner cannot remove someone's access, and ownership cannot be transferred.
- **A confirmed payment can only be deleted by the owner** and then recorded again; there is no "undo confirm".
- **SQLite** is fine for one server and small groups, not for heavy concurrent writes.
- **CI** has not run on GitHub yet: pushing was not allowed.
- **Cookies are not `Secure` by default**, because the demo runs on plain http.

Level 3 candidates:
1. Email verification, password reset and invite-by-email (needs a mail service).
2. Leave trip, remove access, transfer ownership.
3. Optional expense approval, or a dispute flow on expenses like the one payments now have.
4. Notifications ("Ben says he paid you") by email or web push.
5. PostgreSQL and a shared rate-limit store, then Docker and a hosted deployment with HTTPS.
6. Multi-currency trips with exchange rates.
7. Receipt photos.
8. Offline-capable PWA for trips with poor network.

## 9. Time per step

Measured from the commit times (the first time is the last Level 1 commit). Between Level 1 and the start of Level 2 the user asked questions about the app, so Step A's span includes that conversation.

| Step | Committed | Time |
|---|---|---|
| Level 1 finished | 14:11 | – |
| A – roadmap (18 candidates, 8 chosen, design notes) | 15:25 | includes the Q&A gap |
| Upgrade 1 – migrations | 15:27 | ~2 min after A (built together with the roadmap work) |
| Upgrade 2 – accounts + access | 15:37 | 10 min |
| Upgrade 3 – payment confirmation | 15:41 | 4 min |
| Upgrade 4 – activity history | 15:44 | 3 min |
| Upgrade 5 – auth hardening | 15:46 | 2 min |
| Upgrade 6 – health + request log | 15:48 | 2 min |
| Upgrade 7 – browser E2E | 15:54 | 6 min |
| Upgrade 8 – CI | 15:56 | 2 min |
| C – clean install, security, lint, coverage | 16:02 | 6 min |
| D – iteration 1 | 16:07 | 5 min |
| D – iteration 2 | 16:10 | 3 min |
| D – iteration 3 | 16:18 | 8 min |
| E – this report, README, roadmap outcome | after 16:18 | ~10 min (final commit) |

Note: these are wall-clock gaps between commits as recorded by git. The work of upgrade 2 started before a context break in the session, so its real effort was longer than the gap shows.
