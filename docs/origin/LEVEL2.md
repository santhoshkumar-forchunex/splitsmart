# SplitSmart – Level 2 (self-directed upgrade)

You are running fully autonomously in YOLO mode. Nobody will give you more instructions.
You decide WHAT to build next, then build, test, review and report it yourself.
Never ask questions; record every choice in DECISIONS.md.

## Ground rules (same as before)
- Work ONLY inside this folder (C:\dev\saturday\splitsmart). Do not read or change anything outside it.
- No paid services, API keys or secrets. Only the local SQLite database. Free pip packages are fine.
- Do not push anywhere. Commit to git (branch main) after every step with a short message.
- A server may already be running on port 8000 (the user's demo). Do not stop it. Use port 8100
  for your own checks and stop your server afterwards.
- Never break what works: all existing tests must keep passing after every step.

## Step A – Act as Product Owner and Architect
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

## Step B – Build each chosen upgrade, one at a time
For each upgrade: design note in ROADMAP.md → code → tests (unit + API, and end-to-end where
it touches the UI) → run the FULL test suite → live check on port 8100 → commit.
If an upgrade turns out too big or risky, cut it, write why in ROADMAP.md, and pick the next one.

## Step C – Independent verification
1. Clean install: fresh clone into a temp folder inside this project (delete it afterwards),
   new venv, install only requirements.txt, start the app, verify the main flows.
2. Security pass: check auth/authorisation (if added), input validation, injection, file upload
   limits (if added), secrets in the repo, dependency versions.
3. Run lint and coverage; target ≥ 95 % coverage.

## Step D – Self-review loop
Compare everything against ROADMAP.md line by line. Record findings as
"Level 2 – Iteration N – Findings", fix them, re-run everything, record
"Level 2 – Iteration N – Fixes and results". Repeat until clean or 3 iterations.

## Step E – Report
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

## Definition of done
Chosen upgrades delivered or explicitly cut with reasons, all tests pass, clean install works,
REPORT-LEVEL2.md complete. Finish by printing: upgrades delivered, tests before → after,
coverage, iterations, issues fixed, and how to start the app.
