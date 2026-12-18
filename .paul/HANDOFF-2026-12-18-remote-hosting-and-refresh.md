---
description: "Handoff: research-half state after the 17-05 scoring batch; next is 17-10 (refresh buttons) and milestone v0.6 (any-device, remotely hosted console)"
type: Handoff
about: "Portfolio-Manager"
---

# Handoff, 2026-12-18: refresh buttons and the remote version

## Where things are

- **Research half (v0.3).** Phase 17 runs through 17-09 and the 17-05 dry run.
  - The `score-commentary` skill, its rubric and schema, and the `call-scorer` and `question-synthesist` agents are built and tested.
  - The first batch is applied: three Surveillance calls (4, 7 and 8 Dec), 34 answers as `proposed`, and 19 question syntheses in `data/processed/theme_scores/syntheses.jsonl`.
  - Everything is on `master` as of 2026-12-18.
- **Not yet shown on the page:** the syntheses. This is 17-05 Task 4: the sidebar Summary should show the latest synthesis per question. The 17-05 human checkpoint was passed by the user's "add those 34".
- **Not built:** 17-10, the refresh buttons. Design is in the roadmap entry. The first tool checks were done: `claude` 2.1.352 has `-p`, `--allowedTools`, `--permission-mode` and `--output-format`.
  - Suggested shape: a code-controlled job runner, `src/pipelines/regenerate_job.py`.
  - It builds packs for a scope (answer, answer from chosen sources, interviewee, question, theme, new calls) with `scoring_context.py`.
  - It runs one `claude -p` per pack with the `call-scorer` instructions (Read and Write only), up to three in parallel.
  - It then runs `apply_proposals.py --apply`, plus a new `--replace-approved` for user-requested regenerates, and the synthesists.
  - It writes a status JSON the page polls through `dcc.Interval`.
  - Buttons are disabled when `shutil.which("claude")` is empty.
- **Backlog:** 17 more unscored Surveillance episodes (24 Nov – 8 Dec). `python src/pipelines/scoring_context.py --list` shows them.

## The user's direction (2026-12-18)

- **Any device:** run from any device, analysis and decisions first, then orders. This is a second, remotely hosted version, also as practice in remote hosting with a Python back end.
- **Language and broker:** keep Python; JS only for an optional front end. Whether to stay on IBKR is open.
- **Scope:** milestone v0.6, Phase 20. Read `.paul/phases/20-remote-architecture/CONTEXT.md` first. Every vendor fact marked (verify) must be checked before a plan relies on it.

## Answers already given to the user

- **Refresh from a tablet:** the refresh button works from a tablet when the console runs on a machine with Claude Code logged in, and the tablet opens it over the network, e.g. Tailscale. An iPad cannot host the app itself.
- **IBKR:** its API needs TWS or IB Gateway running and logged in somewhere. The mobile apps expose no API, so remote orders mean an always-on VM (IB Gateway with IBC) or a REST broker.

## Rules that keep biting

- **Public repo.** No transcript or quote text in tracked files: commentary and packs are gitignored, and the ledger holds passage ids and offsets.
- **Comments.** Never delete them; write detailed kts-style comments (`CLAUDE.md`).
- **Master can move.** Other sessions push to `master`. Fetch and merge before pushing there, and tell the user.
- **Stale servers.** `pkill -f "scratchpad/scripts/run_app.py"` does not match a server started as `python3 scripts/run_app.py`. Kill by PID, or a stale server serves old code to the browser tests.
