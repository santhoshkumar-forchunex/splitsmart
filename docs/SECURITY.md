# Security

How SplitSmart protects accounts, trips and money records, how this was checked, and the risks
that are known and accepted.

## Protections

| Area | How |
|---|---|
| Passwords | scrypt (n=2¹⁴, r=8, p=1, 16-byte salt), constant-time compare, 8–128 characters. Unknown emails are checked against a dummy hash, so timing does not reveal accounts. Login errors are generic: "Invalid email or password." |
| Brute force | 10 login/register attempts per 5 minutes per client address, then 429 with `Retry-After`. `X-Forwarded-For` is not trusted. |
| Sessions | 32 random bytes; only the SHA-256 is stored. 30-day expiry; expired sessions are deleted at the next login; logout deletes the session. The cookie is HttpOnly and SameSite=Strict, and `Secure` with `SPLITSMART_SECURE_COOKIES=1`. The token is never stored in JavaScript. |
| Access control | Every trip endpoint checks the caller's access row. A trip you have not joined answers 404 (its existence is not revealed). Owner-only actions answer 403. An expense can be changed only by its creator or the owner. |
| Money integrity | A payment is confirmed only by its receiver (or by the owner for a receiver without an account), so nobody can settle their own debt alone. Every change is in the activity history with who and when. |
| SQL injection | All queries go through the SQLAlchemy ORM. The only raw SQL is two constant statements in `/api/health`. |
| XSS | The UI builds the page with `textContent` (no `innerHTML`). A strict CSP on every page: `script-src 'self'`, `style-src 'self'`, no inline code, `frame-ancestors 'none'`. |
| CSRF | SameSite=Strict cookies. The API accepts only JSON bodies; a form or `text/plain` post gets 422. |
| Headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`, `Permissions-Policy`, and `Cache-Control: no-store` on the API. The CSP is not sent on `/docs` and `/redoc`, which load Swagger/ReDoc from a CDN and show no user data. |
| Logs | Method, path, status, duration and request id only. No query strings, headers, cookies, bodies or tokens. Incoming request ids must match `[A-Za-z0-9._-]{1,64}` (no log injection). |
| CSV export | Text cells starting with `=`, `+`, `-`, `@`, tab or CR get a leading `'`, so spreadsheets do not run them as formulas. |
| Races | "This is me" is a conditional update. Unique constraints on access rows and member links. Conflicting requests answer 409, never 500. |

## How it was checked

- **Static analysis** (`bandit -r app scripts`): no findings in `app/`. The 7 findings in
  `scripts/real_check.py` are expected: starting uvicorn, fetching a fixed localhost URL, test passwords.
- **Dependencies** (`pip-audit` on both requirement files): no known vulnerabilities.
- **Tests**: `tests/api/test_access.py` (404/403 rules, races), `test_auth.py` (sessions, hashing),
  `test_payments.py` (who may confirm), `test_security.py` (headers, rate limit),
  `test_health_and_logging.py` (no secrets in logs). The browser tests fail on any CSP violation.
- **Manual review**: content types, token storage, raw SQL, `innerHTML` use.
- **Clean install** from a fresh clone, with only `requirements.txt`.

Run the scanners again after dependency changes:

```bash
pip install bandit pip-audit
bandit -q -r app
pip-audit -r requirements.txt -r requirements-dev.txt
```

## Known and accepted risks

- **Account enumeration at registration**: registering a known email answers 409. Hiding this
  needs email verification (see [ROADMAP.md](ROADMAP.md)).
- **In-memory rate limit**: it is per process. Several workers or servers need a shared store.
- **Trust inside a trip**: any member can add an expense. History shows who did it, but there is
  no approval step for expenses (payments have one).
- **Cookies are not `Secure` by default**, because the local demo runs on plain http. Set
  `SPLITSMART_SECURE_COOKIES=1` behind HTTPS.
- **No password reset or change** yet.

## Reporting a problem

Note the `X-Request-ID` from the failing response; the server log has the same id. Report it to
the maintainers privately rather than in a public issue.
