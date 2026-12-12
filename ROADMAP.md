# SplitSmart – Level 2 Roadmap

## Where Level 1 stands

A correct, well-tested **single-user** calculator: groups, three split types, minimum-payment
settle-up, CSV export, demo data, 259 tests. It runs on one machine and has no notion of *who*
is using it. A product like Splitwise is used by a whole group, so the biggest gaps are:

- **Users/features:** nobody can log in, friends cannot join a trip, anybody can mark any debt as
  paid, and nobody sees "what do *I* owe".
- **Security:** no authentication, no authorisation, no rate limiting, no security headers.
- **Reliability/operations:** schema changes need a migration path (the user already has a demo
  database with data); there is no health check that verifies the database and no request logging.
- **Developer quality:** no CI pipeline, and no automated browser test of the real UI.

## Candidate upgrades

Value 1–10 (impact for a real group of friends, weighted by how much it closes the gap above).

| # | Upgrade | Angle | What it is | Why it matters | Effort | Risk | Value |
|---|---------|-------|------------|----------------|:-----:|------|:----:|
| 1 | **Accounts and per-group access** | Users + Security | Register/login, sessions, only members of a trip can see it, owner role, invite code/link, "this member is me" | Without it the app cannot be shared at all | L | M (touches every endpoint and every test) | 10 |
| 2 | **Two-sided payment confirmation + "my view"** | Users | "I paid" stays *pending* until the receiver confirms or rejects; each person sees their own payments | Stops mistaken or false "paid" claims; answers "how much do I owe?" | M | L | 9 |
| 3 | **Activity history (audit log)** | Users + Security | Who added, edited, deleted, joined, confirmed, and when | Trust between friends; settles disputes | M | L | 8 |
| 4 | **Auth hardening** | Security | Rate limit on login/register, scrypt password hashing, HttpOnly SameSite cookies, security headers (CSP, frame, nosniff) | Basic protection the moment the app is reachable by others | S | L | 8 |
| 5 | **Database migrations (Alembic)** | Reliability | Versioned schema, auto-upgrade on startup, baseline for existing Level 1 databases | Upgrades must not break the user's existing data | M | M | 9 |
| 6 | **Health/readiness + request logging** | Operations | `/api/health` checks the DB and schema revision; each request logged with an `X-Request-ID` | Monitoring and debugging in production | S | L | 6 |
| 7 | **Browser end-to-end tests (Playwright)** | Dev quality | Real browser drives register → demo → add expense → pay → confirm | The UI is the product; Level 1 only had static checks | M | M (needs a browser) | 8 |
| 8 | **CI workflow** | Dev quality | GitHub Actions: lint, tests, coverage gate ≥ 95 %, real check | Every change verified automatically | S | L | 7 |
| 9 | Docker + docker-compose | Operations | Container image and compose file | One-command deployment | S | M | 6 |
| 10 | Multi-currency with stored rates | Users | Expenses in other currencies converted to the trip currency | Common on international trips | L | M | 6 |
| 11 | Receipt/image upload | Users | Attach a photo to an expense | Proof of spending | L | H (file upload security, storage) | 5 |
| 12 | Backup / JSON export-import | Reliability | Full trip export and restore | Data portability | M | L | 5 |
| 13 | Recurring expenses | Users | Repeat rent/subscriptions | Flat-sharing use case, less for trips | M | L | 4 |
| 14 | Simplify-debts toggle | Users | Show raw pairwise debts vs simplified | The app already always minimises; low extra value | S | L | 4 |
| 15 | Email/WhatsApp reminders | Users | Notify people who owe money | Needs SMTP/API keys (forbidden here) | M | H | 5 |
| 16 | OpenAPI examples | Dev quality | Example bodies in the API docs | Nicer docs | S | L | 3 |
| 17 | Load test | Operations | Measure throughput | Trip-sized data; low urgency | S | L | 4 |
| 18 | Offline / PWA | Users | Works without network | Nice on trips, big effort | L | M | 4 |

## The choice: 8 upgrades (about 90 minutes)

| Order | Upgrade | Angle |
|:-:|---|---|
| 1 | #5 Database migrations | Reliability (must come first: every later upgrade changes the schema, and the user's demo DB on port 8000 must keep working) |
| 2 | #1 Accounts and per-group access | Users + Security |
| 3 | #2 Payment confirmation + my view | Users |
| 4 | #3 Activity history | Users |
| 5 | #4 Auth hardening | Security |
| 6 | #6 Health/readiness + request logging | Operations |
| 7 | #7 Browser E2E tests | Dev quality |
| 8 | #8 CI workflow | Dev quality |

**Why these:** #1–#3 turn the calculator into something a group can actually share. They answer
exactly the questions raised when presenting Level 1 ("how do friends see it?", "what if someone
says they paid but didn't?"). #4 is the minimum security once other people can reach the app.
#5 protects existing data, #6 makes it operable, and #7–#8 keep it from regressing. Every angle
is covered at least once.

**Cut, and why:**
- **#9 Docker:** Docker Desktop is installed but its engine is not running, and starting it would
  change the machine outside this folder. Docker files that were never built would be an
  unverified deliverable. Level 3.
- **#10 multi-currency, #11 receipts, #18 PWA:** each is L-sized on its own and would crowd out
  the multi-user work. #11 also adds file-upload risk.
- **#15 reminders:** needs an email/messaging service and secrets (not allowed).
- **#12, #13, #14, #16, #17:** lower value for a trip app right now.

## Design notes

### 1. Database migrations (#5)
- Alembic (free pip package) in `alembic/`, with `render_as_batch=True` so SQLite can alter tables.
- Revision `0001_level1` = the Level 1 schema exactly. Revision `0002_multiuser` = everything Level 2 adds.
- Startup (`app/migrations.py`): if the DB already has the Level 1 tables but no `alembic_version`,
  stamp it as `0001`, then `upgrade head`. Existing data is kept and new columns get safe defaults
  (old settlements become `confirmed`; groups get a fresh invite code).
- Tests keep `create_all` for speed (`SPLITSMART_SKIP_MIGRATIONS=1`). A dedicated test builds a
  Level 1 database with data, migrates it, checks the data survived, and asserts with Alembic's
  `compare_metadata` that the migrated schema equals the models exactly.
- Before touching anything, the user's `splitsmart.db` was copied to `splitsmart-backup-before-level2.db`.

### 2. Accounts and per-group access (#1)
- Tables: `users` (email unique, name, scrypt hash), `sessions` (SHA-256 of the token, expiry
  30 days), `group_access` (group, user, role `owner`|`member`). New columns: `groups.invite_code`,
  `members.user_id` (who this member is), `expenses.created_by_user_id`.
- `POST /api/auth/register|login|logout`, `GET /api/auth/me`. The token is set as an HttpOnly
  SameSite=Strict cookie (so CSV download links keep working) and is also returned for API
  clients (`Authorization: Bearer`).
- Every `/api/groups/...` and `/api/demo` endpoint requires login. A trip the user has no access to
  answers **404** (does not reveal that it exists). Owner-only: delete trip, remove member,
  regenerate invite code. Edit/delete an expense: its creator or an owner.
- Joining: `POST /api/groups/join {code}`; the UI link is `/#join=CODE`. Then "This is me" on a
  member chip (`POST /members/{id}/claim`), or the user is added as a new member.
- Legacy trips (from Level 1, no owner): the **first account registered** becomes their owner.
- Demo: owned by the current user, who is linked to "Diya" (the organiser); reloading replaces
  only that user's demo trip.

### 3. Payment confirmation + my view (#2)
- `settlements.status` = `pending` | `confirmed` | `rejected`, plus `created_by_user_id`,
  `decided_by_user_id`, `decided_at`.
- **Who may confirm a payment:** the user linked to the receiving member; if the receiver has no
  account, the trip owner (acting for offline friends).
- Recording a payment: confirmed at once if the recorder may confirm it, otherwise pending.
  `POST /settlements/{id}/confirm` and `/reject` (pending only). Delete: the recorder while it is
  pending, or an owner.
- **Only confirmed payments change balances.** The settle-up plan ignores pending ones, and the UI
  shows them as "awaiting confirmation".
- "My view": the API reports `me` (the member linked to the current user). The UI shows a card:
  "You owe … / You get back …", your own plan lines, and the confirmations waiting for you.

### 4. Activity history (#3)
- `activity` table (group, user, action, summary, time). It is written by every change: trip
  created, member added/removed/claimed, user joined, invite regenerated, expense
  added/edited/deleted, payment recorded/confirmed/rejected/deleted.
- `GET /api/groups/{id}/activity` (newest first, last 100). UI panel.

### 5. Auth hardening (#4)
- Passwords: `hashlib.scrypt` (n=2^14, r=8, p=1, 16-byte salt), constant-time compare, a dummy
  hash for unknown e-mails (no timing leak); minimum 8 characters; generic "Invalid email or password".
- Rate limit: 10 login/register attempts per 5 minutes per client IP → 429 with `Retry-After`.
- Headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, and a strict CSP (`default-src 'self'`) on the app (not on `/docs`,
  which loads Swagger from a CDN). `Secure` cookies when `SPLITSMART_SECURE_COOKIES=1`.
- CSRF: SameSite=Strict cookies, and JSON-only bodies.

### 6. Health/readiness + request logging (#6)
- `/api/health` runs `SELECT 1` and reports the schema revision; it answers 503 if the DB fails.
- Middleware logs `method path status duration request_id` and returns `X-Request-ID`.

### 7. Browser E2E tests (#7)
- Playwright (free pip package) driving the installed **Microsoft Edge** (`channel="msedge"`, no
  browser download needed). It starts uvicorn on **port 8100** with a throw-away DB.
- Flows: register → load demo → see my view → add expense → record a payment as another user →
  the receiver confirms → balances change; join by invite link. Skipped automatically if no browser.

### 8. CI workflow (#8)
- `.github/workflows/ci.yml`: Python 3.12, install dev requirements, `ruff check`,
  `ruff format --check`, `pytest --cov=app --cov-fail-under=95`, `scripts/real_check.py`,
  Playwright E2E with Chromium.

## Outcome (after Level 2)

All 8 chosen upgrades were delivered as designed; none was cut. Changes to the design notes made during the build:
- Upgrade 4: the History panel is collapsed by default and shows the last 50 entries; the API defaults to 100 (max 500).
- Upgrade 5: added `Cross-Origin-Opener-Policy`, `Permissions-Policy` and `Cache-Control: no-store` on the API.
- Upgrade 7: the E2E tests also fail on unexpected failed requests. This found a missing favicon and a time-zone bug in the history.
- Self-review added: session cleanup, race-safe "This is me" and join, and a lighter access check for the history.

Details: [REPORT-LEVEL2.md](REPORT-LEVEL2.md).
