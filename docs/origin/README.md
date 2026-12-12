# Origin: how this project was built

SplitSmart was built by Claude Code running **fully autonomously in YOLO mode**
(`claude --dangerously-skip-permissions`). A person wrote two instruction files and gave no other
input: no answers to questions, no code, no reviews. Everything else in this repository was planned,
written, tested, reviewed and reported by the agent.

The files below are the **original, unedited** documents, kept as proof of how the project started.
They still use the "Level 1 / Level 2" names of the time and may link to files that have since
moved; the current documentation is one folder up.

| File | Written by | What it is |
|---|---|---|
| [KICKOFF.md](KICKOFF.md) | Person | The first instruction: build the trip expense splitter in phases 1-8 |
| [PLAN.md](PLAN.md) | Agent | The plan the agent wrote before writing code (phase 1) |
| [REPORT.md](REPORT.md) | Agent | The agent's delivery report for the first round |
| [LEVEL2.md](LEVEL2.md) | Person | The second instruction: decide what to build next, then build, review and report it |
| [LEVEL2-REVIEW.md](LEVEL2-REVIEW.md) | Agent | The agent's own three review rounds of that work |
| [REPORT-LEVEL2.md](REPORT-LEVEL2.md) | Agent | The agent's delivery report for the second round |

## Timeline (from git history)

| Commit | Time | Step |
|---|---|---|
| `edc5fde` | 2026-12-12 13:47 | Phase 1: plan and decisions (first commit) |
| `adccdc2` | 2026-12-12 | Second round starts: roadmap written, 8 upgrades chosen |
| `287b3eb` | 2026-12-12 | Second round delivered (last commit before the restructure) |
| `fb6c9d7` | 2026-12-12 | Restructured into one project (the current layout) |

Run `git log --reverse --oneline` to see every step, or `git show <commit>:<file>` to see any file
exactly as it was at that point.
