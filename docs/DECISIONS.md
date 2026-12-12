# Decisions and assumptions

Every choice made while building SplitSmart, numbered in the order it was made. The phase in
each heading refers to [HISTORY.md](HISTORY.md). Later entries can replace earlier ones; this is marked.

## Splitting, balances and settle-up (phases 1–8)

1. **Money as integer cents** everywhere in the database and services; the API accepts
   amounts as decimal strings or numbers (max 2 decimals) and returns both `*_cents`
   (integer) and a formatted string (e.g. `"250.00"`) for display.
2. **Percentages as basis points** (33.33% = 3333) so they are integers as well;
   percentages may have at most 2 decimals.
3. **Rounding of equal splits**: leftover cents go 1 each to the first participants
   ordered by member id (deterministic). 100.00/3 = 33.34 + 33.33 + 33.33.
4. **Exact-split tolerance**: the shares may differ from the total by at most 0.01; the
   difference is absorbed by the largest share so stored shares always sum exactly to the
   total (balances then sum to exactly 0).
5. **Percent splits**: total must be 100 within ±0.01; cents are allocated by the
   largest-remainder method, ties broken by member id.
6. **Removing a member** who is referenced by any expense (as payer or participant) or
   settlement is refused with **409 Conflict** and a clear message; delete or edit those
   records first. This keeps history consistent.
7. **Duplicate member names** within one group are refused with 409 (names are compared
   case-insensitively after trimming).
8. **Exact settle-up search** runs when the number of members with a non-zero balance is
   ≤ 8 (this covers every group of up to 8 members, as requested). Otherwise greedy only.
   On a tie the greedy plan is returned.
9. **Settlements** move money from debtor to creditor: `from` balance goes up, `to`
   balance goes down. Overpaying is allowed (balances just flip sign); payer and receiver
   must differ.
10. **Demo data**: "Load demo data" deletes any previous demo group (flag `is_demo`) and
    creates a fresh "Goa 2026" group in INR, so clicking twice never duplicates it. User
    groups with the same name are never touched.
11. **Currency** is a free 3-letter code (upper-cased), used for display only; no conversion.
12. **Cost per person** = total expenses / number of members (integer division, rounded
    half-up to the cent for display). **Biggest spender** = member who paid the most;
    ties broken alphabetically.
13. **Database** file is `splitsmart.db` in the project folder, overridable with the
    `SPLITSMART_DB` environment variable (tests use an in-memory database).
14. ~~**Tables are created on startup** with `Base.metadata.create_all`.~~ Replaced by 24
    (Alembic migrations) in phase 10.
15. **Test dependencies** live in `requirements-dev.txt` (which includes
    `requirements.txt`), so the app itself installs with the one required command.
16. **Git identity**: no global git identity was configured on this machine, so a
    repo-local identity "SplitSmart Dev <splitsmart@localhost>" is used for the commits.
17. **Expense edit** is a full replacement (`PUT`) of the expense and its shares.
18. **Dates**: an expense/settlement date defaults to today if omitted; dates are plain
    calendar dates (no time zone).
19. **Split amounts must be > 0** (phase 7, review round 1): an exact amount of 0.00 or a 0 %
    share is refused with 422; a member who owes nothing is left out of the split. (Equal
    splits of tiny amounts can still give someone a 0.00 share through cent rounding.)
20. **CSV exports neutralise formulas**: user text that starts with `=`, `+`, `-`, `@`, tab
    or carriage return gets a leading `'` so spreadsheets do not run it. Numbers are unchanged.
21. **Duplicate-name races** (two requests adding the same member at once) return 409, not 500.

## Sharing, payments and operations (phases 9–12)

22. **Roadmap choice**: 8 upgrades chosen from 18 candidates (see HISTORY.md, phase 9): migrations,
    accounts + per-group access, payment confirmation + "my view", activity history, auth
    hardening, health/request logging, browser E2E tests, CI. Docker was cut because the Docker
    engine is not running and starting it would change things outside this folder.
23. **Backup first**: the user's demo database was copied to `splitsmart-backup-before-level2.db` (a local, git-ignored file)
    before any schema change (the running demo server on port 8000 migrates it on reload).

24. **Migrations** (phase 10.1): Alembic in `migrations/` (not `alembic/`, which would shadow the
    package). A database made before migrations existed (no `alembic_version`) is stamped `0001` and upgraded; tests
    build the schema with `create_all` and a test asserts migrations produce the same schema.
25. **Passwords** are hashed with scrypt from the standard library (no extra package); a dummy
    hash is checked for unknown emails so login time does not reveal which emails exist.
26. **Sessions** are random 32-byte tokens; only their SHA-256 is stored. 30-day expiry. HttpOnly
    SameSite=Strict cookie (the `Secure` flag is opt-in with `SPLITSMART_SECURE_COOKIES=1`,
    because the local demo runs on plain http).
27. **Access errors**: a trip you cannot see answers 404 (no existence leak); an action you are not
    allowed to do on a trip you can see answers 403.
28. **Invite codes**: 10 characters from an alphabet without look-alikes (0/O, 1/I/L); the join
    endpoint ignores case, spaces and dashes. The owner can regenerate the code to revoke it.
29. **Legacy data**: the first registered account becomes the owner of trips created before
    accounts existed, so trips made before accounts existed stay reachable.
30. **Query cap** in the N+1 test raised from 6 to 8: auth adds a session lookup and an access
    lookup per request; the count is still constant in the number of expenses.
31. **Payment confirmation** (phase 10.3): the receiver confirms. A receiver without an account is
    represented by the trip owner. A payment recorded by someone who may confirm it is confirmed at
    once (no pointless second click). Only confirmed payments change balances, the plan and the CSVs.
32. **Old payments** (recorded before phase 10.3) are migrated as `confirmed`: they were already
    counted, and turning them into "pending" would silently reopen settled trips.
33. **Deleting payments**: the owner may delete any; the recorder may delete their own while it is
    pending or rejected (so a mistaken claim can be withdrawn), not after the receiver confirmed it.
34. **A decision is final**: confirming or rejecting a payment that is not pending answers 409. To
    correct a confirmed payment the owner deletes it and it is recorded again.
35. **Activity history** (phase 10.4) is written in the same transaction as the change, so a failed
    request leaves no history line. Summaries are plain sentences built on the server (the UI just
    shows them) and keep a copy of the user's name. A trip's history is deleted with the trip.
36. **History size**: the API returns the newest 100 by default (max 500); the UI shows the last 50
    in a collapsed "History" panel so it does not push the main content down.
37. **real_check output is UTF-8** so names and the "→" arrow print the same on every Windows console.
38. **Login rate limit** (phase 10.5): 10 login/register attempts per 5 minutes per client address,
    counted in memory (sliding window), answering 429 with `Retry-After`. Successful attempts count
    too (simpler, and registration spam is limited the same way). Configurable with
    `SPLITSMART_AUTH_RATE` (e.g. `20/60`). `X-Forwarded-For` is not trusted, because anyone can
    send it; behind a proxy this would need the proxy's address list.
39. **Security headers** on every response: strict CSP (`'self'` only, no inline code; the page
    already had none), `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
    `Cross-Origin-Opener-Policy`, `Permissions-Policy`. `/docs` and `/redoc` keep working because the
    CSP is not sent there (they load Swagger/ReDoc from a CDN and show no user data).
40. **API responses are `Cache-Control: no-store`** (balances and account data are private);
    static files keep normal caching.
41. **Health = readiness** (phase 10.6): `/api/health` runs `SELECT 1` and compares the database's
    Alembic revision with the code's; it answers 503 if the database fails or the schema is behind,
    so an uptime check or load balancer can act on the status code. A schema without Alembic (the
    tests' `create_all`) reports `schema: null` and is accepted.
42. **Request log**: one line per request, `method path status duration request_id`, on stderr via
    the `splitsmart` logger (level from `SPLITSMART_LOG_LEVEL`). Query strings, headers, cookies and
    bodies are never logged, so no tokens or passwords reach the log. 5xx lines are WARNING.
43. **X-Request-ID**: a caller's id is reused only if it is 1–64 safe characters (no log injection);
    otherwise a new random id is made. It is returned on every response.
44. **real_check writes the server output to `realcheck_server.log`** (git-ignored): the old unread
    pipe filled up once request logging was added and froze the server mid-check.
45. **Browser E2E** (phase 10.7): Playwright drives the installed Microsoft Edge (`channel="msedge"`),
    so no browser is downloaded outside this folder. The tests start their own uvicorn on port 8100
    with a throw-away database and stop it afterwards; they skip (not fail) if Playwright, the
    browser or the port is unavailable. `SPLITSMART_E2E_BROWSER=chromium` is used in CI.
46. **E2E strictness**: every flow fails on any script error or CSP violation and on any failed
    request other than the logged-out page's own "am I logged in?" check. This found a missing
    favicon (404 on every page load), now `static/favicon.svg`.
47. **Activity times are sent with their UTC zone**: SQLite drops the zone, so the browser read
    UTC as local time and the History panel said "5 h ago" for a fresh change (seen in an E2E
    screenshot). Payment rows were reflowed (date/note on a second line, buttons grouped).
48. **CI** (phase 10.8): `.github/workflows/ci.yml` on GitHub-hosted Ubuntu with Python 3.12: ruff
    lint + format check, the whole pytest suite with coverage (fails under 95 %), browser E2E with
    Playwright's Chromium, and the real check. Read-only token, no secrets. It was not pushed or run
    on GitHub (the rules say do not push); `tests/project/test_ci_workflow.py` keeps it in step with the project and
    its YAML was parsed once with a temporary PyYAML install.

## Project structure (phase 14)

49. **One project, one set of documents.** The build briefs, the first plan and the two phase
    reports were merged into `README.md` and `docs/` (architecture, API, development, security,
    decisions, roadmap, history). The originals are in git history (commit `287b3eb` and earlier).
50. **Code layout**: settings are read from the environment in one module (`app/config.py`);
    infrastructure (database, migrations, security, auth, rate limit, middleware) lives in
    `app/core/`; features stay in `app/routes/` and the domain logic in `app/services/`.
51. **Tests by kind**: `tests/unit` (pure logic), `tests/api` (HTTP API through TestClient),
    `tests/db` (migrations), `tests/project` (frontend ↔ API contract, CI workflow),
    `tests/e2e` (real browser, marked `e2e`, so `pytest -m "not e2e"` skips it).
52. **Tool configuration in `pyproject.toml`** (pytest, coverage, ruff) instead of `pytest.ini`
    and `ruff.toml`. Dependencies stay in `requirements*.txt`, which CI and the README use.
53. **Migration file names describe the schema** (`0001_initial_schema.py`); the revision ids
    stay the same, so existing databases (`alembic_version = 0004`) are not affected.
54. **The original instructions are kept unedited in one file, `PLAN.md`** (the two
    instructions and the agent's first plan). They are the record of how the project started
    autonomously in YOLO mode, so they keep their old names and links. The current docs are in `docs/`.
55. **The demo video is recorded by a script, not by hand** (`scripts/make_demo_video.py`). Edge
    records its own tab (getDisplayMedia + MediaRecorder, MP4) while Playwright drives the real
    app, and the built-in Windows voice speaks the narration. Nothing extra to install and no online
    service. Frames go through a fixed 1920x1080 canvas, because the encoder cannot handle a size
    change. The MP4 (about 40 MB) is git-ignored and rebuilt by the script; the subtitles (.srt) are
    committed.
56. **The video is shared outside git**: the full-HD MP4 is attached to the GitHub release v2.0.0,
    and a 720p copy under 7 MB (the Drive connector's upload limit) is on Google Drive, viewable
    by anyone with the link. The repository stays small.
57. **Other languages use Meta's open MMS-TTS voices** (`facebook/mms-tts-hin/tam/guj/spa/deu`,
    CC BY-NC 4.0), because Windows here has only English voices. `scripts/make_voices.py` speaks
    the translations in `scripts/narration_translations.json` into `.voices/<lang>/` (git-ignored,
    separate `.venv-voices`). `make_demo_video.py` with `SPLITSMART_VIDEO_LANG` records one video
    per language with the same English subtitles. One file with switchable audio tracks would need
    ffmpeg, so there is one video per language. No real person's voice is imitated.
