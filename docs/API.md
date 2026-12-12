# API reference

All endpoints are JSON under `/api`, except the CSV exports. The interactive docs are at
`/docs` (Swagger) and `/redoc` while the server runs, generated from the code.

## Authentication

Register or log in to get a session. The server sets an HttpOnly cookie `splitsmart_session`
(SameSite=Strict, 30 days), which the browser sends automatically. API clients can instead send
the returned token as `Authorization: Bearer <token>`.

Every `/api/groups…` and `/api/demo` endpoint needs a session.

```bash
curl -s -X POST localhost:8000/api/auth/register -H "Content-Type: application/json" \
  -d '{"email":"asha@example.com","name":"Asha","password":"a-long-password"}'
# → {"user": {"id": 1, "email": "asha@example.com", "name": "Asha"}, "token": "…"}
curl -s localhost:8000/api/groups -H "Authorization: Bearer <token>"
```

Login and registration are limited to 10 attempts per 5 minutes per client address. Over the
limit, the answer is 429 with a `Retry-After` header.

## Endpoints

### Accounts

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/auth/register` | `{email, name, password (8–128)}` | 201 `{user, token}`; 409 if the email exists |
| POST | `/api/auth/login` | `{email, password}` | 200 `{user, token}`; 401 "Invalid email or password." |
| POST | `/api/auth/logout` | – | 204, session deleted |
| GET | `/api/auth/me` | – | `{id, email, name}` |

### Trips, members and invites

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/groups` | any user | my trips with `role`, member and expense counts |
| POST | `/api/groups` | any user | `{name, currency, members[], my_name?}`; `my_name` links you to that member; you become owner |
| POST | `/api/groups/join` | any user | `{code}`; case, spaces and dashes are ignored; joining again is harmless |
| GET | `/api/groups/{gid}` | member | trip with members (`linked`, `is_me`), `role`, `invite_code`, `me_member_id` |
| DELETE | `/api/groups/{gid}` | owner | deletes the trip and everything in it |
| POST | `/api/groups/{gid}/invite` | owner | new invite code; the old one stops working |
| POST | `/api/groups/{gid}/members` | member | `{name, is_me?}` |
| POST | `/api/groups/{gid}/members/{mid}/claim` | member | "This is me"; 409 if already linked |
| DELETE | `/api/groups/{gid}/members/{mid}/claim` | that user or owner | "Not me" |
| DELETE | `/api/groups/{gid}/members/{mid}` | owner | 409 if the member is used by an expense or payment |

### Expenses

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/groups/{gid}/expenses` | member | newest first; each has `can_edit` |
| POST | `/api/groups/{gid}/expenses` | member | see the body below |
| GET | `/api/groups/{gid}/expenses/{eid}` | member | |
| PUT | `/api/groups/{gid}/expenses/{eid}` | creator or owner | full replace |
| DELETE | `/api/groups/{gid}/expenses/{eid}` | creator or owner | |

```json
{
  "description": "Dinner", "amount": "1500.00", "payer_id": 1, "date": "2026-01-10",
  "category": "food", "split_type": "percent",
  "splits": [{"member_id": 1, "percent": "50"}, {"member_id": 2, "percent": "50"}]
}
```

- `split_type` is `equal` (list the members), `exact` (each split has an `amount`) or
  `percent` (each split has a `percent`).
- `category` is one of `food`, `travel`, `stay`, `fun`, `other`.
- The response has `amount_cents`, `amount` and each share's `share_cents`, `share` and `percent`.

### Payments

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/groups/{gid}/settlements` | member | each has `status`, `recorded_by`, `decided_by`, `can_confirm`, `can_delete` |
| POST | `/api/groups/{gid}/settlements` | member | `{from_member_id, to_member_id, amount, date?, note?}`. Confirmed at once if you may confirm it, otherwise `pending` |
| POST | `/api/groups/{gid}/settlements/{sid}/confirm` | receiver (or owner for a receiver without an account) | 409 if not pending |
| POST | `/api/groups/{gid}/settlements/{sid}/reject` | same | "money not received" |
| DELETE | `/api/groups/{gid}/settlements/{sid}` | owner; or the recorder while pending/rejected | |

### Reports, history and demo

| Method | Path | Returns |
|---|---|---|
| GET | `/api/groups/{gid}/balances` | per member: paid, owed, confirmed payments sent/received, `net_cents`, `status`; `sum_cents` (always 0) |
| GET | `/api/groups/{gid}/settle-up` | `method` (`greedy`/`exact`), `payment_count`, `greedy_payment_count`, `exact_payment_count`, `payments[]` with `text` "A pays B 250.00" |
| GET | `/api/groups/{gid}/summary` | total, per person, by category, biggest spender |
| GET | `/api/groups/{gid}/export/balances.csv` | CSV download |
| GET | `/api/groups/{gid}/export/settle-up.csv` | CSV download |
| GET | `/api/groups/{gid}/activity?limit=100` | history, newest first (`limit` 1–500): `at` (UTC), `user_name`, `is_me`, `action`, `summary` |
| POST | `/api/demo` | creates "Goa 2026" owned by you (you are Diya); replaces your previous demo |
| GET | `/api/health` | no login needed. `{status, database, schema, expected_schema}`; 503 when the database fails or the schema is behind |

## Errors

Every error has a readable `detail` string, or for 422 a list of field errors.

| Status | Meaning | Example |
|---|---|---|
| 401 | not logged in | "Please log in." |
| 403 | logged in and a member, but not allowed | "Only the trip owner can delete the trip." |
| 404 | not found, or a trip you have not joined | "Group 7 not found." |
| 409 | conflict | duplicate member name; member still used; payment already decided |
| 422 | invalid input | splits do not add up; percentages do not total 100; payer not a member |
| 429 | too many login attempts | "Too many login attempts. Please try again in 5 minutes." |
| 503 | `/api/health` only: not ready | database unavailable, or schema behind the code |

Every response has an `X-Request-ID` header (yours is reused if it is 1–64 safe characters).
Quote it when reporting a problem; the server log has the same id.
