# SplitSmart – kickoff instructions (read fully, then execute)

You are running fully autonomously in YOLO mode. Never ask me questions; when something
is unclear, choose the sensible option and record it in DECISIONS.md. Work ONLY inside
this folder (C:\dev\saturday\splitsmart): do not read, list or change anything outside it.
Do not use any external paid service, API key, secret, or any database other than the
local SQLite file. Commit to git (branch main) after every phase with a short message.
Do not push anywhere.

## PROJECT: SplitSmart – Smart Trip Expense Splitter
A web app where a group of friends records shared expenses during a trip, and the app
calculates who owes whom with the fewest possible payments.

## TECH STACK
- Backend: Python 3.12 + FastAPI + SQLite (SQLAlchemy), Pydantic validation
- Frontend: single-page HTML + vanilla JS + CSS served by FastAPI (no build tools)
- Tests: pytest (+ FastAPI TestClient)
- Use a virtual environment in .venv; add a .gitignore for Python (.venv, __pycache__, *.db, .env)
- Must run with: pip install -r requirements.txt && uvicorn app.main:app --reload

## FEATURES (must-have)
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

## NON-FUNCTIONAL
- Money stored as integer cents (no float errors); round only for display.
- Clear error messages in the API (422/404) and in the UI.
- Clean code structure: app/main.py, app/models.py, app/schemas.py, app/routes/,
  app/services/settlement.py, static/, tests/.
- README.md with features, screenshots section, how to run, how to test.

## WORK PLAN (do all phases in order)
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

## REPORT.md must contain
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

## DEFINITION OF DONE
All tests pass, the app runs with one command, the demo data loads, the settle-up plan
is correct and minimal, the balances sum to 0, and REPORT.md is complete. When
everything is done, print a final summary: test count, iterations done, issues fixed,
and the command to start the app.
