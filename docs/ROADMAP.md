# Roadmap

What SplitSmart does not do yet, and what could come next. How the current features were chosen
is in [HISTORY.md](HISTORY.md) (phase 9).

## Current limitations

- **No email**: no verification, password reset or invite by email.
- **Membership management**: a member cannot leave a trip, the owner cannot remove someone's
  access, and ownership cannot be transferred.
- **Expenses need no approval**: any member can add one. History shows who did it.
- **Correcting a confirmed payment**: only the owner can delete it, and it is then recorded again.
  There is no "undo confirm".
- **One currency per trip**, with no conversion.
- **The exact settle-up search** covers up to 8 people with a balance. Larger groups get the greedy
  plan (at most n−1 payments).
- **Single server**: SQLite and the in-memory rate limit suit one process and small groups.
- **No lists are paged**: fine for trip-sized data.
- **CI has not run on GitHub yet**, because the repository has not been pushed.

## Next candidates

Ordered by value for a group of friends; effort is S, M or L.

| # | Idea | Why | Effort |
|---|---|---|---|
| 1 | Leave trip, remove access, transfer ownership | completes the sharing model | S |
| 2 | Email verification, password reset, invite by email | account recovery; closes the registration enumeration gap | M (needs a mail service) |
| 3 | Notifications ("Ben says he paid you") | people confirm faster | M (email or web push) |
| 4 | Expense approval or disputes | the same trust model for expenses as for payments | M |
| 5 | PostgreSQL, shared rate-limit store, Docker, HTTPS hosting | run as a real multi-user service | M |
| 6 | Multi-currency trips with stored exchange rates | international trips | L |
| 7 | Receipt photos | proof of spending | L (upload security, storage) |
| 8 | Offline-capable PWA | poor network while travelling | L |
| 9 | Backup / JSON export and import | data portability | M |
| 10 | Recurring expenses | flat-sharing use case | M |
