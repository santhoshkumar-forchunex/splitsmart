# Development guide

## Set up

Requirements: Python 3.12. Microsoft Edge (or Chrome) is optional, for the browser tests.

```bash
python -m venv .venv
.venv\Scripts\activate                # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt   # app + pytest, coverage, ruff, playwright
uvicorn app.main:app --reload         # http://127.0.0.1:8000
```

`requirements.txt` holds only what the app needs to run. `requirements-dev.txt` adds the tools.

## Settings

All settings are environment variables, read in [app/config.py](../app/config.py).

| Variable | Default | Purpose |
|---|---|---|
| `SPLITSMART_DB` | `splitsmart.db` in the project folder | SQLite file |
| `SPLITSMART_SECURE_COOKIES` | off | `1` sends the session cookie only over HTTPS |
| `SPLITSMART_AUTH_RATE` | `10/300` | login/register attempts per window (seconds), per client address |
| `SPLITSMART_LOG_LEVEL` | `INFO` | level of the request log |
| `SPLITSMART_SKIP_MIGRATIONS` | off | tests only: build the schema with `create_all` |
| `SPLITSMART_FAST_HASH` | off | tests only: cheaper scrypt |

## Project layout

```
app/
  main.py            app factory: middleware, routers, /api/health, static files
  config.py          settings from environment variables
  core/              database, migrations, security, auth, ratelimit, middleware
  models.py          SQLAlchemy tables
  schemas.py         Pydantic request/response models
  routes/            auth, groups, expenses, settlements, reports, activity, demo; common.py = access check
  services/          splits, settlement, balances, money, activity, demo (no HTTP code)
migrations/          Alembic env and revisions 0001–0004
static/              index.html, app.js, styles.css, favicon.svg
tests/
  conftest.py        in-memory database, logged-in clients (client, other_client, anon), a sample trip
  unit/              splitting and settle-up logic (incl. random cases against brute force)
  api/               every endpoint through TestClient: trips, auth, access, payments, activity,
                     security headers and rate limit, health and logging
  db/                migrations: fresh, old database with data, downgrade/upgrade round trip
  project/           frontend ↔ API contract (ids, form fields, paths), CI workflow consistency
  e2e/               Playwright flows in a real browser with two users
scripts/real_check.py  live check against a real server
docs/                these documents and screenshots
.github/workflows/ci.yml
```

## Tests

```bash
pytest                                  # everything (336 tests)
pytest -m "not e2e"                     # skip the browser tests (faster)
pytest tests/unit                       # one group
pytest --cov=app --cov-fail-under=95    # coverage (currently 99 %)
ruff check . && ruff format --check .   # lint and formatting
```

- **API tests** use an in-memory database per test and logged-in clients from
  `tests/conftest.py`. `make_client("ann@example.com")` creates another user.
- **Browser tests** (`tests/e2e`) start their own server on port **8100** with a throw-away
  database, and drive the installed Edge (`SPLITSMART_E2E_BROWSER=msedge`, the default). They are
  skipped if Playwright, the browser or the port is unavailable. Use `chromium` with
  `python -m playwright install chromium` on machines without Edge. Each flow fails on any script
  error, CSP violation or unexpected failed request.
- `SPLITSMART_E2E_SCREENSHOTS=1 pytest tests/e2e` refreshes the images in `docs/screenshots/`.

## Live check

```bash
python scripts/real_check.py
```

It starts uvicorn on port 8100 (`REALCHECK_PORT`) with a throw-away `realcheck.db`. It then checks:
- the demo trip against a hand calculation (balances, the 4-payment plan, sum exactly 0);
- the multi-user flows over HTTP: two accounts, invite, join, "This is me", pending → reject →
  confirm, permissions;
- the history, security headers and the login rate limit;
- that the logged-out page renders in headless Edge/Chrome.

It stops the server and deletes the database. The output is kept in
[real_check_output.txt](real_check_output.txt), and the server log in `realcheck_server.log` (git-ignored).

## Continuous integration

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs on every push and pull request, on
Ubuntu with Python 3.12: ruff, pytest with the 95 % coverage gate (browser tests with
Playwright's Chromium), and the live check. It needs no secrets, and the token is read-only.
`tests/project/test_ci_workflow.py` keeps the workflow in step with the repository.

## Changing the database

1. Change `app/models.py`.
2. Create a revision:
   ```bash
   alembic revision --autogenerate -m "short description"
   ```
   Rename the file to `000N_short_description.py`. SQLite needs batch mode, already on in
   `migrations/env.py`; pass `table_kwargs={"sqlite_autoincrement": True}` when a table is rebuilt.
3. Write the `downgrade()` too, and run `pytest tests/db`. The tests fail if the migrated schema
   differs from the models, or if a downgrade/upgrade round trip loses data.

The app upgrades the database at startup, so there is no separate deploy step.

## Conventions

- Money is always integer cents; format only at the edges (`services/money.py`, `fmt()` in `app.js`).
- Routes stay thin: validation in `schemas.py`, access in `routes/common.py`, logic in `services/`.
- Every change to a trip records one activity line (`services/activity.record`) in the same transaction.
- Errors use the status codes in [API.md](API.md#errors), with a sentence a user can act on.
- New behaviour comes with a test. A bug fix comes with a test that fails without the fix.
- Record each non-obvious choice in [DECISIONS.md](DECISIONS.md).
