# SplitSmart: project overview

**What it is:** a web app for sharing trip expenses with friends. Everyone records what they paid.
SplitSmart works out who owes whom and suggests the fewest payments to settle up. Each payment
counts only after the person who received the money confirms it.

**Demo video** (about 3 minutes, voiceover, subtitles built into the picture):
[watch on Google Drive](https://drive.google.com/file/d/1UHir7qjZq-tsBlp7K49Ig-SyABsYkAo4/view?usp=sharing) · [download full HD](https://github.com/santhoshkumar-forchunex/splitsmart/releases/download/v2.0.0/splitsmart-demo.mp4) ·
subtitle file [video/splitsmart-demo.srt](video/splitsmart-demo.srt).

![The demo trip](screenshots/demo-trip.png)

---

## 1. The problem it solves

On a group trip, different people pay for different things: one books the flights, another pays
for the villa, a third covers dinners. At the end, nobody is sure who owes whom. Settling up
"everyone with everyone" takes many payments, and it causes arguments when someone says
"I paid you" and the other person never received the money.

SplitSmart solves three things:

| Problem | What SplitSmart does |
|---|---|
| Who owes whom? | Keeps a running balance for each person from every expense |
| Too many payments | Finds the shortest list of payments that clears all the debts |
| "I paid you!" "No, you didn't." | A payment counts only after the receiver confirms it |

## 2. How it is used (the story in the video)

1. **Sign up.** Each person has their own account with an email and password.
2. **Create a trip,** or load the demo trip "Goa 2026": 5 friends and 12 expenses, 116,095 INR in total.
3. **Add expenses.** For each one: what it was, the amount, who paid, the category, and how to
   split it:
   - **Equally** among everyone, or among some people
   - **Exact amounts** for each person
   - **Percentages** for each person
4. **See your position.** The *You* card says in one line whether you owe money or get it back,
   and to whom.
5. **Settle up.** SplitSmart shows the payment plan. For the Goa trip, 4 payments clear everything:
   - Meera pays Diya 10,572.90
   - Rohan pays Diya 10,407.03
   - Kabir pays Aarav 4,567.66
   - Kabir pays Diya 2,942.74
6. **Invite friends.** The trip owner shares an invite link. A friend signs up, opens the link,
   and taps **This is me** on their name. From then on, the app shows them their own balance.
7. **Pay and confirm.** The payer sends money however they like (UPI, cash or bank transfer), then
   taps **Mark paid**. The receiver gets a question, "Did Meera pay you 10,572.90?", and taps
   **Confirm** or **Reject**. Balances change only on Confirm.
8. **History.** Every change is logged: who added, edited, deleted, paid or confirmed what, and
   when.

![A payment waiting for confirmation](screenshots/confirm-payment.png)

## 3. How the money maths works (plain language)

**Balances.** For every person: *what they paid* minus *their share of everything*. Positive means
the group owes them, negative means they owe the group. All balances always add up to exactly zero.

| Goa 2026 | Aarav | Diya | Kabir | Meera | Rohan |
|---|---:|---:|---:|---:|---:|
| Paid | 28,345.00 | 44,500.00 | 18,250.00 | 13,000.00 | 12,000.00 |
| Share | 23,777.34 | 20,577.33 | 25,760.40 | 23,572.90 | 22,407.03 |
| **Balance** | **+4,567.66** | **+23,922.67** | **−7,510.40** | **−10,572.90** | **−10,407.03** |

**No lost paise.** Amounts are stored as whole paise (100 per rupee), never as decimals, so there
are no rounding errors. When 100 rupees is split three ways, the shares are 33.34 + 33.33 + 33.33:
the extra paisa goes to one person, so the total stays exactly 100.

**Fewest payments.** SplitSmart builds the plan in two ways and keeps the shorter one:
- *Quick method:* the person who owes the most pays the person who is owed the most, and this
  repeats until everyone is at zero.
- *Exact method* (groups of up to 8): it looks for smaller groups of people whose debts cancel out
  among themselves, which can save a payment.

With 5 people, the plan never needs more than 4 payments.

## 4. Who can see and do what

| Action | Who |
|---|---|
| See a trip | Only its members. To anyone else the trip does not exist |
| Add or edit expenses, add members, mark a payment as paid | Any member |
| Confirm or reject a payment | The person who received the money |
| Delete the trip, unlink people, make a new invite code | The trip owner |

Passwords are stored only as one-way hashes (scrypt), never as plain text. Logins are limited to
10 attempts in 5 minutes from the same address, to stop password guessing.

## 5. How it is built

```mermaid
flowchart LR
  B["Browser<br/>one web page<br/>(HTML, CSS, JavaScript)"] -- "JSON over HTTP" --> S["Server<br/>Python + FastAPI"]
  S --> D[("SQLite database<br/>one file: splitsmart.db")]
```

| Part | Technology | Job |
|---|---|---|
| Web page | Plain HTML, CSS and JavaScript, no build step | Screens, forms, chart |
| Server | Python 3.12, FastAPI | Accounts, trips, maths, rules |
| Database | SQLite (one file) | Users, trips, expenses, payments, history |
| Database changes | Alembic | Upgrades an older database automatically on start |

**Quality checks:**
- 336 automated tests, covering 99 % of the code.
- Browser tests that click through the real app in Microsoft Edge.
- A live check that runs 93 real requests against a running server.
- A ready-made GitHub Actions workflow that runs all of these on every change.

## 6. Running it

```powershell
cd C:\dev\saturday\splitsmart
.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```
Open **http://localhost:8000**, sign up, and click **Load demo data** for the Goa trip.

**Friends on the same Wi-Fi:** start it with `uvicorn app.main:app --host 0.0.0.0 --port 8000`,
open the app at `http://<your-PC-IP>:8000`, and share the invite link from there. Friends on other
networks need a tunnel or real hosting (see [ROADMAP.md](ROADMAP.md)).

## 7. Limits today

- One currency per trip, with no currency conversion.
- No email verification or password reset.
- Runs on one computer. Hosting it online needs the steps in [ROADMAP.md](ROADMAP.md).

## 8. How the project was made

SplitSmart was planned, built, tested, reviewed and documented by **Claude Code, working on its
own in YOLO mode** (no questions asked, no human code). It worked from two short instructions,
which are kept unedited in [PLAN.md](../PLAN.md). The build went in 14 phases, all on
12 December 2026 ([HISTORY.md](HISTORY.md)), and every choice is recorded in
[DECISIONS.md](DECISIONS.md).

**More detail:** [ARCHITECTURE.md](ARCHITECTURE.md) (design and diagrams), [API.md](API.md)
(every endpoint), [DEVELOPMENT.md](DEVELOPMENT.md) (tests and tools), [SECURITY.md](SECURITY.md).

The video can be recorded again at any time with `python scripts/make_demo_video.py`
(`SPLITSMART_VIDEO_SMALL=1` for the 720p copy under 7 MB). It drives
the real app in Edge with the built-in Windows voice, and needs nothing extra installed.
