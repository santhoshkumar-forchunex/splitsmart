# SplitSmart – Plan

SplitSmart is a web app where a group of friends records shared trip expenses and the app
works out who owes whom, with the fewest possible payments.

## 1. Features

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

## 2. Data model (SQLite via SQLAlchemy 2.0)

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

## 3. API endpoints (all JSON under `/api`, except CSV exports)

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

## 4. UI screens (one page, `static/index.html` + `app.js` + `styles.css`)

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

## 5. Settlement algorithm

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

## 6. Splitting rules (all in cents)

- **Equal**: `total // n` each; the leftover cents go 1 each to the first participants
  (ordered by member id). 100.00 / 3 → 33.34, 33.33, 33.33.
- **Exact**: amounts per member; the sum must be within 0.01 of the total. A 1-cent
  difference is absorbed by the largest share so the stored shares sum exactly to the total.
- **Percent**: percentages (max 2 decimals) must total 100 (±0.01). Shares use the
  largest-remainder method so they sum exactly to the total.
- Every participant and the payer must be members of the group; participants must be unique;
  amount > 0 with at most 2 decimals; exact amounts > 0; percents > 0 and ≤ 100 (members
  who owe nothing are simply left out of the split).

## 7. Test plan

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
