# Level 2 – Self-review

## Level 2 – Iteration 1 – Findings

I reviewed the Level 2 diff (`git diff 9fcf21b~1..HEAD`), the new screenshots and the concurrency paths.

| # | Area | Finding | Impact |
|---|---|---|---|
| 1 | Sessions | Expired sessions are never deleted, so the `sessions` table only grows (each login adds a row). | The database grows slowly; dead token hashes are kept with no purpose. |
| 2 | UI / invites | If someone opens an old or mistyped invite link and then logs in, the join fails, an error is shown, and **none of their own trips load**: the sidebar stays empty until they reload. | Confusing first experience for invited friends. |
| 3 | "This is me" | Two people pressing "This is me" on the same member at the same moment: both pass the check and the last write wins silently. One person pressing it on two members at once hits the unique constraint and gets a **500**. | Wrong person linked without notice; an unexplained server error. |
| 4 | Join | Two join requests from the same user at the same moment (double click, two tabs) hit `uq_access_group_user` and give a **500**. | Unexplained server error. |
| 5 | UI | Settle-up lines and the "You" card show amounts without thousands separators ("10672.90"), next to balances that have them ("10,672.90"). | Inconsistent; large amounts are harder to read. |
| 6 | UI (found by the new E2E test for #2) | After logout the login screen showed the "Create account" tab to a returning user, and the previous user's trip data stayed in the hidden page. | Wrong form for returning users; data of the last user left in the page on a shared computer. |

## Level 2 – Iteration 1 – Fixes and results

| # | Fix | Test |
|---|---|---|
| 1 | Each login deletes expired sessions (`app/auth.py`, `start_session`). | `test_expired_sessions_are_deleted_at_next_login`, `test_live_sessions_are_kept_at_login` |
| 2 | A failed invite join shows "Could not join with the invite link: …" and **still loads the user's trips** (`showApp`). | E2E `test_stale_invite_link_still_shows_my_trips` |
| 3 | "This is me" is a conditional `UPDATE … WHERE user_id IS NULL`. A lost race answers 409 "Ben was just linked to another account." and links nobody. A unique-constraint hit answers 409, not 500. | `test_claim_race_same_member`, `test_claim_race_two_members_same_user` (the race is simulated by patching the check). Writing the test showed that SQLite raises at the UPDATE, not at commit; the first fix only caught the commit. |
| 4 | A join that loses a race with the same user's other request is treated as already joined (200). | `test_join_race_same_user` |
| 5 | The UI formats plan and "You" amounts with `fmt()` (10,572.90). The API text is unchanged, so CSVs and the real check keep their format. | E2E checks "Meera pays Diya 10,572.90" |
| 6 | Logout reloads the page (nothing of the last user stays). The login screen opens on "Log in" when it appears, never switching a tab the user already picked. | E2E (same test): log-in form visible, no trip name in the page |

Results: **333 passed** (was 327), real check **93/93**, ruff clean.
