# SplitSmart

**Split trip expenses with friends, confirm who really paid, and settle up with the fewest payments.**

A group of friends records shared expenses during a trip. SplitSmart shows each person what they
owe or get back, and works out who pays whom with the minimum number of payments. When someone
says "I paid", the person who received the money confirms it, so the balances stay true.

## ▶ Demo video (3 minutes, voiceover + subtitles)

- **[Watch on Google Drive](https://drive.google.com/file/d/1UHir7qjZq-tsBlp7K49Ig-SyABsYkAo4/view?usp=sharing)** (720p, plays in the browser)
- **[Download full HD (1080p)](https://github.com/santhoshkumar-forchunex/splitsmart/releases/download/v2.0.0/splitsmart-demo.mp4)** from the GitHub release
- **Other languages** (English subtitles, open-source Meta MMS voices):
  [Hindi](https://drive.google.com/file/d/1NE5ygfifFut-5owGPPbJCSlGz0lK7Yh_/view?usp=sharing) ·
  [Tamil](https://drive.google.com/file/d/1ztdbfsdcQaZzd7yWo0XjPuTa5H_VpeNW/view?usp=sharing) ·
  [Gujarati](https://drive.google.com/file/d/1L4zqt3Zlx52qb4oCJicvCN-05TIr32ii/view?usp=sharing) ·
  [Spanish](https://drive.google.com/file/d/1jb969pX1umIb5xxaLQEUNPjzEUuim5gl/view?usp=sharing) ·
  [German](https://drive.google.com/file/d/1O34MlHbC_gXJVe6h4vC7J_fMtsivAJXq/view?usp=sharing)
- Subtitles: [docs/video/splitsmart-demo.srt](docs/video/splitsmart-demo.srt) ·
  What the project is, in plain language: [docs/PROJECT-OVERVIEW.md](docs/PROJECT-OVERVIEW.md)

![Asha confirms the payment Ben says he made](docs/screenshots/confirm-payment.png)

## Features

- **Trips you share by invite.** Create a trip, send the invite link, and friends join with their
  own account. Each person clicks **"This is me"** on their name. A trip is visible only to the
  people who joined it.
- **Expenses split three ways**: equally among chosen people, by exact amounts, or by
  percentages. Every rule is checked: amounts above 0, parts that add up to the total, percentages that total 100.
- **Your own view**: "you owe 1,200.00" or "you get back 4,567.66", and exactly whom to pay.
- **Fewest payments**: a greedy plan plus an exact search for up to 8 people, so five friends
  settle with 4 payments, not 10.
- **Payments are confirmed by the receiver.** "Mark paid" waits for the person who got the money
  to **confirm** or **reject** it ("not received"). The trip owner confirms for friends without an
  account. Only confirmed payments count.
- **History** of every change: who added, edited or deleted what, and who confirmed which payment.
- **Summary and export**: total, cost per person, biggest spender, spend by category (chart), and
  CSV downloads of balances and the plan.
- **Demo trip** "Goa 2026" (5 friends, 12 expenses) in one click.
- **Built to run for real**:
  - money in integer cents (balances always sum to exactly 0);
  - automatic database migrations;
  - hashed passwords, rate-limited login, strict security headers;
  - a readiness health check and request logs with request ids.

| Your trip at a glance | Login |
|---|---|
| ![Demo trip with the You card, plan and history](docs/screenshots/demo-trip.png) | ![Login screen](docs/screenshots/login.png) |

## Quick start

Requirements: Python 3.12.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

1. Open http://127.0.0.1:8000 and **create an account**.
2. Click **Load demo data (Goa 2026)**. You are Diya, the organiser.
3. Click **Copy invite link**, open it in another browser or a private window, create a second
   account, and click **"This is me"** on Kabir.
4. As Kabir, click **Mark paid** on "Kabir pays Diya …". As Diya, **confirm** it: the balances move.

Data is kept in `splitsmart.db`, and the schema is upgraded automatically at startup. The API
docs are at http://127.0.0.1:8000/docs.

## Testing

```bash
pip install -r requirements-dev.txt
pytest                                  # 336 tests: unit, API, migrations, contract, browser E2E
pytest --cov=app --cov-fail-under=95    # coverage: 99 %
ruff check . && ruff format --check .   # lint
python scripts/real_check.py            # live server check: 93 checks against a hand calculation
```

The browser tests use the installed Microsoft Edge and are skipped without it
(`pytest -m "not e2e"` skips them explicitly). CI runs all of this on every push:
[.github/workflows/ci.yml](.github/workflows/ci.yml).

## Project structure

```
app/            FastAPI application
  config.py     settings (environment variables)
  core/         database, migrations, security, auth, rate limit, middleware
  routes/       HTTP endpoints, one module per resource
  services/     splitting, settle-up, balances, money, activity, demo data
migrations/     database schema history (Alembic)
static/         the one-page frontend (HTML, JS, CSS; no build step)
tests/          unit · api · db · project · e2e
scripts/        real_check.py, the live end-to-end check
docs/           architecture, API, development, security, decisions, roadmap, history
```

## Documentation

| Document | What it covers |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Components, data model, money and splitting rules, the settle-up algorithm with a worked example, access model, payment lifecycle |
| [API reference](docs/API.md) | Every endpoint, who may call it, request bodies, errors |
| [Development guide](docs/DEVELOPMENT.md) | Setup, settings, tests, live check, CI, changing the database, conventions |
| [Security](docs/SECURITY.md) | Protections, how they were checked, accepted risks |
| [Decisions](docs/DECISIONS.md) | Every choice made, with the reason |
| [Roadmap](docs/ROADMAP.md) | Current limitations and what could come next |
| [History](docs/HISTORY.md) | How the project was built, phase by phase, with each review round |
| [Project overview](docs/PROJECT-OVERVIEW.md) | What SplitSmart is and how it works, in plain language; demo video in `docs/video/` |
| [Plan](PLAN.md) | How the project started: the original YOLO-mode instructions and the first plan, unedited |

## How it was built

SplitSmart was planned, built, tested, reviewed and documented by **Claude Code working
autonomously in YOLO mode**, from two short instructions ([PLAN.md](PLAN.md)), in 14 phases on
12 December 2026 ([docs/HISTORY.md](docs/HISTORY.md)). Every choice is recorded in
[docs/DECISIONS.md](docs/DECISIONS.md). The demo video is recorded by a script
([scripts/make_demo_video.py](scripts/make_demo_video.py)) that drives the real app in a browser.

## Tech stack

Python 3.12 · FastAPI · SQLAlchemy 2 · Pydantic 2 · SQLite · Alembic · vanilla JavaScript ·
pytest · Playwright · ruff · GitHub Actions
