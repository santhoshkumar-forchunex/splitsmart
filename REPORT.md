# SplitSmart – Report

## 1. Summary

1. SplitSmart is a FastAPI + SQLite web app for recording shared trip expenses and settling up.
2. Expenses can be split equally, by exact amounts, or by percentages, with full validation.
3. Balances are kept in integer cents, so they always sum to exactly 0.
4. Settle-up combines a greedy planner with an exact zero-sum-subgroup search (≤ 8 members) and returns the plan with fewer payments.
5. A one-page vanilla-JS frontend covers everything: summary chart, CSV export, a "Goa 2026" demo, plus 259 tests and a live end-to-end check.

## 2. Features delivered vs requested

| # | Feature | Status | Notes |
|---|---------|--------|-------|
| 1 | Groups: name, currency, add/remove members | ✅ Done | Removing a member who is still used by an expense/settlement returns 409 with a clear message |
| 2 | Expenses: description, amount, payer, date, category, 3 split types, validation | ✅ Done | 0.01 tolerance on exact sums and on percent totals; rounding cents assigned deterministically |
| 3 | Edit and delete expenses, balances update immediately | ✅ Done | `PUT` replaces the expense; balances are computed on every request |
| 4 | Balances per member, green/red | ✅ Done | Badge "gets back" / "owes" / "settled" plus colour (not colour alone) |
| 5 | Settle up: greedy + exact for ≤ 8, fewer payments wins, "A pays B 250.00" | ✅ Done | Exact search runs for ≤ 8 non-zero members (covers every group of ≤ 8 members) |
| 6 | Record a settlement payment | ✅ Done | "Mark paid" on each plan line, a manual form, and delete |
| 7 | Summary: total, per person, by category (canvas chart), biggest spender | ✅ Done | Chart has hover tooltips and a table view |
| 8 | Export balances and settle-up plan as CSV | ✅ Done | Two downloads with readable file names |
| 9 | Demo data "Goa 2026", 5 friends, ~12 expenses, button | ✅ Done | Exactly 12 expenses, all split types and categories; reloading replaces the old demo |
| NF | Integer cents, 422/404 errors, structure, README | ✅ Done | Also 409 for conflicts |

## 3. Architecture and data model

```mermaid
flowchart LR
  UI["static/index.html + app.js<br/>(vanilla JS, canvas chart)"] -- "fetch JSON / CSV" --> API
  subgraph API["FastAPI app (app/main.py)"]
    R1[routes/groups] --> S
    R2[routes/expenses] --> S
    R3[routes/settlements] --> S
    R4[routes/reports] --> S
    R5[routes/demo] --> S
    S["services: splits · settlement · balances · money · demo"]
  end
  API -- "SQLAlchemy 2.0" --> DB[("SQLite<br/>splitsmart.db")]
```

```mermaid
erDiagram
  GROUP ||--o{ MEMBER : has
  GROUP ||--o{ EXPENSE : has
  GROUP ||--o{ SETTLEMENT : has
  EXPENSE ||--|{ EXPENSE_SHARE : "split into"
  MEMBER ||--o{ EXPENSE : pays
  MEMBER ||--o{ EXPENSE_SHARE : owes
  MEMBER ||--o{ SETTLEMENT : "sends / receives"
  GROUP { int id string name string currency bool is_demo }
  MEMBER { int id int group_id string name }
  EXPENSE { int id string description int amount_cents int payer_id date date string category string split_type }
  EXPENSE_SHARE { int id int expense_id int member_id int share_cents int percent_bp }
  SETTLEMENT { int id int from_member_id int to_member_id int amount_cents date date string note }
```

Invariant: for every expense, `sum(share_cents) == amount_cents`. The net balance of a
member is `paid − share + settlements sent − settlements received`, so the group total is always 0.

## 4. Settlement algorithm, with the demo data

**Greedy:** repeatedly let the biggest debtor pay the biggest creditor `min(credit, debt)`.
Every payment zeroes at least one member, so the plan needs at most n−1 payments.

**Exact (≤ 8 non-zero members):** every payment plan splits the members into connected
parts. A part of k members needs at least k−1 payments, and its balances must sum to 0. So the
minimum is `n − (maximum number of disjoint zero-sum subgroups)`. A bitmask DP over the subsets
(at most 3⁸ = 6 561 steps) finds the best partition. Each part is then settled with greedy
(k−1 payments). The plan with fewer payments is returned.

**Demo "Goa 2026"** (INR). Per-member shares of each expense:

| Expense | Aarav | Diya | Kabir | Meera | Rohan | Paid by |
|---|---:|---:|---:|---:|---:|---|
| Flights (equal) | 5000.00 | 5000.00 | 5000.00 | 5000.00 | 5000.00 | Aarav 25000 |
| Villa (equal) | 8000.00 | 8000.00 | 8000.00 | 8000.00 | 8000.00 | Diya 40000 |
| Welcome dinner (equal) | 1250.00 | 1250.00 | 1250.00 | 1250.00 | 1250.00 | Kabir 6250 |
| Scooters (exact) | 750.00 | 750.00 | 500.00 | 500.00 | 500.00 | Rohan 3000 |
| Parasailing (equal, 3) | 2500.00 | – | 2500.00 | 2500.00 | – | Meera 7500 |
| Breakfast (equal, 3: 100/3 rounding) | 333.34 | 333.33 | – | – | 333.33 | Aarav 1000 |
| Spice tour (30/25/15/15/15 %) | 1200.00 | 1000.00 | 600.00 | 600.00 | 600.00 | Kabir 4000 |
| Club night (exact) | 2000.00 | 1500.00 | 2500.00 | 1000.00 | 2000.00 | Rohan 9000 |
| Seafood lunch (equal) | 900.00 | 900.00 | 900.00 | 900.00 | 900.00 | Diya 4500 |
| Taxi (25/25/25/12.5/12.5 %) | 1375.00 | 1375.00 | 1375.00 | 687.50 | 687.50 | Meera 5500 |
| Groceries (equal) | 469.00 | 469.00 | 469.00 | 469.00 | 469.00 | Aarav 2345 |
| Farewell dinner (33.33/33.33/33.34 %) | – | – | 2666.40 | 2666.40 | 2667.20 | Kabir 8000 |
| **Share** | 23777.34 | 20577.33 | 25760.40 | 23572.90 | 22407.03 | total 116095.00 |
| **Paid** | 28345.00 | 44500.00 | 18250.00 | 13000.00 | 12000.00 | total 116095.00 |
| **Net** | **+4567.66** | **+23922.67** | **−7510.40** | **−10572.90** | **−10407.03** | sum **0.00** |

Greedy, step by step:
1. Biggest creditor Diya (+23922.67), biggest debtor Meera (−10572.90): **Meera pays Diya 10572.90**. Diya is now +13349.77.
2. Diya (+13349.77) and Rohan (−10407.03): **Rohan pays Diya 10407.03**. Diya is now +2942.74.
3. Aarav (+4567.66) and Kabir (−7510.40): **Kabir pays Aarav 4567.66**. Kabir is now −2942.74.
4. **Kabir pays Diya 2942.74**. Everyone is at 0.

Exact check: no single member or pair has a zero sum (the complement of a zero-sum set is
also zero-sum, so checking sets of size ≤ 2 is enough). All five members therefore form one
zero-sum group, and the minimum is 5 − 1 = **4 payments**. Greedy is already optimal here.
The API reports `method: greedy`, with greedy and exact both at 4.

A case where exact wins (from PLAN.md and the tests): A +60, B +40, C +30, D −70, E −60.
Greedy needs 4 payments. Exact finds {A,E} and {B,C,D} and needs **3** (E→A 60, D→B 40, D→C 30).

## 5. How to run and how to test

```bash
python -m venv .venv && .venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt && uvicorn app.main:app --reload
# open http://127.0.0.1:8000 and click "Load demo data"

pip install -r requirements-dev.txt
pytest --cov=app
python scripts/real_check.py
```

## 6. Test results

| Suite | Tests | Result |
|---|---:|---|
| `tests/test_settlement.py` (incl. 150 random cases checked against brute force) | 163 | all passed |
| `tests/test_splits.py` | 24 | all passed |
| `tests/test_api.py` (every endpoint, valid and invalid input, query count) | 69 | all passed |
| `tests/test_frontend.py` (app.js ↔ index.html ids, form fields, API paths) | 3 | all passed |
| **Total** | **259** | **259 passed, 0 failed** |
| Coverage (`pytest --cov=app`) | | **99 %** (only the production `get_db` body is not covered; tests override it) |
| Real check (`scripts/real_check.py`, live uvicorn + headless Edge) | 65 checks | **65/65 passed** |
| Lint (`ruff check`, rules E F W B I UP SIM) and `ruff format --check` | | **clean** |

Required edge cases are covered: everyone even, one payer for all, 100/3 rounding, circular
debts A→B→C→A, 8 members, plus greedy-not-minimal, > 8 members, and unbalanced input.

## 7. Iterations

### Iteration 1 – Findings

Line-by-line comparison of the app with KICKOFF.md and PLAN.md, plus probing with scripts.
Every feature in KICKOFF.md is present. These problems were found:

| # | Type | Finding |
|---|------|---------|
| 1 | Bug (security) | **CSV formula injection.** A member named `=HYPERLINK("http://evil")` is written to the CSV as is, and Excel/Sheets would run it as a formula. Confirmed with a probe script. |
| 2 | Spec mismatch | **Zero split amounts accepted.** KICKOFF says "amounts > 0", but an exact share of 0.00 or a 0 % share was accepted and stored as a participant who owes nothing. PLAN.md also said "exact amounts ≥ 0". |
| 3 | Bug (UI text) | For groups with more than 8 non-zero members the settle-up note read "the minimum possible found by greedy". Greedy is not proven minimal there, so the claim was wrong. |
| 4 | Bug (robustness) | **Duplicate member race.** The case-insensitive duplicate check runs before the insert. Two simultaneous requests with the same name would hit the DB unique constraint and return **500** instead of 409. |
| 5 | Weak test | **No automated frontend check.** Nothing verifies that the element ids used in `app.js` exist in `index.html`, or that the API paths it calls exist; only a manual screenshot covered the UI. |
| 6 | Weak test | **Circular debts** were only tested with precomputed zero balances, never end-to-end from real expenses through the API. |
| 7 | Code smell | `GroupCreate._strip_members` duplicates what `str_strip_whitespace` already does for list items (confirmed: the config strips nested strings). |
| 8 | Docs | REPORT time table left Phase 6 open; PLAN.md splitting rules must match the fix for #2. |

### Iteration 1 – Fixes and results

| # | Fix | Verified by |
|---|-----|-------------|
| 1 | `reports._csv_text` prefixes user text starting with `= + - @ 	 
` with `'`; numbers are untouched | `test_export_csv_neutralises_formulas` |
| 2 | Exact amounts and percentages must be > 0 (schema `gt=0` and service check, clear message) | new unit cases (`-1`, `0`, `0.00`, `0 %`) and API cases |
| 3 | Settle-up note for > 8 members now says it is a greedy plan, without claiming it is minimal | code review (UI text only) |
| 4 | `add_member` catches `IntegrityError` → rollback → 409 | `test_add_member_race_returns_409_not_500` (simulated race) |
| 5 | New `tests/test_frontend.py`: ids, form fields and API paths used by `app.js` must exist | the 3 tests, plus a mutation check showing each one catches an injected mistake |
| 6 | End-to-end circular-debt test from real expenses (equal circle → 0 payments; unequal circle → 2) | `test_circular_debts_from_real_expenses` |
| 7 | Removed the redundant validator | existing whitespace tests still pass |
| 8 | PLAN.md, DECISIONS.md (#19–#21) and this report updated | – |

**Results:** 258 tests passed, 0 failed (was 250); coverage 99 %; real check 59/59 passed.

### Iteration 2 – Findings

Second review: ruff lint (E, F, W, B, I, UP, SIM rules), a headless-browser DOM dump of the
running app with the demo loaded (plan, 12 expense rows, balances and total all rendered
correctly, no error banner), and a re-read of the iteration 1 changes.

| # | Type | Finding |
|---|------|---------|
| 1 | Bug (UI ↔ API mismatch, introduced by iteration 1 fix #2) | The live split indicator in the expense form still shows green for an exact amount of 0 or a 0 % share, which the API now rejects. The user only finds out after submitting. |
| 2 | Docs | Iteration 1 #8 said the report was updated, but the time table (section 10) was still open. |
| 3 | Code smell (lint) | 16 × B008: `db: Session = Depends(get_db)` in parameter defaults (FastAPI now recommends `Annotated` dependencies); 2 × B905 `zip()` without `strict=`; 1 × UP017 `timezone.utc`; 59 lines over 120 characters. No unused imports or undefined names. The project has no lint config, so none of this is checked repeatably. |
| 4 | Weak check | The real check does not cover the "> 0 split amount" rule or the frontend at all: it would pass even if the page failed to render. |

### Iteration 2 – Fixes and results

| # | Fix | Verified by |
|---|-----|-------------|
| 1 | The expense form's live indicator turns red with "Each amount must be greater than 0. Clear the box for members who owe nothing." for any 0 exact amount or 0 % | code review; `node --check`; the API still rejects it (tested) |
| 2 | Time table completed (section 10) | – |
| 3 | `DbSession = Annotated[Session, Depends(get_db)]` used by every route; `zip(..., strict=True)`; `datetime.UTC`; `ruff.toml` added (line length 120); code formatted with `ruff format`; `ruff` added to `requirements-dev.txt` | `ruff check` → "All checks passed!", `ruff format --check` clean, all tests pass |
| 4 | Real check: new "exact amount of 0 → 422" case and a **headless-browser render check** (Edge/Chrome `--dump-dom`: 4 plan lines, 12 expense rows, green/red balances, total, no error banner; skipped if no browser) | real check 65/65 |

**Results:** 258 tests passed, 0 failed; coverage 99 %; lint clean; real check 65/65 passed.

### Iteration 3 – Findings

Third review: a clean-install test (fresh `git clone`, new venv with **only**
`requirements.txt`, then the exact command `uvicorn app.main:app --reload`: health, page, demo
and settle-up all worked), a SQL query count per request, and a consistency check of this report.

| # | Type | Finding |
|---|------|---------|
| 1 | Code smell (performance) | **N+1 queries.** Relationships load lazily, so every read endpoint runs one extra query per expense: 16 SQL queries for `balances`/`settle-up`/`summary` on the 12-expense demo, growing linearly with the trip. |
| 2 | Docs | Iteration 2 fix #2 says the time table was completed, but section 10 still showed Phase 6 as open. |

### Iteration 3 – Fixes and results

| # | Fix | Verified by |
|---|-----|-------------|
| 1 | `lazy="selectin"` on the four collections (members, expenses, settlements, expense shares): **5 queries** per read endpoint, whatever the number of expenses (was 16 and growing) | new `test_read_endpoints_use_a_constant_number_of_queries` adds 10 expenses and asserts the count does not change; it **fails without the fix** (16 → 26) and passes with it |
| 2 | Section 10 now covers every phase and iteration | – |

**Results:** 259 tests passed, 0 failed; coverage 99 %; lint clean; real check 65/65 passed;
clean-install check passed.

**Stopping point:** 3 iterations done (the maximum). The third review found only the two
items above, and both are fixed. The remaining items are design limits, listed in section 9.
## 8. Decisions and assumptions

From [DECISIONS.md](DECISIONS.md):

1. Money is stored as integer cents; the API accepts decimals with at most 2 places and returns cents plus a formatted string.
2. Percentages are stored as basis points (33.33 % = 3333).
3. Equal splits give leftover cents, one each, to the first participants by member id.
4. Exact splits may be off by 0.01; the largest share absorbs the difference.
5. Percent totals must be 100 ± 0.01; cents are allocated by the largest-remainder method.
6. Removing a member who is still used by an expense or settlement → 409.
7. Duplicate member names (case-insensitive) → 409.
8. The exact search runs when ≤ 8 members have a non-zero balance; greedy wins a tie.
9. Settlements: `from` balance goes up, `to` balance goes down; overpaying is allowed; self-payments are refused.
10. "Load demo data" replaces the previous demo group only (`is_demo` flag).
11. The currency is a display-only 3-letter code.
12. Cost per person = total / members, rounded half-up. The biggest spender is whoever paid the most; ties are broken alphabetically.
13. The database is `splitsmart.db`, overridable via `SPLITSMART_DB`.
14. Tables are created at startup; there is no migration tool.
15. Test dependencies are in `requirements-dev.txt`.
16. A repo-local git identity is used (none was configured globally).
17. Editing an expense is a full replace (`PUT`).
18. Dates are calendar dates and default to today.
19. Exact split amounts and percentages must be > 0; members who owe nothing are left out.
20. CSV exports neutralise formulas in user text.
21. Duplicate-name races return 409, not 500.

## 9. Known limitations and future improvements

- No user accounts or authentication: anyone who can reach the server can edit every trip.
- One currency per trip, with no conversion.
- The exact search is limited to 8 non-zero members (3ⁿ growth); larger groups use greedy (≤ n−1 payments).
- No database migrations (Alembic would be needed for schema changes).
- No pagination on lists (fine for trip-sized data).
- Future: per-member "share of" view, receipts/photos, recurring expenses, multi-currency, PWA/offline mode.

## 10. Time spent per phase

Measured from the session clock and the commit times (wall clock, agent time).

| Phase | Start | End | Duration |
|---|---|---|---|
| 1 – Research and plan | 13:46 | 13:47 | ~1 min |
| 2 – Backend | 13:47 | 13:51 | ~4 min |
| 3 – Frontend (incl. headless-browser screenshot check) | 13:51 | 13:55 | ~3 min |
| 4 – Tests | 13:55 | 13:58 | ~3 min |
| 5 – Real check | 13:58 | 14:00 | ~2 min |
| 6 – README and REPORT | 14:00 | 14:02 | ~2 min |
| 7 – Self-review, iteration 1 | 14:02 | 14:03 | ~1 min |
| 8 – Fixes, iteration 1 | 14:03 | 14:06 | ~3 min |
| 7 – Self-review, iteration 2 | 14:06 | 14:07 | ~1 min |
| 8 – Fixes, iteration 2 | 14:07 | 14:08 | ~1.5 min |
| 7 – Self-review, iteration 3 (incl. clean-install test) | 14:08 | 14:10 | ~2 min |
| 8 – Fixes, iteration 3 and final report | 14:10 | 14:12 | ~2 min |
| **Total** | 13:46 | 14:12 | **~26 min** |
