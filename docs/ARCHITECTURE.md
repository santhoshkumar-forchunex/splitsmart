# Architecture

SplitSmart is a single FastAPI application with a SQLite database and a one-page vanilla-JS
frontend (no build step). This page explains how it is put together and why.

## Components

```mermaid
flowchart LR
    subgraph Browser
        UI["static/index.html + app.js + styles.css<br/>login · trips · You card · expenses<br/>settle-up · confirm/reject · history · chart"]
    end
    subgraph App["FastAPI app (app/main.py)"]
        MW["core/middleware<br/>request log + X-Request-ID<br/>security headers"]
        AUTH["routes/auth + core/auth<br/>sessions · core/ratelimit"]
        ACC["routes/common<br/>access check: 404 / 403"]
        R["routes: groups · expenses · settlements<br/>reports · activity · demo"]
        S["services: splits · settlement · balances<br/>money · activity · demo"]
        H["/api/health<br/>SELECT 1 + schema revision"]
    end
    DB[("SQLite<br/>splitsmart.db")]
    MIG["core/migrations<br/>Alembic 0001 → 0004"]

    UI -- "JSON, CSV · HttpOnly cookie" --> MW
    MW --> AUTH
    MW --> ACC --> R --> S --> DB
    MW --> H --> DB
    MIG -- "at startup" --> DB
```

| Layer | Where | Responsibility |
|---|---|---|
| Settings | `app/config.py` | Every environment variable, read once |
| Infrastructure | `app/core/` | Engine and sessions (`database`), Alembic at startup (`migrations`), password hashing and tokens (`security`), current user (`auth`), rate limit (`ratelimit`), request log and headers (`middleware`) |
| Data | `app/models.py`, `app/schemas.py` | SQLAlchemy tables; Pydantic request/response models with readable 422 messages |
| HTTP | `app/routes/` | One router per resource. `common.py` holds the access check and the model → response conversion |
| Domain | `app/services/` | Pure logic with no HTTP: splitting, settle-up, balances, money formatting, activity lines, demo data |
| UI | `static/` | One page. `app.js` keeps a small `state` object and re-renders from the API after every change |

## Data model

```mermaid
erDiagram
    USER ||--o{ SESSION : "logs in with"
    USER ||--o{ GROUP_ACCESS : "has"
    GROUP ||--o{ GROUP_ACCESS : "shared with"
    GROUP ||--o{ MEMBER : has
    GROUP ||--o{ EXPENSE : has
    GROUP ||--o{ SETTLEMENT : has
    GROUP ||--o{ ACTIVITY : "history"
    USER |o--o{ MEMBER : "is (This is me)"
    EXPENSE ||--|{ EXPENSE_SHARE : "split into"
    MEMBER ||--o{ EXPENSE : pays
    MEMBER ||--o{ EXPENSE_SHARE : owes
    MEMBER ||--o{ SETTLEMENT : "sends / receives"
    USER { int id string email string name string password_hash }
    SESSION { int id int user_id string token_hash datetime expires_at }
    GROUP_ACCESS { int group_id int user_id string role }
    GROUP { int id string name string currency bool is_demo string invite_code }
    MEMBER { int id int group_id string name int user_id }
    EXPENSE { int id int amount_cents int payer_id date date string category string split_type int created_by_user_id }
    EXPENSE_SHARE { int expense_id int member_id int share_cents int percent_bp }
    SETTLEMENT { int id int from_member_id int to_member_id int amount_cents string status int created_by_user_id int decided_by_user_id }
    ACTIVITY { int id int group_id int user_id string user_name string action string summary datetime created_at }
```

A **member** is a name in a trip; a **user** is an account. They are linked by "This is me"
(`members.user_id`, unique per trip), so a trip can include friends who never sign up.

## Money and splitting

- **Integer cents everywhere**: amounts are stored and computed as integer cents, and
  percentages as basis points (33.33 % = 3333). The API accepts decimal strings with at most
  2 decimals and returns both `*_cents` and a formatted string.
- **Invariant**: for every expense, `sum(share_cents) == amount_cents`. A member's net balance is
  `paid − share + confirmed payments sent − confirmed payments received`, so the balances of a
  trip always sum to exactly 0. The live check verifies this.
- **Equal**: `total // n` each; the leftover cents go 1 each to the first participants by member
  id (100.00 / 3 → 33.34, 33.33, 33.33).
- **Exact**: the parts must add up to the total within 0.01. The largest share absorbs that cent.
- **Percent**: the percentages must total 100 ± 0.01. Cents are allocated by the largest-remainder method.
- Every share must be > 0. Members who owe nothing are left out of the split.

## Settle-up

Input: the net balances in cents; members at 0 are dropped.

- **Greedy (always)**: the biggest debtor pays the biggest creditor `min(credit, debt)`. Each
  payment zeroes at least one person, so the plan has at most n−1 payments.
- **Exact (≤ 8 people with a balance)**: any plan splits people into connected parts. A part of k
  people needs at least k−1 payments, and its balances sum to 0. So the minimum is
  `n − (most disjoint zero-sum subgroups)`. A bitmask DP over the subsets (≤ 3⁸ = 6 561 steps)
  finds the best partition, and each part is settled with greedy.
- The plan with fewer payments is returned; on a tie, greedy. Above 8 people the greedy plan is
  used and labelled as such.
- Example where exact wins: A +60, B +40, C +30, D −70, E −60. Greedy needs 4 payments. Exact
  finds {A, E} and {B, C, D} and needs 3.
- **Only confirmed payments** enter the balances, so a pending "I paid" never hides a debt.

### Settle-up worked example

The demo trip "Goa 2026" (INR, 12 expenses, total 116,095.00):

| | Aarav | Diya | Kabir | Meera | Rohan |
|---|---:|---:|---:|---:|---:|
| Paid | 28,345.00 | 44,500.00 | 18,250.00 | 13,000.00 | 12,000.00 |
| Share | 23,777.34 | 20,577.33 | 25,760.40 | 23,572.90 | 22,407.03 |
| **Net** | **+4,567.66** | **+23,922.67** | **−7,510.40** | **−10,572.90** | **−10,407.03** |

Greedy steps:
1. Meera pays Diya 10,572.90.
2. Rohan pays Diya 10,407.03.
3. Kabir pays Aarav 4,567.66.
4. Kabir pays Diya 2,942.74.

No single person or pair has a zero sum, so all five form one group and the minimum is 5 − 1 = 4.
Greedy is optimal here. The per-expense table is in the live check (`scripts/real_check.py`).

## Accounts and access

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    B->>A: POST /api/auth/register (email, name, password)
    A-->>B: Set-Cookie splitsmart_session (HttpOnly, SameSite=Strict)
    B->>A: POST /api/groups/join {code}
    A-->>B: trip (role: member)
    B->>A: POST /api/groups/{id}/members/{mid}/claim ("This is me")
    B->>A: GET /api/groups/{id}/balances (cookie)
    A->>A: session → user → group_access row?
    A-->>B: 200, or 404 if not a member of this trip
```

- Passwords use scrypt (n=2¹⁴, r=8, p=1, 16-byte salt). Unknown emails are checked against a
  dummy hash, so timing does not reveal accounts.
- A session token is 32 random bytes. Only its SHA-256 is stored, and it expires after 30 days.
  Expired sessions are deleted at the next login. API clients can send `Authorization: Bearer <token>`.
- **Access**: a trip you have not joined answers **404**, so its existence is not revealed.
  Owner-only actions answer **403**: delete trip, remove member, new invite code, unlink someone else.
  An expense can be edited or deleted by the person who added it or by the owner.
- The invite code is 10 characters from an alphabet without look-alikes. Joining ignores case, spaces and dashes.
- "This is me" is a conditional update (`WHERE user_id IS NULL`), so two people can never claim
  the same member. Losing the race answers 409.

## Payment lifecycle

```mermaid
stateDiagram-v2
    [*] --> confirmed: recorded by the receiver<br/>(or the owner for an offline receiver)
    [*] --> pending: recorded by anyone else
    pending --> confirmed: receiver confirms
    pending --> rejected: receiver rejects ("not received")
    pending --> [*]: recorder or owner deletes
    rejected --> [*]: recorder or owner deletes
    confirmed --> [*]: only the owner deletes
```

Only `confirmed` payments change balances, the plan and the CSVs. A decision is final: deciding
twice answers 409. The UI shows "awaiting confirmation" on the plan and in the payments list.
The "You" card lists the confirmations waiting for you, including those an owner makes for
offline friends.

## Activity history

Every change writes one row in the same transaction: trip created, member
added/removed/claimed/unlinked, joined, invite changed, expense added/edited/deleted, payment
recorded/confirmed/rejected/deleted, demo loaded.

The summary is a plain sentence built on the server, for example "edited 'Dinner' 40.00 EUR, paid
by Asha → now 'Dinner' 44.00 EUR, paid by Asha". A failed request writes nothing. Times are sent
in UTC with their zone. The history endpoint reads only the access row and the activity rows
(3 queries).

## Request pipeline

1. **Request log middleware** (outermost): times the request and logs
   `method path status duration request_id`, never query strings, bodies or cookies. It returns `X-Request-ID`.
2. **Security headers middleware**: strict CSP (not on `/docs`, `/redoc`), nosniff, frame DENY,
   no-referrer, COOP, Permissions-Policy, and `Cache-Control: no-store` on `/api/`.
3. **Dependencies**: database session; current user (401); login rate limit (429).
4. **Router**: access check (404/403), validation (422), conflicts (409).

## Database migrations

Alembic revisions in `migrations/versions/`:

| Revision | Adds |
|---|---|
| 0001 initial schema | groups, members, expenses, expense shares, settlements |
| 0002 accounts | users, sessions, group_access, invite codes, member ↔ user link, expense creator |
| 0003 payment confirmation | settlement status, recorder, decider, decision time (existing payments: confirmed) |
| 0004 activity | activity table |

At startup `app/core/migrations.py` upgrades to head. A database made before migrations existed
is stamped `0001` first, so its data is kept. SQLite batch mode keeps AUTOINCREMENT when tables are
rebuilt. Tests check three things: a migrated schema equals the models, old data survives, and
every migration can be downgraded and re-applied.

## Performance

Collections load with `lazy="selectin"`, so every read endpoint runs a fixed number of queries
whatever the trip's size. Tests add expenses and payments and assert that the count does not change.
