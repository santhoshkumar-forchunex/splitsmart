# SplitSmart: how the project started

SplitSmart was built by Claude Code running **fully autonomously in YOLO mode**
(`claude --dangerously-skip-permissions`). A person wrote two instructions and gave no other input:
no answers to questions, no code, no reviews. The agent planned, wrote, tested, reviewed and
reported everything else.

This file is the proof of that start. It holds, unedited (only the heading levels are shifted):

1. [The first instruction](#1-the-first-instruction-written-by-the-person), written by the person
2. [The plan](#2-the-plan-written-by-the-agent-before-any-code), written by the agent before any code
3. [The second instruction](#3-the-second-instruction-written-by-the-person), written by the person

They use the "Level 1 / Level 2" names of the time and may mention files that have since moved.
The current documentation is in [docs/](docs/); the full phase history is in
[docs/HISTORY.md](docs/HISTORY.md). First commit: `edc5fde` (2026-12-12 13:47).

---

## 1. The first instruction (written by the person)

### SplitSmart – kickoff instructions (read fully, then execute)

You are running fully autonomously in YOLO mode. Never ask me questions; when something
is unclear, choose the sensible option and record it in DECISIONS.md. Work ONLY inside
this folder (C:\dev\saturday\splitsmart): do not read, list or change anything outside it.
Do not use any external paid service, API key, secret, or any database other than the
local SQLite file. Commit to git (branch main) after every phase with a short message.
Do not push anywhere.

#### PROJECT: SplitSmart – Smart Trip Expense Splitter
A web app where a group of friends records shared expenses during a trip, and the app
calculates who owes whom with the fewest possible payments.

#### TECH STACK
- Backend: Python 3.12 + FastAPI + SQLite (SQLAlchemy), Pydantic validation
- Frontend: single-page HTML + vanilla JS + CSS served by FastAPI (no build tools)
- Tests: pytest (+ FastAPI TestClient)
- Use a virtual environment in .venv; add a .gitignore for Python (.venv, __pycache__, *.db, .env)
- Must run with: pip install -r requirements.txt && uvicorn app.main:app --reload

#### FEATURES (must-have)
1. Groups: create a trip group with a name and currency; add/remove members.
2. Expenses: add an expense with description, amount, payer, date, category
   (food, travel, stay, fun, other) and how it is split:
   a) equally among selected members, b) exact amounts per member, c) percentages.
   Validate: amounts > 0, splits must add up to the total (allow 0.01 rounding),
   percentages must total 100, payer and participants must be group members.
3. Edit and delete expenses; balances update immediately.
4. Balances: net balance per member (paid minus owed), shown green/red.
5. Settle up: compute the MINIMUM number of payments to settle all debts.
   - Use the greedy max-creditor / max-debtor algorithm (at most n-1 payments).
   - For groups of up to 8 members, also try an exact search that finds zero-sum
     subgroups to reduce payments further; return whichever plan has fewer payments.
   - Show each payment as "A pays B 250.00".
6. Record a settlement payment; balances update.
7. Summary: total trip cost, cost per person, spend by category (simple bar chart
   with plain JS/canvas), biggest spender.
8. Export: download balances and the settle-up plan as CSV.
9. Seed demo data: a sample trip "Goa 2026" with 5 friends and about 12 expenses,
   loadable from a button.

#### NON-FUNCTIONAL
- Money stored as integer cents (no float errors); round only for display.
- Clear error messages in the API (422/404) and in the UI.
- Clean code structure: app/main.py, app/models.py, app/schemas.py, app/routes/,
  app/services/settlement.py, static/, tests/.
- README.md with features, screenshots section, how to run, how to test.

#### WORK PLAN (do all phases in order)
- Phase 1 – Research and plan: write PLAN.md (features, data model, API endpoints,
  UI screens, settlement algorithm explanation with an example, test plan).
- Phase 2 – Build the backend (models, API, settlement service).
- Phase 3 – Build the frontend page and connect it to the API.
- Phase 4 – Tests: unit tests for the settlement algorithm (edge cases: everyone even,
  one payer for all, rounding 100/3, circular debts A->B->C->A, 8 members) and API tests
  for every endpoint, including invalid input. Run them and fix failures.
- Phase 5 – Real check: start the server, load the demo data, call every endpoint
  (curl or a Python script), verify the settle-up results by hand calculation, and
  confirm that the sum of all balances is exactly 0. Stop the server afterwards.
- Phase 6 – Write REPORT.md (structure below).
- Phase 7 – Self-review: compare the finished app with PLAN.md and this file line by
  line. List every missing feature, bug, mismatch, weak test or code smell in REPORT.md
  under "Iteration N – Findings".
- Phase 8 – Fix everything found, re-run all tests and the real check, and add
  "Iteration N – Fixes and results" to REPORT.md.
- Repeat Phases 7–8 until there are no findings left or 3 iterations are done.

#### REPORT.md must contain
1. Summary (what was built, in 5 lines)
2. Features delivered vs requested (table: feature, status, notes)
3. Architecture and data model (short diagram in text/mermaid)
4. Settlement algorithm explained with a worked example from the demo data
5. How to run and how to test
6. Test results (number of tests, passed/failed, coverage if available)
7. Iterations: findings, fixes, and results for each round
8. Decisions and assumptions (from DECISIONS.md)
9. Known limitations and future improvements
10. Time spent per phase

#### DEFINITION OF DONE
All tests pass, the app runs with one command, the demo data loads, the settle-up plan
is correct and minimal, the balances sum to 0, and REPORT.md is complete. When
everything is done, print a final summary: test count, iterations done, issues fixed,
and the command to start the app.

---

## 2. The plan (written by the agent, before any code)

### SplitSmart – Plan

SplitSmart is a web app where a group of friends records shared trip expenses and the app
works out who owes whom, with the fewest possible payments.

#### 1. Features

| # | Feature | Scope |
|---|---------|-------|
| 1 | Groups | Create a trip group (name, currency), list, open, delete; add and remove members |
| 2 | Expenses | Description, amount, payer, date, category (food, travel, stay, fun, other); split equally among selected members, by exact amounts, or by percentages; full validation |
| 3 | Edit/delete expenses | `PUT` / `DELETE`; balances are computed on every request, so they update immediately |
| 4 | Balances | Net balance per member = paid − owed (+ settlements sent − settlements received); green if positive, red if negative |
| 5 | Settle up | Greedy max-creditor / max-debtor plan (≤ n−1 payments) plus, for ≤ 8 non-zero members, an exact zero-sum-subgroup search; the plan with fewer payments wins. Shown as "A pays B 250.00" |
| 6 | Record settlement | Record a payment from one member to another (one click from the plan, or manually); balances update; settlements can be deleted |
| 7 | Summary | Total trip cost, cost per person, spend by category (canvas bar chart), biggest spender |
| 8 | Export | CSV download of balances and of the settle-up plan |
| 9 | Demo data | Button that loads "Goa 2026": 5 friends, 12 expenses using all three split types |

#### 2. Data model (SQLite via SQLAlchemy 2.0)

All money is stored as **integer cents**. Percentages are stored as **basis points**
(1% = 100 bp, so 33.33% = 3333) so they are integers too.

```
groups        id PK, name, currency (3-letter code), is_demo bool, created_at
members       id PK, group_id FK→groups (cascade), name            UNIQUE(group_id, name)
expenses      id PK, group_id FK, description, amount_cents > 0, payer_id FK→members,
              date, category (food|travel|stay|fun|other), split_type (equal|exact|percent),
              created_at
expense_shares id PK, expense_id FK→expenses (cascade), member_id FK→members,
              share_cents, percent_bp (only for percent splits)
settlements   id PK, group_id FK, from_member_id FK, to_member_id FK, amount_cents > 0,
              date, note
```

Invariant: for every expense, `sum(share_cents) == amount_cents` exactly. Therefore the
sum of all balances in a group is always exactly 0.

#### 3. API endpoints (all JSON under `/api`, except CSV exports)

| Method | Path | Purpose |
|--------|------|---------|
| GET | /api/health | Liveness check |
| GET / POST | /api/groups | List groups / create group |
| GET / DELETE | /api/groups/{gid} | Group detail (with members) / delete group |
| POST | /api/groups/{gid}/members | Add member |
| DELETE | /api/groups/{gid}/members/{mid} | Remove member (409 if used by an expense or settlement) |
| GET / POST | /api/groups/{gid}/expenses | List / add expense |
| GET / PUT / DELETE | /api/groups/{gid}/expenses/{eid} | Read / replace / delete expense |
| GET / POST | /api/groups/{gid}/settlements | List / record settlement payment |
| DELETE | /api/groups/{gid}/settlements/{sid} | Delete settlement |
| GET | /api/groups/{gid}/balances | Net balance per member + check sum |
| GET | /api/groups/{gid}/settle-up | Minimal payment plan (+ method used, greedy count) |
| GET | /api/groups/{gid}/summary | Total, per person, by category, biggest spender |
| GET | /api/groups/{gid}/export/balances.csv | CSV of balances |
| GET | /api/groups/{gid}/export/settle-up.csv | CSV of settle-up plan |
| POST | /api/demo | Load (or reload) the "Goa 2026" demo group |

Errors: 404 for an unknown group/member/expense/settlement, 422 for invalid input (Pydantic
and business rules, with a readable `detail` message), 409 for a conflict (duplicate
member name, removing a member still referenced).

Expense request body:
```json
{ "description": "Dinner", "amount": "1500.00", "payer_id": 1, "date": "2026-01-10",
  "category": "food", "split_type": "equal",
  "splits": [ {"member_id": 1}, {"member_id": 2, "amount": "..."}, {"member_id": 3, "percent": "33.34"} ] }
```
`amount` is used for exact splits, `percent` for percent splits, neither for equal.

#### 4. UI screens (one page, `static/index.html` + `app.js` + `styles.css`)

1. **Sidebar** – list of groups, "New group" form, "Load demo data" button.
2. **Group header** – name, currency, delete group.
3. **Members** – chips with remove buttons, add-member form.
4. **Expenses** – table (date, description, category, payer, amount, split type, edit, delete)
   and an add/edit form: payer, amount, date, category, split type; per-member checkboxes
   (equal) or inputs (exact amounts / percentages) with a live "remaining" indicator.
5. **Balances** – per member, green (is owed) / red (owes), sum check.
6. **Settle up** – list "A pays B 250.00" with a "Record" button per line; method used and
   greedy count; manual settlement form; list of recorded settlements with delete.
7. **Summary** – total, per person, biggest spender, canvas bar chart by category.
8. **Export** – two CSV download buttons.
Errors from the API are shown in a dismissible banner.

#### 5. Settlement algorithm

Input: net balances in cents (positive = is owed, negative = owes); members with 0 are dropped.

**Greedy (always run).** Repeatedly take the member with the largest credit and the member
with the largest debt, let the debtor pay `min(credit, |debt|)`, and update both. Each payment
zeroes at least one member and the last payment zeroes two, so there are at most n−1 payments.

**Exact (when ≤ 8 non-zero members).** Any plan of payments splits the members into
connected groups; a connected group of k members needs at least k−1 payments and its
balances must sum to 0. So the minimum number of payments is
`n − (maximum number of disjoint zero-sum subgroups that cover everyone)`.
`best[mask]` = most zero-sum parts that a zero-sum set `mask` can be split into, computed by
trying every zero-sum sub-mask that contains the lowest member of `mask` (≤ 3⁸ = 6 561 steps).
Each part is then settled with greedy, which needs exactly k−1 payments for a zero-sum part
of k members. Whichever plan (greedy or exact) has fewer payments is returned; on a tie the
greedy plan is kept.

**Worked example** where greedy is not minimal. Balances: A +60, B +40, C +30, D −70, E −60.

- Greedy: D pays A 60 (D −10) → E pays B 40 (E −20) → E pays C 20 (C +10) → D pays C 10 = **4 payments**.
- Exact: zero-sum parts {A, E} (60 − 60) and {B, C, D} (40 + 30 − 70) → E pays A 60, D pays B 40,
  D pays C 30 = **3 payments** (5 members − 2 parts). The exact plan is returned.

#### 6. Splitting rules (all in cents)

- **Equal**: `total // n` each; the leftover cents go 1 each to the first participants
  (ordered by member id). 100.00 / 3 → 33.34, 33.33, 33.33.
- **Exact**: amounts per member; the sum must be within 0.01 of the total. A 1-cent
  difference is absorbed by the largest share so the stored shares sum exactly to the total.
- **Percent**: percentages (max 2 decimals) must total 100 (±0.01). Shares use the
  largest-remainder method so they sum exactly to the total.
- Every participant and the payer must be members of the group; participants must be unique;
  amount > 0 with at most 2 decimals; exact amounts > 0; percents > 0 and ≤ 100 (members
  who owe nothing are simply left out of the split).

#### 7. Test plan

- **Unit – settlement**: empty, everyone even, one payer for all, rounding 100/3,
  circular debts A→B→C→A (cancels to 0 payments), 8 members, greedy-not-minimal case,
  greedy ≤ n−1, every plan settles all balances, > 8 members falls back to greedy,
  random property test against brute force on small inputs.
- **Unit – splits**: equal remainder, exact with 1-cent tolerance, exact mismatch,
  percent largest remainder, percent not 100.
- **API**: every endpoint, success and failure (404, 422, 409), edit/delete updating
  balances, settlements updating balances, CSV content, demo seed (5 members, 12 expenses,
  balances sum 0), summary numbers.
- **Real check (script)**: start uvicorn, load demo, call every endpoint over HTTP, compare
  settle-up with a hand calculation, verify balances sum to exactly 0, stop the server.

---

## 3. The second instruction (written by the person)

### SplitSmart – Level 2 (self-directed upgrade)

You are running fully autonomously in YOLO mode. Nobody will give you more instructions.
You decide WHAT to build next, then build, test, review and report it yourself.
Never ask questions; record every choice in DECISIONS.md.

#### Ground rules (same as before)
- Work ONLY inside this folder (C:\dev\saturday\splitsmart). Do not read or change anything outside it.
- No paid services, API keys or secrets. Only the local SQLite database. Free pip packages are fine.
- Do not push anywhere. Commit to git (branch main) after every step with a short message.
- A server may already be running on port 8000 (the user's demo). Do not stop it. Use port 8100
  for your own checks and stop your server afterwards.
- Never break what works: all existing tests must keep passing after every step.

#### Step A – Act as Product Owner and Architect
1. Read KICKOFF.md, PLAN.md, DECISIONS.md, REPORT.md and the code. Understand the app fully.
2. Research what a production-grade expense-splitting product needs (think Splitwise-level),
   from four angles: users/features, security, reliability/operations, developer quality.
3. Write ROADMAP.md: at least 12 candidate upgrades. For each: what it is, why it matters,
   effort (S/M/L), risk, and a value score 1–10. Then choose the best 6–8 that fit in about
   90 minutes of work, with at least one from EACH of the four angles. Explain the choice.
   Examples you may consider (you are not limited to these): user accounts with login and
   per-group access, multi-currency with stored exchange rates, receipt/image upload,
   activity history/audit log, recurring expenses, simplify-debts toggle, Docker + docker-compose,
   CI workflow file, database migrations (Alembic), rate limiting, OpenAPI examples,
   browser end-to-end tests, accessibility audit, load test, offline/PWA support.

#### Step B – Build each chosen upgrade, one at a time
For each upgrade: design note in ROADMAP.md → code → tests (unit + API, and end-to-end where
it touches the UI) → run the FULL test suite → live check on port 8100 → commit.
If an upgrade turns out too big or risky, cut it, write why in ROADMAP.md, and pick the next one.

#### Step C – Independent verification
1. Clean install: fresh clone into a temp folder inside this project (delete it afterwards),
   new venv, install only requirements.txt, start the app, verify the main flows.
2. Security pass: check auth/authorisation (if added), input validation, injection, file upload
   limits (if added), secrets in the repo, dependency versions.
3. Run lint and coverage; target ≥ 95 % coverage.

#### Step D – Self-review loop
Compare everything against ROADMAP.md line by line. Record findings as
"Level 2 – Iteration N – Findings", fix them, re-run everything, record
"Level 2 – Iteration N – Fixes and results". Repeat until clean or 3 iterations.

#### Step E – Report
Write REPORT-LEVEL2.md:
1. Summary (5 lines)
2. How the roadmap was decided (candidates, scores, what was chosen and cut, and why)
3. Each upgrade: what, how, tests, evidence
4. Before vs after table (features, tests, coverage, security, performance, ops readiness)
5. Architecture update (mermaid diagram)
6. Iterations (findings, fixes, results)
7. How to run (local and Docker if added) and how to test
8. Known limitations and what Level 3 would be
9. Time spent per step
Also update README.md.

#### Definition of done
Chosen upgrades delivered or explicitly cut with reasons, all tests pass, clean install works,
REPORT-LEVEL2.md complete. Finish by printing: upgrades delivered, tests before → after,
coverage, iterations, issues fixed, and how to start the app.
