# Level 2 – Step C: clean install, security pass, lint, coverage

Date: 2026-12-12. All commands ran inside this folder.

## Clean install

1. `git clone . _clean` (a fresh copy of the committed code, inside the project folder).
2. New venv, `pip install -r requirements.txt` **only** (19 packages; pytest is not installed).
3. `uvicorn app.main:app --port 8100` with a new database:
   - `/api/health` → `{"status":"ok","database":"ok","schema":"0004","expected_schema":"0004"}`. The migrations built the schema from nothing.
   - register → 201, load demo → 201, `/` → 200.
   - Server stopped (only the port-8100 process; the user's port-8000 demo was not touched).
4. Same venv plus `requirements-dev.txt`:
   - `ruff check` clean, `ruff format --check` clean (55 files).
   - `pytest --cov=app --cov-fail-under=95` → **327 passed**, coverage **99.33 %**, including the 4 browser E2E tests in Edge.
   - `scripts/real_check.py` → **93/93** checks passed.
5. `_clean` deleted afterwards.

## Security pass

| Check | Result |
|---|---|
| `bandit -r app scripts` (static analysis) | 0 findings in `app/`. 7 low/medium in `scripts/real_check.py`, all expected: subprocess to start uvicorn, `urlopen` to a fixed localhost URL, and the test passwords. |
| `pip-audit` on both requirement files | No known vulnerabilities. |
| SQL injection | All queries go through the SQLAlchemy ORM. The only raw SQL is two constant strings in `/api/health`. |
| XSS | The UI builds DOM nodes with `textContent` (`el()` helper); there is no `innerHTML`. A strict CSP (`script-src 'self'`, no inline code) is on every page. |
| CSRF | The session cookie is `SameSite=Strict` and `HttpOnly`. The API accepts only JSON bodies: a `text/plain` or form post gets 422, so a cross-site form cannot call it. |
| Session theft | The token is never stored in JS (no localStorage). The database keeps only its SHA-256 hash. Expiry is 30 days. Logout deletes the session. |
| Passwords | scrypt (n=2^14, r=8, p=1, 16-byte salt). Constant-time compare. A dummy hash for unknown emails, so timing does not reveal accounts. Login errors are generic. Attempts are rate-limited (10 per 5 min per address → 429). |
| Access control | Every trip endpoint checks membership: a trip you cannot see gives 404, an owner-only action gives 403. Covered by `tests/test_auth.py` and `tests/test_payments.py`. |
| Money integrity | Only the receiver (or the owner for offline friends) can confirm a payment. A payer cannot settle their own debt alone. Every change is in the activity history. |
| Logs | Request lines carry only method, path, status, duration and id. No query strings, bodies, cookies or tokens. Incoming request ids are checked against a safe pattern. |
| CSV injection | Text cells starting with `= + - @`, tab or CR are prefixed with `'` (from Level 1). |
| Headers | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, COOP, Permissions-Policy, `Cache-Control: no-store` on the API. |

Accepted risks (listed as limitations in REPORT-LEVEL2.md):
- Registration answers 409 for a known email, so someone can check whether an email has an account. Hiding this needs email verification.
- The rate limit is in memory, per process.
- Any trip member can add an expense. The history shows who did it, but there is no approval step.
- `Secure` cookies are opt-in, because the local demo runs on plain http.

Note: `pip-audit` made and removed a short-lived venv in the system temp folder. It and `bandit` were uninstalled from `.venv` afterwards. pip uses its normal user cache for downloads.

## Lint and coverage

- `ruff check .` and `ruff format --check .` are clean.
- Coverage is 99.33 %. The 9 lines not covered are the production `get_db` generator (tests override it), the migration call in the startup hook (tests skip migrations, and `test_migrations.py` covers the function itself), the logging set-up guard, and the race branch for a duplicate email during registration.
