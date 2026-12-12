# Development history

SplitSmart was built in 14 phases on 2026-12-12, each committed to `main` (nothing was pushed).
Phases 1–8 built the splitter. Phases 9–12 made it shareable and production-ready. Phases 13–14
documented it and gave it its final structure. Every choice is recorded in [DECISIONS.md](DECISIONS.md).
The project was built autonomously in YOLO mode from two short instruction files; those, with the
agent's original plan and reports, are kept unedited in [origin/](origin/README.md).

## At a glance

| After phase | Tests | Coverage | Live check | What a user could do |
|---|---:|---:|---:|---|
| 4 – tests | 250 | 99 % | – | split expenses three ways, see balances, settle up |
| 8 – first review loop | 259 | 99 % | 65 | the same, hardened (CSV injection, races, N+1) |
| 10 – upgrades | 327 | 99 % | 93 | log in, share trips by invite, confirm payments, see history |
| 12 – second review loop | 336 | 99 % | 93 | the same, hardened (sessions, races, owner confirmations) |
| 14 – restructure | 336 | 99 % | 93 | unchanged; one structured project |

## Phase 1 – Research and plan

The goal was a web app where friends record shared trip expenses and the app works out who
pays whom with the fewest payments. The plan fixed four things:
- **Data model**: integer cents, percentages in basis points.
- **API**: 15 endpoints.
- **One-page UI**.
- **Settle-up algorithm**: greedy, plus an exact zero-sum-subgroup search for up to 8
  people, with a worked example where greedy needs 4 payments and the exact search 3.

The stack: Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, SQLite, and a vanilla-JS frontend
with no build step.

## Phase 2 – Backend

- Models: groups, members, expenses, expense shares, settlements.
- Pydantic schemas with readable 422 messages.
- Services: splits (equal / exact / percent, all in cents), settle-up (greedy + exact), balances
  and summary, money helpers, and the "Goa 2026" demo (5 friends, 12 expenses).
- Routers: groups, expenses, settlements, reports (balances, settle-up, summary, CSV), demo.

## Phase 3 – Frontend

`static/index.html`, `app.js` and `styles.css`:
- sidebar of trips;
- members, the expense form (with a live split indicator) and the expense table;
- green/red balances;
- the settle-up plan with one-click "Mark paid";
- the summary with a canvas bar chart and tooltips;
- CSV downloads and an error banner.

The page was checked in headless Edge.

## Phase 4 – Tests

- **Settlement unit tests**: everyone even, one payer for all, 100/3 rounding, circular debts,
  8 members, a case where greedy is not minimal, and 150 random cases checked against brute force.
- **Split unit tests**.
- **API tests** for every endpoint, with valid and invalid input.

## Phase 5 – Live check

`scripts/real_check.py` starts a real server, loads the demo, and calls every endpoint over
HTTP. It compares the balances and the 4-payment plan with a hand calculation (written out in
[ARCHITECTURE.md](ARCHITECTURE.md#settle-up-worked-example)), checks that the balances sum to exactly 0, and
stops the server.

## Phase 6 – First report

A report covering features, architecture, the algorithm, test results, decisions, limitations and timing.
It was merged into these documents in phase 14.

## Phases 7–8 – Review and fix (3 rounds)

| Round | Found | Fixed |
|---|---|---|
| 1 | CSV formula injection. Zero split amounts were accepted. A misleading settle-up note for more than 8 people. A duplicate-member race gave 500. No frontend ↔ API check. Circular debts were not tested end to end. A redundant validator. | All, each with a test. `tests/project/test_frontend_contract.py` was born here. |
| 2 | The UI split indicator accepted 0 amounts that the API refuses. Lint debt (B008, B905, UP017, long lines) with no lint config. The live check did not cover the frontend. | The indicator now explains the rule. Ruff config, `Annotated` dependencies. A headless-browser render check in the live check. |
| 3 | N+1 queries: 16 queries per read on the demo, growing with every expense. | `lazy="selectin"`: 5 queries whatever the size. A query-count test that fails without the fix. A clean-install check passed. |

## Phase 9 – Roadmap

Presenting the app raised the real questions:
- How do friends see the trip?
- Who may mark a debt as paid?
- What if someone says they paid but the money never arrived?

18 candidate upgrades were scored for value, effort and risk across four angles: users,
security, reliability and developer quality. 8 were chosen, in dependency order:
1. migrations;
2. accounts and per-trip access;
3. payment confirmation;
4. activity history;
5. auth hardening;
6. health and request logging;
7. browser end-to-end tests;
8. CI.

Cut: Docker (the engine was not running), multi-currency, receipts and offline mode (each too big
to fit next to the multi-user work), and reminders (they need a paid messaging service).
The remaining ideas are in [ROADMAP.md](ROADMAP.md).

## Phase 10 – Multi-user and operations

Each step went through the same cycle: design note, code, tests, the full suite, the live check
on port 8100, then a commit.

| Step | What was built | Tests added |
|---|---|---|
| 10.1 Migrations | Alembic, run at startup. Older databases are stamped `0001` and upgraded with their data. The user's demo database was backed up, then migrated. | migrated schema = models; old database keeps its data |
| 10.2 Accounts and access | scrypt passwords, hashed session tokens, an HttpOnly SameSite cookie or Bearer header. A trip you have not joined gives 404, an owner-only action 403. Invite codes, "This is me", expense edit rights. | 26 |
| 10.3 Payment confirmation | pending / confirmed / rejected. The receiver confirms; the owner confirms for friends without an account. Only confirmed payments count. The "You" card. | 8 |
| 10.4 Activity history | One plain-sentence line per change, in the same transaction. The History panel. | 6 |
| 10.5 Auth hardening | Login rate limit (429 + Retry-After), strict CSP and security headers, `no-store` on the API. | 11 |
| 10.6 Health and logging | Readiness check (database + schema revision, 503 when not ready). One log line per request with `X-Request-ID`. | 7 |
| 10.7 Browser E2E | Playwright with the installed Edge, two users, failing on any script error, CSP violation or unexpected failed request. It found a missing favicon and a time-zone bug (history said "5 h ago" for fresh changes). | 4 (later 6) |
| 10.8 CI | GitHub Actions: lint, tests with a 95 % coverage gate, E2E, live check. | 3 |

## Phase 11 – Verification

- **Clean install**: a fresh clone in a new venv with only `requirements.txt` ran and
  migrated a new database. With the dev requirements added: 327 tests passed, coverage
  99.33 %, live check 93/93.
- **Security pass**: bandit found nothing in `app/`, and pip-audit found no known vulnerabilities.
  SQL injection, XSS, CSRF, sessions, logging and access control were reviewed by hand.
  See [SECURITY.md](SECURITY.md).

## Phase 12 – Review and fix (3 rounds)

| Round | Found | Fixed |
|---|---|---|
| 1 | Expired sessions were never deleted. A stale invite link at login hid the user's own trips. "This is me" races (a silent overwrite, and a 500). A join race (500). Amounts without thousands separators. Logout left the last user's data in the page and showed "Create account". | Session clean-up at login. Race-safe conditional update (409, not 500). The join error is shown and the user's trips still load. `fmt()` everywhere. Logout reloads the page. |
| 2 | Migration downgrades were never tested. An owner who had not said "This is me" never saw confirmation requests. Confirming for an offline friend asked "Did *you* receive this money?". | A downgrade/upgrade round-trip test. The "You" card always lists confirmations, worded "As trip owner, confirm for friends without an account". |
| 3 | The history endpoint loaded the whole trip just to check access (9 queries). A hung headless browser could crash the whole live check. | A light access check (3 queries) and a no-N+1 test for the new endpoints. The browser step retries, then skips. |

## Phase 13 – Documentation

A phase report and an updated README. Both were merged into these documents in phase 14.

## Phase 14 – Project structure

The project is now one structured whole instead of separate build reports:
- `README.md` plus `docs/` (architecture, API, development, security, decisions, roadmap, this history);
- settings in `app/config.py` and infrastructure in `app/core/`;
- tests grouped into `unit`, `api`, `db`, `project` and `e2e`;
- tool config in `pyproject.toml`;
- descriptive migration file names;
- leftover planning files, old screenshots and caches removed.

Behaviour is unchanged: the same 336 tests pass and the live check passes 93/93.

## Time per phase

Wall-clock time from the session clock and commit times.

| Phase | Time |
|---|---|
| 1 Plan | ~1 min |
| 2 Backend | ~4 min |
| 3 Frontend | ~3 min |
| 4 Tests | ~3 min |
| 5 Live check | ~2 min |
| 6 Report | ~2 min |
| 7–8 Review rounds 1–3 | ~10 min |
| 9 Roadmap | committed 15:25 (after a Q&A break) |
| 10 Upgrades 1–8 | 15:25 → 15:56 (~31 min) |
| 11 Verification | ~6 min |
| 12 Review rounds 1–3 | ~16 min |
| 13 Documentation | ~10 min |
| 14 Restructure | see the last commit |
