---
description: "Portfolio-Manager — milestone and phase structure"
type: Roadmap
about: "Portfolio-Manager"
---

# Roadmap: Portfolio-Manager

## Overview

The project moves in three arcs. First an accounting and attribution engine capable of saying what a
book actually earned and why (v0.1). Then the execution half — reading an IBKR account, valuing it in
base currency, turning target weights into acknowledged orders, and being able to say precisely what
happened to each one (v0.2). Finally the research half that feeds the allocator: theme extraction
from market commentary into scored tilts and conviction briefs (v0.3). Phase 10 was appended to
v0.2 on 2026-08-06: the execution half, once trustworthy, gets a web front end.

**v0.4 is the meat.** Everything before it builds machinery; v0.4 uses that machinery to answer the
question the project exists for: *does portfolio insurance actually pay, and how much of it does a
retail investor really need?* Phase 2 showed rebalancing crystallises realised P&L over one year and
one regime. v0.4 has to show something far stronger — that a hedge sleeve improved risk-adjusted
returns across MANY historical points and regimes; that parameters fitted on a backward window kept
working on the forward window that followed; and that the conclusion survives plausible scenarios
history has not yet produced.

## Milestones

| Version | Name | Phases | Status | Completed |
|---------|------|--------|--------|-----------|
| v0.1 | Accounting & attribution engine | 1-3 | ✅ Shipped | 2026-07-26 |
| v0.2 | Live execution against IBKR | 4-8, 10 | 🚧 In Progress | - |
| v0.3 | Research half — themes to tilts | 9, 17-19 | 🚧 In Progress | - |
| v0.4 | Does hedging actually work? | 11-15 | 📋 Planned | - |
| v0.5 | Strategy architecture consolidation | 16 | 📋 Planned | - |
| v0.6 | Any device: remotely hosted console | 20 | 📋 Planned (replanned 2027-01-02) | - |

> Phase 2 was reopened on 2026-08-23 for plans 02-02/02-03 (trade rationale). v0.1 stays shipped —
> the reopening adds reasoning on top of shipped accounting, it does not reverse it.

## Current Milestone

**v0.2 Live execution against IBKR** (v0.2.0)
Status: In progress
Phases: 3 of 6 complete (5, 6, 8) — 4 and 7 are reopened/in progress, 10 not started

Progress: [█████░░░░░] 50%

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with [INSERTED])

| Phase | Name | Plans | Status | Completed |
|-------|------|-------|--------|-----------|
| 1 | P&L accounting engine | 1 | Complete | 2026-08-01 |
| 2 | Rebalancing as realised P&L | 3 | In progress (reopened 2026-08-23) | - |
| 3 | Return attribution consolidation | 1 | Complete | 2026-07-26 |
| 4 | IBKR read path | 5 | In progress (reopened 2026-08-03) | - |
| 5 | Live multi-currency rebalancer | 1 | Complete | 2026-07-26 |
| 6 | Order verification & recovery | 2 | Complete | 2026-07-26 |
| 7 | Staged live verification runbook | 2 | In progress | - |
| 8 | Documentation hub | 1 | Complete | 2026-08-01 |
| 9 | Commentary ingestion & theme briefs | 3 | In progress (09-01, 09-02 complete 2026-12-14) | - |
| 10 | Deployment — web app | 4 | In progress (Track A done 2026-09-20; Track B: 10-02 Planning 2026-12-06; 10-07 planned 2026-12-07) | - |
| 11 | Long-history data foundation | 4 | In progress (1 of 4) | 11-01 complete 2026-09-20 |
| 12 | Option overlay engine | 2 (12-01 superseded into 16-02/16-03; 12-02 real IBKR option contracts) | In progress (12-02 complete 2026-12-06) | - |
| 13 | Walk-forward validation harness | 5 (13-01.1 COMPLETE, 13-01 COMPLETE, 13-02 planned, 13-03 TBD, 13-04 planned) | In progress (2 of 5) | 13-01 complete 2026-09-26 |
| 14 | Regime labelling and scenario guardrails | TBD | Not started | - |
| 15 | Conviction write-up — how much hedging is enough | TBD | Not started | - |
| 16 | Strategy architecture consolidation | 7 | In progress (16-02, 16-03 complete 2026-09-20) | - |
| 17 | Theme scoring console | 10 | In progress (17-01 to 17-04 complete 2026-12-14) | - |
| 18 | Views to weights | 3 | Not started (design written 2026-12-14) | - |
| 19 | Macro state | TBD | Pinned (user, 2026-12-14) | - |

## Phase Details

### Phase 1: P&L accounting engine

**Goal:** A reusable, multi-symbol, GUI-free accounting engine in `src/portutils/portfolio/`, with
`orders/kts.py` migrated to delegate to it.
**Depends on:** Nothing (first phase)
**Research:** Unlikely (internal refactor)

**Scope:**
- `fills.py`, `book.py`, `execution.py`, `ledger.py`, `rules.py`, `simulator.py`
- kts.py `sim_*` become property shims over `Book`
- Golden-fixture parity against `orders/replay_state.json`

**Plans:**
- [x] 01-01: Extract P&L accounting out of kts.py into `portutils.portfolio`

### Phase 2: Rebalancing as realised P&L

**Goal:** Treat rebalancing as the natural source of realised P&L, with a configurable asset
universe and a reproducible study.
**Depends on:** Phase 1 (the `Book` and `Fill` primitives)
**Research:** Unlikely

**Scope:**
- `ConstantMixRule`; `config/asset_universe.yaml` with roles and named portfolios
- Turnover extras, `performance.py` §7a fix
- `rebalance_study.py` + figures; `research/rebalance_realisation.py`

**Plans:**
- [x] 02-01: Rebalancing as the natural source of realised P&L
- [ ] 02-02: Trade rationale originates at the rule, rides `ctx` into an `Order`, exports as JSON
- [ ] 02-03: Hoverable trade plot, `run_books` call chain documented, `rebalance_study.md` written

**Reopened 2026-08-23.** 02-01 shipped the accounting; the offline path records no *reason* for any
trade. `PortfolioSimulator` calls `execute` with no `ctx` and `on_order=None`, so the `Order` ledger
and its `dummy_orders.json` serialization — both complete in `fills.py` — are reached only by
`orders/kts.py`. 02-02 connects them; 02-03 renders and documents the result.

### Phase 3: Return attribution consolidation

**Goal:** Move return attribution and return/weight definitions out of `viz/` into `analysis/`.
**Depends on:** Phase 2 (turnover and weight plumbing)
**Research:** Unlikely

**Scope:**
- Wide-matrix helpers to `returns.py`; `simulate_weights` and `ReturnAttribution` to `performance.py`
- `panel.attribution` reduced to a shim preserving the 5-tuple
- Comments merged and retained

**Plans:**
- [x] 03-01: Move return attribution out of `viz/` into `analysis/`

### Phase 4: IBKR read path

**Goal:** Connect the accounting engine to Interactive Brokers for everything that only reads.
**Depends on:** Phase 1 (accounting engine to sync into)
**Research:** Likely (IB contract resolution semantics)

**Scope:**
- `get_executions_data`, `ibkr_sync.py`, `backcast.py`, `log_positions.py`
- Non-US contract resolution: `contract_specs_from_portfolio`, partial success, `what_to_show`
- Backcast render gating with per-symbol verdicts

**Plans:**
- [x] 04-01: Connect the accounting engine to Interactive Brokers
- [x] 04-02: Fix `get_equity_data` hangs + rejects non-US holdings
- [x] 04-03: Render backcast cells regardless of verdict, marked per symbol
- [x] 04-04: UTC dash `ExecutionFilter.time`; the midnight-today executions ceiling documented; terminal cell runner
- [ ] 04-05: Executions client-id scoping, verified `ts` timezone semantics, transparent terminal debug path — scoped in `CONTEXT.md`, not yet planned

### Phase 5: Live multi-currency rebalancer

**Goal:** Target weights become real orders, valued in base currency, dry-run first.
**Depends on:** Phase 4 (contract specs and account snapshot)
**Research:** Unlikely

**Scope:**
- `con_id` threaded through order submission; `contract_specs` through `submit_rebalance_orders`
- Base-currency valuation via `marketValue`; universe = weights ∪ held
- Full diagnostic table

**Plans:**
- [x] 05-01: Multi-currency live rebalancer — dry-run first, then live

### Phase 6: Order verification & recovery

**Goal:** Be able to say precisely what happened to every submitted order, and recover from a bad
submission without reaching for the tool that caused it.
**Depends on:** Phase 5 (orders to verify)
**Research:** Unlikely

**Scope:**
- `wait_for_order_ack`, `cancel_order` / `cancel_all_orders`, `cancel_orders.py` pipeline
- Per-order verdicts, full message capture, values in the order table
- SMART routing via `primaryExchange`; untradeable-universe handling
- `orders/rebalance_live_debug.py` behind an `ARM_LIVE` gate

**Plans:**
- [x] 06-01: Orders vanish on submit — wait for acknowledgement, and be able to cancel
- [x] 06-02: SMART routing, held orders, and an untradeable universe

### Phase 7: Staged live verification runbook

**Goal:** Walk the whole stack against live TWS in a fixed order, each stage gated on the previous.
**Depends on:** Phase 6 (verdicts must be trustworthy before a live run)
**Research:** Unlikely

**Scope:**
- Attribution figures reviewed; `rebalance_realisation` §3–4 vs §7
- `log_positions.py` and `check_existing_port.py` run against TWS
- `rebalance_live --dry-run`, then `--live` on explicit approval of the dry-run table
- Post-trade `log_positions.py` re-run

**Plans:**
- [x] 07-01: Cell-label banners in `check_existing_port.py`
- [ ] 07-02: Staged verification runbook — attribution → IBKR read → order submission

### Phase 8: Documentation hub

**Goal:** A root README that is a hub, and one doc per area beneath it.
**Depends on:** Phases 1-6 (documents what they built)
**Research:** Unlikely

**Scope:**
- README hub with corrected tree and a "where do I look for X" table
- `EXECUTION_STACK.md`; 10 folder-level READMEs
- Merge plans folded in, then archived and gitignored

**Plans:**
- [x] 08-01: A README that is a hub, and one doc per area beneath it

### Phase 9: Commentary ingestion & theme briefs

**Milestone:** v0.3 Research half — themes to tilts. Restructured 2026-12-14 (user: every research
plan becomes a PAUL phase): the old single Phase 9 "Research half — themes to tilts" is split into
Phases 9, 17, 18 and 19. Phase 9 keeps its number and now covers getting commentary IN; scoring,
weights and the macro state are 17, 18 and 19. Like v0.2's (4-8, 10), the range is non-contiguous by
choice: 10-16 were already claimed.
**Goal:** Market commentary arrives systematically (RSS and API, never browser scraping), cleaned
into dated Markdown under `data/raw/commentary/` (gitignored: third-party text, public repo), and is
summarised into theme briefs.
**Depends on:** Nothing

**Scope:**
- Podcast RSS + transcripts: Bloomberg Surveillance (feed transcripts, `daily_pair` selection),
  Morgan Stanley Thoughts on the Market (show-notes transcripts), Goldman Sachs The Markets
  (faster-whisper via ffmpeg decode)
- Newsletters (Reuters Morning Bid, Daily Briefing): by hand through the Gmail connector until
  09-03 scripts it
- Theme briefs and the current-view hub in `research/themes/`

**Plans:**
- [x] 09-01: Podcast transcript pipeline — `ingestion/podcasts.py`, `ingestion/transcribe.py`,
  `pipelines/ingest_podcasts.py`, `config/sources.yaml` (87adeb8, ee5e429; 20-episode Surveillance backfill 2026-12-14)
- [x] 09-02: Current-view hub and six theme briefs (576699a)
- [ ] 09-03: Scripted Gmail ingestion — design: `phases/09-commentary-ingestion/09-03-gmail-design.md`

### Phase 17: Theme scoring console

**Milestone:** v0.3
**Goal:** An interview-style page (Junior.ai's tracker, transposed): questions (themes, sub-themes)
as rows, commentator x call as columns, −100..+100 scores backed by verified quotes, approved by
the user.
**Depends on:** Phase 9 (the commentary it scores)
**Scoping doc:** `.paul/phases/17-theme-scoring-console/CONTEXT.md` (moved from `.claude/plans/`
2026-12-14, with its Progress Log and Decisions); page spec `app/research_pages.md`

**Plans:**
- [x] 17-01: Passages, append-only score ledger, hand-seeded scores, `/themes` grid with hover
  quotes (4fdd4b8)
- [x] 17-02: Junior-style sidebar, View source drawer, `/calls` tracker and `/call` page
  (ed646eb, e9d7a3b, 46d808b)
- [x] 17-03: Frequency charts — score histogram + KDE; implied returns mapped quantile-wise
  onto bear / base / bull anchors (a542324)
- [x] 17-04: Offline playground — the page exported as one self-contained HTML file with local
  edits and an edits export (`pipelines/export_perspectives_html.py`)
- [x] 17-08: Score distribution build-out (centre, confidence-weighted centre, spread, stacked
  approved / proposed bars, rug, over-time view); implied returns folded beneath it; level
  targets converted to returns from the call-date level and from today's
  (`research/targets.py`, `fetch_reference_levels.py`, `config/outcome_references.yaml`)
- [x] 17-09: Grid usability — drag-resize (pointer events, works on iPad), sort and filter on
  every row, median summaries, who-is-in-each-bar, converted targets shown as returns on the
  Bear / Base / Bull rows; `import_playground_edits.py` brings playground edits into the ledger
- [ ] 17-05: AI score proposals as a Claude Code SKILL run on the user's subscription. PLAN created
  2026-12-14 (`phases/17-theme-scoring-console/17-05-PLAN.md`): one scorer subagent per call with
  peer END scores in its context, scripted checks before anything is appended, distributions
  left to code, and one synthesis agent per changed question after the batch (`claude -p` for headless runs).
  The direct Claude API pipeline (structured outputs, Batch API, cached rubric) is PINNED
  (user, 2026-12-14) until a separate API account is worth it. Status `proposed` until approved
- [ ] 17-10: Regenerate buttons on the Themes page (user, 2026-12-15, like Junior's refresh). Scopes:
  one answer (optionally "re-score from these sources": the passages ticked with the gear),
  one interviewee in a call, one question across calls, one theme, or "score new calls". The
  local console starts `claude -p "/score-commentary ..."` as a background process on the
  machine's Claude login (no API key), shows progress, and the result lands as `proposed`
  rows. A regenerate the user asks for may supersede an approved answer (kept in history).
  Disabled where no Claude Code login exists (e.g. the Render deployment)
- [ ] 17-13: Score December's remaining calls (48 podcasts, about 21 minutes) and chosen Reuters articles.
  PLAN created 2026-12-24 (`phases/17-theme-scoring-console/17-13-PLAN.md`); all December podcasts scored 2026-12-25, choice of Reuters articles still open
- [x] 17-14: Every call in the table (user, 2026-12-24): unscored columns, the table's own menu, "In table"
  ticks and Score buttons on the Calls page, refresh on empty cells, individual episodes on Add calls,
  vault transcript and Reuters article imports, long jobs saved in batches (built, uncommitted)
- [x] 17-15: Cheaper scoring (user, 2026-12-25): Opus by default with Sonnet chosen per job, a shorter peer list
  that keeps every score, and a usage estimate before any job starts (`phases/17-theme-scoring-console/17-15-PLAN.md`)
- [ ] 17-06: Score the backlog (20 Surveillance episodes 24 Nov – 8 Dec) and name hosts
- [ ] 17-07: Queue and filters — new documents queue up; accepting all clears them

### Phase 18: Views to weights

**Milestone:** v0.3
**Goal:** Approved scores and stated numbers become posterior return distributions per exposure,
then tilts the allocator consumes.
**Depends on:** Phase 17 (the ledger as evidence rows); Phase 2 (the allocator consumes weights)
**Scoping doc:** `.paul/phases/18-views-to-weights/CONTEXT.md`; maths `MATHS.md` beside it

**Plans:**
- [ ] 18-01: Bayesian best estimates — closed-form posterior of each question's expected return
  from the imputed intervals; mixture / sampled posterior where answers are bimodal
- [ ] 18-02: Black–Litterman and scenario-weight tilts from those posteriors
- [ ] 18-03: Wire tilts into the allocator; conviction write-ups in `research/conviction/`

### Phase 19: Macro state

**Milestone:** v0.3
**Status:** Pinned by the user 2026-12-14 — design only until unpinned.
**Goal:** Quant macro and price data (realised returns, fundamentals, regime state) as a prior the
commentary views update.
**Scoping doc:** `.paul/phases/19-macro-state/CONTEXT.md`

**Plans:**
- [ ] 19-01: To be defined during `/paul:plan`, once unpinned

### Phase 10: Deployment — web app

**Goal:** A browser front end over the execution stack: a dashboard of positions, P&L and attribution,
plus a gated control for the live rebalancer.
**Research:** Likely for Track B (secret handling, how the approval gate re-expresses in a browser).
Unlikely for Track A — the hosting question is answered below.

**Split into two tracks, 2026-08-31.** The two halves have opposite hosting constraints and
opposite dependencies, and bundling them gated a zero-risk showcase behind a live-trading
runbook it has nothing to do with.

*Track A — static showcase. No secrets, no TWS, no server. Depends on nothing.*
- [x] 10-01: Pre-rendered Plotly figures published as a static site
  **Complete 2026-09-20** (`10-01-SUMMARY.md`): `docs/index.html` is now the option-probe
  write-up rendered whole, with its five figures interactive and inline at the findings they
  belong to — 366 KB, no server, no CDN, no build step. `src/pipelines/build_report.py` is
  generic (a write-up path + a {heading: figure} map) and RAISES if a mapped heading no longer
  matches. Still owed, unchanged by this plan: the same treatment for the `PanelBuilder` /
  `_build_level_figure` figures, and enabling Pages in repository settings.

**Seeded 2026-08-31, ahead of the plan.** The whole pattern now exists end to end, on the
option-probe figures rather than on `PanelBuilder`'s: `src/pipelines/option_probe_figures.py`
holds the builders and a `main()` that stamps `theme.apply_export_theme` and writes four
figures plus a generated `index.html` to `docs/`, with `include_plotlyjs="directory"`.
`docs/` was chosen over `outputs/` because `outputs/` is gitignored (`.gitignore:37`) and a
published page has to be committed — and because Pages serves `docs/` off the default branch
with no workflow, which matters since `.github/` has none. `docs/README.md` documents the
regeneration command and the trade-off. Measured cost of the `directory` choice: the shared
`plotly.min.js` is **4.1 MB committed once**, with each figure 24-107 KB on top;
`include_plotlyjs="cdn"` is a one-word change taking `docs/` to ~270 KB if that is judged too
heavy. What 10-01 still owes: the same treatment for the `PanelBuilder` /
`_build_level_figure` figures, and enabling Pages in repository settings (a settings change,
not a code change).

**Scope:**
- A pipeline under `src/pipelines/` that renders the existing figure builders to HTML and
  writes the result to a published directory
- `include_plotlyjs="directory"` so `plotly.min.js` is emitted ONCE beside the pages and every
  figure references that single copy, rather than inlining ~3MB per figure
- Figures sourced from the EXISTING builders — `PanelBuilder` (`viz/panel.py`) and
  `_build_level_figure` (`viz/dash_timeseries_app.py:637`). Neither needs rewriting: the
  figure layer is already separate from the Dash layer, which only wraps it
  (`LevelDashApp`, `dash_timeseries_app.py:1041`)
- Server-free interactivity kept deliberately: hover, zoom, pan, legend toggle, range sliders,
  `updatemenus` dropdowns and animation frames are all client-side. `PanelBuilder`'s
  `animation_indices` / `add_in_frames` / `play_button` survive unchanged, and
  `_build_level_figure_with_plotly_mode_buttons` (`dash_timeseries_app.py:898`) is already the
  `updatemenus` pattern that replaces most simple callbacks

**Added 2026-09-20 — a narrative REPORT page, not just a figure index.** What `docs/` serves
today is five standalone figure pages plus a link list. The user wants one static HTML page
carrying the `research/option_overlay_probe.md` write-up WITH the figures inline between the
sections they belong to — the findings, the pricing call-chain section, the caveats and the
scoped-but-unbuilt next steps — so the page stands on its own as the project's first public
piece of analysis. Requirements:
- One page, figures embedded in narrative order, sharing the single vendored `plotly.min.js`
- Prose sourced FROM the write-up rather than retyped, so the two cannot drift (the same
  one-implementation rule the figure builders already follow); a Markdown -> HTML step is
  needed, and it must not add a build system or a runtime dependency the repo does not have
- Same `theme.py` palette as the figures and the existing index
- The existing per-figure pages stay: they are what the write-up's links point at
This is 10-01's scope, not the option phase's — the option work produces the content, Track A
publishes it. **DONE 2026-09-20.**

**Two things the published page still needs, neither of them code in this repo's sense:**
- `GITHUB_BRANCH` in `build_report.py` is `feat/16-option-instruments`. On merge it must
  become `master`, or every source link on the page 404s.
- GitHub Pages has to be ENABLED in repository settings for `docs/` on the default branch.

*Track B — local portfolio console. Server, TWS reachability, run on the user's own machine.*
**Depends on:** Phase 7 (the runbook must prove the stack before a browser is allowed to drive it)
for 10-04 only; 10-02 and 10-03 are read-only and can start now. 10-03's hedge view also leans on
Phase 12/16's option rules (`strategies/rules/options.py`), which already exist.

**Re-scoped 2026-12-05 from a single plan to three.** The user wants a web-based successor to the
Tkinter approach (`orders/kts.py`): a locally hosted page, launched by hand, that shows the
analysis built ON TOP of IBKR and the logic of the automatic rebalancing and hedging, rather than
re-implementing what IBKR's own platform already does. Track A stays static and separate: the
published research pages are not touched by this track.

- [x] 10-02: **COMPLETE 2026-12-06** (`10-02-SUMMARY.md`). **PLAN created 2026-12-06, re-scoped to the console FRONT END** from the user's sketch:
  sleeve chart (own period, rebased at start), themed watch list (right; per-theme roll-ups,
  click/drag re-theming into `config/theme_overrides.yaml`), suggested orders with a reasoning
  page (dummy content). Data = last price pull + Refresh; the live feed below moves to a later
  plan. Original text: Console shell and live read-only state. One long-lived TWS connection
  (`portutils.ingestion`) in a background thread feeding an in-process state cache; pages read
  the cache on a `dcc.Interval`. Overall portfolio performance, positions, realised/unrealised
  P&L (`portfolio.Book` via `ibkr_sync`) and return attribution (`analysis`). Bound to
  `127.0.0.1` only.
- [ ] 10-02.1: Saved chart views, Compare mode, watch-list tick boxes (✓/−) that add or remove
  instruments as overlay LINES, symbol focus. PLAN created 2026-12-06 from 10-02 checkpoint feedback.
- [ ] 10-02.2: Portfolio library (built-in vectors, user target-weight portfolios, weight-path
  files for the personal portfolio), a portfolio picker per view, and a ⚙ Strategy panel that re-runs
  a constant-mix strategy with other weights and rebalance frequencies. PLAN created 2026-12-06.
- [ ] 10-03: Forward view of rebalancing and hedging. The dry-run rebalance table for the next
  rebalance date ("tomorrow's orders") with each trade's rationale (Phase 2's 02-02 channel), and
  a hedge status panel: current put legs, marks and implied vol, the next roll or reopen date
  from `RollCalendar`, and the conditions that would fire it ("next leg on <date>, or earlier if
  IV falls below <level>"). Needs a pure function in `strategies/` that evaluates a rule's
  pending triggers against current state without placing anything, so the console and the
  simulator read the same logic.
- [ ] 10-05: Put-hedge return attribution on the console. **PLAN created 2026-12-06** at
  `phases/10-deployment-web-app/10-05-PLAN.md` (depends on 10-02 and 13-04). A put sleeve from
  `config/hedge_book.yaml` (e.g. a premium budget split across QQQ and SMH puts) drawn as its own
  band in the stacked attribution chart, marked from real IBKR put closes where 13-04 cached them and
  synthetic v2 prices elsewhere, with a per-leg spot / skew / vol / time breakdown.
- [ ] 10-06: Personal execution traceback, trade markers and GBP realised/unrealised P&L.
  PLAN created 2026-12-06 at `phases/10-deployment-web-app/10-06-PLAN.md`; not applied.
  Immediate personal cash-invested view and chart expansion/resizing implemented separately
  under the direct request; this does not establish actual portfolio return comparison.
- [ ] 10-07: One saved record set for every run (orders.json, fills.csv, totals.csv, one day x
  symbol CSV per measure, run.json), console P&L from real fills rather than weight changes, and
  money-weighted returns (Modified Dietz path, exact IRR headline) as the default % basis with
  Gross and Time-weighted selectable. PLAN created 2026-12-07 at
  `phases/10-deployment-web-app/10-07-PLAN.md`. APPLIED 2026-12-07, at its human-verify checkpoint.
  Takes over 10-06 AC-3.
- [ ] 10-08: Real suggested orders for a target book (Trading 212 pie x 0.95 plus a 5% put hedge,
  1% SPY / 2% QQQ / 2% SMH, strike nearest 0.85 x spot, quarterly expiries, daily rebalance) and a
  persistent paper-account order log shown as a saved portfolio. PLAN created 2026-12-07 at
  `phases/10-deployment-web-app/10-08-PLAN.md`; decisions taken (pie pasted, premium budget). Revised
  2026-12-07: sends automatically to paper TWS when reachable, market orders one hour after each
  market's open (good-after-time), once per day. APPLIED 2026-12-07, at its human-verify checkpoint;
  40 paper orders working for the 8 Dec open.
- [ ] 10-09: Edit / cancel / add-from-watch-list / Execute now on the suggested-orders panel, targets
  entered as % after rebalancing with a remaining-weight check. PLAN created 2026-12-07 at
  `phases/10-deployment-web-app/10-09-PLAN.md`. Replaces 10-04's approval gate (gates removed for paper).
  APPLIED 2026-12-07, at its human-verify checkpoint.
- [ ] 10-04: Order control behind an explicit approval gate. Execute a proposed rebalance or
  hedge leg, plus a simple manual buy/sell ticket, all through `OrderApp` with the same five
  safety gates as `rebalance_live.py`, and every action written to `outputs/live/`. Full order
  entry stays in IBKR.
- [ ] 10-11: Static console snapshot (user, 2026-12-14). The console as one self-contained HTML
  page, like the theme playground: cached prices, model-portfolio paths, attribution and the
  watch list baked in as JSON, charts drawn client-side, so it opens on any device with no
  server. The personal portfolio stays OUT (public repo; and it needs the live IBKR read).
  Interactions that only rearrange cached data (ranges, chart modes, theme / ticker views,
  saved model portfolios) carry over; anything that calls IBKR or writes orders does not.
  Builds on 10-01's static-export pattern.

**Recommended stack (2026-12-05):** Dash, locally hosted, before considering a JavaScript
front end. Reasons: every figure builder, the accounting engine and the IBKR client are Python
already, so Dash runs them in-process with no API layer to build; `app/` is already a Dash
multi-page scaffold; and multi-page layouts, tabs and pop-out panels cover what the Tkinter
pop-out windows did. Revisit FastAPI plus a React front end only if Dash's callback model
becomes the bottleneck (many independent live widgets). The Render deployment in `Procfile`
does not suit this track: it would need TWS reachable from the internet and secrets on a host,
and nothing here needs to be public.

**How the pieces fit (settled 2026-12-05, keep this visible):**

```
browser  ──HTTP──▶  Werkzeug dev server (app.run)  ──calls──▶  Flask app (WSGI callable)
                    listens on 127.0.0.1:8050                   built inside dash.Dash, exposed as app.server
                                                                  │  Dash callbacks are plain Python here
                                                                  ▼
                                               portutils (Book, analysis, strategies, OrderApp)
                                                                  │  ibapi socket
                                                                  ▼
                                               TWS / IB Gateway on 127.0.0.1:7497 (paper) / 7496 (live)
```

- Dash is a framework built on Flask: `dash.Dash(__name__)` builds a Flask app internally and
  exposes it as `app.server`. Flask is the application object, not the thing listening on the
  port. Locally, Werkzeug's dev server (started by `app.run()`) listens; that is a server
  process, but not a remote one, so no vendor (Render) is needed. On Windows the
  production-grade listener would be Waitress, not Gunicorn (Linux only); neither is needed for
  one local user.
- Plotly builds the figures in Python; Dash's `dcc.Graph` (React) draws them in the browser and
  callbacks regenerate them when a control changes.
- Sending orders needs no extra layer. A Dash button fires a callback, the callback is ordinary
  Python in the server process, and it calls `portutils.ingestion` (`OrderApp`), which writes to
  the TWS socket. Two cautions: ONE shared TWS connection (its reader thread) for the whole
  process, not one per callback, and a lock around order placement because the dev server
  handles requests on several threads.
- FastAPI is NOT used. It is a different framework (ASGI, not built on Flask) for JSON APIs with
  no user interface of its own, so choosing it means also building a separate front end. Dash
  already covers both halves, and the two do not combine naturally.
- The Quant Guild intro dashboard the user compared against (2026-12-05) is plain Flask plus
  Jinja templates plus Plotly, without Dash: one request, one rendered page, no live refresh.
  Same base, but Dash gives live updates and controls without hand-written JavaScript.

**Run settings, all plans in Track B:** `app.run(host="127.0.0.1", port=8050, debug=False)`.
Debug stays OFF throughout, because the debugger exposes an in-browser code console and order
buttons arrive early. `127.0.0.1` is the loopback address: only this machine can connect. The
console and TWS share the address but never a port (8050 versus 7497/7496); binding to
`0.0.0.0` would expose the console to the local network and is not done.

**Later, not planned:** reaching the console from a phone via an always-on machine (e.g. a Mac
mini) needs authentication and an encrypted channel first; a private VPN such as Tailscale is
preferred to opening a port to the internet.

**10-02 analytics checklist** (from the Quant Guild intro dashboard, 2026-12-05): CAPM alpha and
beta against SPY, Fama-French 3- and 5-factor regressions, rolling factor attribution, and
headline cards for Sharpe, Sortino, CAGR, volatility and max drawdown. Build on
`analysis/factor_analysis.py` and `analysis/performance.py` rather than re-deriving.

**Scope:**
- Dashboard over LIVE positions, P&L split and attribution — as opposed to Track A's rendered snapshot
- Forward-looking rebalance and hedge view: what the rules will do next, and when
- Live-rebalancer and hedge control behind an explicit approval gate — the dry-run table re-derived for a browser
- Hosting: local only (`127.0.0.1`). Static hosting IS ruled out here: no TWS reachability.
  `gunicorn` is already a declared dependency if remote hosting is ever reconsidered

**Hosting, settled for Track A (2026-08-31).** Static hosting was previously written off for
the whole phase. That is correct for Track B and wrong for Track A. Dash itself has no static
export and will not get one — it is Flask, and its callbacks are HTTP POSTs to
`/_dash-update-component`, so no server means no callbacks. But a Dash app is not the only way
to publish a Plotly figure: `fig.write_html` produces a fully interactive page with no runtime
at all. What Track A cannot do is anything requiring Python at request time — live IBKR reads,
secrets, the rebalancer control. That is exactly the Track B list.

**Naming footgun:** HoloViz **Panel** does have a Pyodide static export; **Dash** does not.
This repo's `viz/panel.py` is neither — it is a local `PanelBuilder` class. Do not conflate the
three when researching 10-01.

**Numbering note:** appended as 10 rather than 9 because 9 was already claimed by the v0.3 research
phase. v0.2 is therefore a non-contiguous range (4-8, 10) by choice — see the 2026-08-06 decision.
The Track A/B split adds a plan, not a phase, so the v0.2 denominator is unchanged.

## Milestone v0.4: Does hedging actually work?

**The claim to be defended:** a small set of hedge and diversification structures sustainably improve
risk-adjusted returns — demonstrably in the past, across multiple regimes; demonstrably out-of-sample,
in that parameters fitted on a backward window kept working on the forward window that followed; and
plausibly forward, under scenarios that have not yet occurred but are economically coherent.

The mechanism under test is the one Phase 2 established: a hedge leg that rallies into an equity
drawdown is SOLD into that rally by the rebalance, generating cash that is redeployed into the fallen
growth leg near the trough. v0.4 asks whether that mechanic survives contact with history.

**Two findings from the 2026-08-24 survey shape the phase order:**

1. **The data cannot support the claim yet.** Every cached panel is 250 rows spanning
   2025-07-28 to 2026-07-24 — one year, one regime. The thesis needs 2000, 2008, 2020 and 2022 at
   minimum. This blocks everything, hence Phase 11 first.
2. **The codebase has no options.** `strike`, `secType="OPT"`, `right` and `expiry` appear nowhere in
   `src/portutils/`. The rolling collar of the Obsidian hedge catalogue is a new subsystem, not an
   extension of the weight-based rules.

Reusable as-is: `QuantileRiskControlGrid` already runs Cartesian parameter sweeps, and
`PerformanceSummary` / `PerformanceCompare` already compute risk-adjusted metrics. The walk-forward
harness wraps these rather than replacing them.

### Phase 11: Long-history data foundation

**Goal:** Decades of index, hedge-proxy and volatility history, cached reproducibly with documented
provenance and known gaps.
**Depends on:** Nothing new (extends the Phase 4 read path)
**Research:** Likely (how far back IBKR actually serves, and what free sources fill the gap)

**Scope:**
- Multi-request pagination past IBKR's per-request duration ceiling
- A `yfinance` fallback path (already a declared dependency, currently unused) for history IBKR
  will not serve, with provenance recorded per series
- A long-history cache under `data/processed/`, plus a coverage report naming every gap
- Whether an option-implied vol surface is obtainable at all, or whether Phase 12 must synthesise
  from realised/VIX vol — answered with evidence, not assumed
- **Ragged-history loading in `PanelBuilder` AND in `cache_prices.py`** — see the blocker below
- **An IBKR message reference** — the codes to expect, grouped, keyed by code

**Starting position, measured 2026-08-31** (full inventory in
`.paul/phases/11-long-history-data/CONTEXT.md`): three parquets and 27 CSVs, none reaching
beyond one year. There is **no SPX series at all** — S&P exposure exists only as SPY, whose
earliest bar anywhere in `data/` is 2025-04-14 — and **no NDX or QQQ series of any kind**.
`data/reference/` is empty. The index leg the milestone rests on is therefore ~1 year deep,
and the second index leg does not exist yet.

**Plans:**
- [x] 11-01: Reach back decades — paginated IBKR history, free-source fallback, coverage report,
  ragged-history loading and the rebase anchor policy (Task 4). **COMPLETE 2026-09-20** — loop
  closed (SUMMARY at `phases/11-long-history-data/11-01-SUMMARY.md`). All 6 ACs pass; 15 new
  offline tests in `tests/test_history.py`; full suite 182 passed with the one known `ARM_LIVE`
  failure. Probe finding: **no pagination ceiling exists** for daily bars — SPY returns
  1993-02-01 in a single request, QQQ 1999-03-11, so `ibkr-primary` was chosen at the checkpoint
  and yfinance kept only as a documented fallback. Real `OPTION_IMPLIED_VOLATILITY` history
  reaches 2006-01-09, which is what Phase 13's v2 pricing now rests on. The ragged-truncation
  defect was fixed at BOTH sites. Wrote `data/processed/prices_long_history.parquet`,
  `provenance_long_history.csv` and `COVERAGE.md` (2008/2020/2022 COVERED; one named gap,
  2001-09-10 to 2001-09-17, the post-9/11 closure)
- [ ] 11-04: Longer price and volatility history from free sources. **Task 1 done 2026-12-26** (SPY from 1885, implied volatility from 1986). Next: map VIX to SPY implied volatility, then OptionsDX. Comes before 11-03. Handoff: `.paul/HANDOFF-2026-12-26-longer-data-history.md`
- [ ] 11-03: The put hedge on 1990 to 2005, from VIX mapped to SPY implied volatility, as a test of rules already fixed. **Draft 2026-12-26, awaiting approval**, at `phases/11-long-history-data/11-03-PLAN.md`
- [ ] 11-02: IBKR message reference — the error and notice codes to expect, grouped and keyed by code

**BLOCKER found 2026-08-31, and it belongs in 11-01 rather than a later viz phase.**
`PanelBuilder._load` (`viz/panel.py:165-167`) ends with:

```python
df_all = df_all[df_all.index >= self.start_date].copy()
df_all.ffill(inplace=True)
df_all.dropna(inplace=True)
```

An outer join followed by `ffill` then `dropna` truncates the WHOLE panel to the latest
first-bar across all tickers. Load a 1990 VIX series beside a 2006 KMLM series and 1990-2006
is silently dropped for every symbol — the only `print` in `_load` fires on a load exception,
not on truncation. This directly defeats the phase goal and would let `COVERAGE.md` claim 1990
while every plot starts in 2006.

**TWO SITES, not one — found 2026-08-31 during the Phase 11 survey.** `_tidy`
(`src/pipelines/cache_prices.py:45`) ends at `:55` with

```python
out = out.astype(float).ffill().dropna(how="any")
```

which is the identical defect one layer EARLIER, in the code that writes the parquet. A
SPY-from-1993 series cached beside a QQQ-from-1999 series is truncated to 1999 **in the file
itself**, before `PanelBuilder` is constructed and before `COVERAGE.md` is generated — so
fixing only the viz loader bakes the loss into the very file the coverage report describes.
`_tidy`'s own comment is correct about why it exists ("the sim must never mark a leg at a
made-up price"): right for a simulator frame, wrong for a coverage frame. The two are not the
same frame.

The compatibility argument differs by site. `panel.py` is read by existing figures, so the
opt-in default below is required there. `cache_prices.py` writes NEW files under NEW tags, so
a long-history tag has no existing reader to regress and ragged retention can simply be the
behaviour for new panels — subject to re-running an existing tag still reproducing its bytes.

**Fix, decided 2026-08-31 — written up as 11-01 Task 4, with AC-6: keep the current behaviour
as the default, add an opt-in mode.**
The existing `ffill` + `dropna` stays the default so no current caller changes behaviour and
no existing figure moves. A new opt-in loading mode retains series with non-overlapping
windows, leaving each series NaN outside its own coverage rather than truncating the panel.
It must work for BOTH price levels and returns series, since the derived-frame wrappers
(`_normalise`, `_pct_returns`, `_daily_returns`, `_log_returns`, `panel.py:187-211`) all run
off the same frame — a rebase or a first-difference on a ragged frame must anchor to each
series' own first observation, not to the panel's.

**Visualisation utilities — the two that exist, and which one owns this.** `PanelBuilder`
(`viz/panel.py`) and `LevelDashApp` (`viz/dash_timeseries_app.py`). Ragged-history inspection
belongs in `PanelBuilder`, since it needs no Dash process — `make_panel_subplots`
(`panel.py:276`) is the entry point. No third utility is needed; the gap was the loader, not
the chart.

**IBKR message reference (11-02).** No such document exists anywhere in the repo today. It
should record the taxonomy the code ALREADY implements rather than invent a parallel one:
`_ADVISORY_ORDER_CODES = {399}` (`ingestion/ibkr_requests.py:445`), the connection-noise filter
`(2104, 2106, 2158, 2176)` (`:820`), the `errorCode >= 2100` advisory threshold (`:859`), and
the three-way `req_messages` / `req_notices` / `req_errors` split. That is an
**advisory-versus-terminal** axis. The grouping requested — account permissions including
geography, IBKR or subscription limits, instrument-level limits (no data at all / not beyond a
date / not at that frequency / not tradeable), and orders versus data — is a **cause** axis.
Both are useful and orthogonal, so the document is keyed by code and carries both as columns.
STATE.md's accumulated context already seeds it: 10314, 2174, and the PRIIPs/KID
client-eligibility rejection. 11-01 Task 1 already captures the verbatim ceiling error text;
11-02 turns that one-off probe output into a standing reference.

### Phase 12: Option overlay engine

**Goal:** The hedge structures of the Obsidian catalogue as executable rules: strike selection,
pricing, theta, and the roll calendar.
**Depends on:** Phase 11 (nothing can be priced without vol history)
**Research:** Likely (skew modelling, roll conventions)

**Scope:**
- Protective put, put spread, rolling collar — the catalogue's three costed structures
- 63-day reset with strikes re-struck to period start, per `How to roll a put hedge`
- Rules that plug into the existing `RebalanceRule.propose` contract so the Phase 2 simulator
  accounts them unchanged

**Plans:**
- [ ] 12-01: Option overlay engine — OptionLeg pricing, roll calendar, ProtectivePut / PutSpread / RollingCollar rules

**Superseded 2026-08-26.** 12-01 is now the option **economics specification**, not a build
plan. Phase 16 groups code by stage, which splits its content three ways: `OptionLeg` into
`strategies/instruments/options.py` (16-02), `RollCalendar` into `strategies/schedule.py`
(16-02), and the three rules into `strategies/rules/options.py` (16-03). A synthetic
contract is a kind of instrument, not a kind of option strategy.

Every economics decision in 12-01 — European pricing with the discounted intrinsic floor,
the bar-based roll, collar redeployment, strike-dependent IV, the floor 0.90 / cap 1.28
parameters — is carried across verbatim. Phase 12 is complete when 16-02 and 16-03 land.

**Partially discharged 2026-08-31.** The vol surface and the European put — the two pieces of
12-01 that were only ever inline code blocks in the plan — are now real modules under
`src/portutils/strategies/instruments/`, verified against 12-01's own quoted numbers by
`research/option_overlay_probe.py`. That probe also produced the first hard cost figure for
the milestone: an ATM three-month put is 3.53% of spot, ≈14% of notional a year rolled
quarterly. Phase 12 is still complete only when 16-02 and 16-03 land in full.

- [x] 12-02: Real option contracts at IBKR — describe, discover and quote listed options. **COMPLETE 2026-12-06** (SUMMARY: `phases/12-option-overlay/12-02-SUMMARY.md`). Resolved SPY/SMH/SPX puts on paper; a resolved SPY and SMH put were then ordered on paper through the existing `OrderApp.place_order` + `limit_order`. ES/NQ deferred (no CME replies on the paper account)
  (added 2026-12-06). Everything so far prices SYNTHETIC options; this plan lets the library
  address the listed ones, and is the prerequisite for Phase 10's hedge view (10-03) and gated
  hedge orders (10-04).

**12-02 scope** (all in `src/portutils/ingestion/ibkr_requests.py`, library-pure):
- `contract()` gains `strike`, `right`, `multiplier` and `trading_class`, with today's
  STK/SMART/USD defaults unchanged so every existing caller is unaffected
- `get_option_chain()` wrapping `reqSecDefOptParams` (reqId, underlying symbol, futFopExchange,
  underlying secType, underlying conId) and its `securityDefinitionOptionParameter` callback:
  expiries, strikes, trading classes and multipliers per exchange
- `resolve_contract()` wrapping `reqContractDetails`, to confirm one chosen strike/expiry is a
  real listed contract before any order (the docs warn that not every chain combination is)
- `IBApp.tickOptionComputation` storing implied vol, delta, gamma, vega, theta and the
  underlying price per reqId (tick types 10-13, delayed 80-83), alongside the existing
  `tickPrice` handling
- No new order builder: an option order is the existing `Order` with quantity in contracts;
  `limit_order` is the default, because option spreads make market orders costly

**Instruments to cover, each verified live with `reqContractDetails` before it is relied on**
(SPX/NDX/ES/NQ specifics below are from general knowledge, not the TWS docs):

| Underlying | Underlying contract | Options on it |
|---|---|---|
| SPY, QQQ, SMH, SOXX | `STK`, SMART, primaryExchange ARCA/NASDAQ | `OPT`, SMART, multiplier 100 |
| SPX | `IND`, CBOE (prices only, not tradable) | `OPT`, **SMART** (measured 2026-12-06: CBOE gets no reply), tradingClass `SPX` (monthly, AM-settled) or `SPXW` (weeklies/dailies, PM-settled) |
| NDX | `IND`, NASDAQ | `OPT`, tradingClass `NDX` / `NDXP` |
| ES, NQ | `FUT`, CME (multiplier 50 / 20) | `FOP`, CME, tradingClass selects quarterly/monthly/weekly series |

SOX index options were delisted by Nasdaq (last expiry 2023-12-29), so semiconductor exposure is
hedged through SMH or SOXX options; CME's E-mini PHLX Semiconductor futures exist, with options
on them unconfirmed.

**Acceptance (BDD):**
- Given TWS on paper, When `get_option_chain("SPY")` runs, Then expiries and strikes return with
  no `req_errors` entry
- Given a chosen SPY put, When `resolve_contract()` runs, Then exactly one contract with a conId
  comes back, and an invalid strike yields a recorded refusal rather than a stall
- Given a quote subscription on that put, Then implied vol and greeks arrive through
  `tickOptionComputation` (requires market-data entitlements for the option AND the underlying)
- Given the offline test suite, Then existing tests pass unchanged and new tests pin the
  `contract()` field mapping for OPT, IND, FUT and FOP

**Sources:** TWS API basic contracts, options and option computations pages
(`interactivebrokers.github.io/tws-api/`), read 2026-12-05; marked deprecated in favour of IBKR
Campus, whose contracts page refused automated reads.

### Phase 13: Walk-forward validation harness

**Goal:** Rolling-origin train/validate: fit parameters on a backward window, score on the forward
window that followed, repeat across many origins.
**Depends on:** Phases 11 and 12
**Research:** Unlikely (mechanics are standard; the wrapping is bespoke)

**Scope:**
- Rolling-origin splitter over the long history
- In-sample parameter search reusing `QuantileRiskControlGrid`'s sweep pattern
- Out-of-sample scoring through `PerformanceSummary`, with in-sample-versus-out-of-sample degradation
  reported as a first-class output, not a footnote

**Moved here 2026-09-20 from Phase 16's CONTEXT — both are PARAMETER / POLICY questions, which is
what this phase exists for.** Full numbers: the "How a collar leg is actually priced" section of
`research/option_overlay_probe.md`.

- **`cap = 1.28` is almost certainly wrong for a 63-BAR roll.** Measured at 16-03's first roll
  (spot 635.26, tau 0.25): the 1.28x call sits **3.76 standard deviations** out at 14.9% IV and
  prices at **0.0083**. Across four rolls the short call returned 0.04 against 23.06 paid for the
  puts — it funds **0.16%** of the floor, so the collar's total value equals the protective put's
  to three digits. The 0.90x put is 0.91 sd out. 12-01 took 1.28 from `HEDGE_UPSIDE_CAP = 0.28`
  (`bse.py:3941`), which is the source's own horizon, not a quarterly one. A cap near 1.05-1.10
  (~0.7-1.4 sd) would fund a visible share AND would actually cap upside. Do NOT change the
  default silently — 12-01's amendment record explains why 1.28 was chosen over 1.05. Sweep it.
- **A monetisation trigger is the missing rule.** 16-03's Finding 7: the put struck at the
  2026-01-27 peak reached **1.97x** premium at the trough and expired worthless, because every
  rule holds to expiry. Close or re-strike on N x premium, or on spot X% through the strike — a
  policy to sweep, not a pricing change.
- **Added 2026-09-20: the FULL real IV history is what feeds this phase's vol level, not the
  synthetic `base=0.16`.** 11-01 cached genuine IBKR implied vol for SPY/QQQ back to
  2006-01-09 (`data/processed/iv_long_history.parquet`) — many years, many regimes, which is
  exactly what a rolling-origin walk-forward needs and a one-year synthetic-`base` run cannot
  supply. This is `vol.py`'s v2 (`base` driven bar-by-bar off a real series, per the 2026-08-29
  v1/v2 decision) actually landing, scoped to Phase 13 rather than Phase 16 because it changes
  what the pricer ASSUMES market-wide — a parameter/policy question, the same reason `cap=1.28`
  and the monetisation trigger above live here rather than in the option-instruments phase. The
  short-window real-IV comparison in Phase 16 (see that phase's 2026-09-20 note) is a smaller,
  earlier check on the SAME cached series, not a substitute for this.

**Added 2026-09-20 — the phase now starts with a monetisation POLICY run on the full IV history,
not with the splitter.** The rules give every gain back (Finding 7), and the pricer still assumes a
synthetic `base`, so a rolling-origin harness built first would validate the wrong strategy on the
wrong vol. Two changes to how the work is done, one to what is built:

- **A batch script, not more probe cells.** `research/option_overlay_probe.py` is twelve cells written
  to explain the pricer on one window; its mechanism work is finished (Findings 1-9). The full-history
  run is ONE command, `src/pipelines/option_monetisation_batch.py`, which skips straight to v2 pricing
  and reports a table. No new notebook cells.
- **v2 pricing, both terms live together.** Term A, the vol LEVEL, comes bar by bar from the real SPY IV
  series (`data/processed/iv_long_history.parquet`, 2006-01-09 to 2026-09-18); term B, the moneyness
  reference, is each bar's own spot. Enforced in code as "never term B alone" (the 2026-08-29
  decision). The run window is IV-limited: SPY closes go back to 1993 but real IV starts 2006, so
  2000 and earlier stay out of reach of v2.
- **What the option rules must TUNE so they monetise instead of blindly rolling.** A three-state
  cycle per rule. (1) **Monetise:** when the long leg's value divided by the premium paid reaches
  `monetise_multiple`, sell the whole structure — do not wait for expiry. (2) **Wait for cheap
  insurance:** stay unhedged until implied vol has fallen to a re-entry level, because the spike that
  made the old put pay would make the new one dear. (3) **Reopen and repeat:** the moment the
  position reopens it is back to step 1 — monetise early on a multiple spike, otherwise roll at
  expiry as today.

  Parameters to tune (each defaults to "off", so nothing existing moves):

  | parameter | what it sets | note |
  |---|---|---|
  | `monetise_multiple` | value / premium paid at which to sell | try 1.5, 2, 3; measured on the LONG legs only, since a collar's net premium can be about zero |
  | `reentry_iv` or `reentry_iv_pctile` | how cheap vol must get before buying again | absolute level, or percentile of trailing IV (`pctile_window`, 252); exactly one |
  | `max_flat_bars` | reopen anyway after this many unhedged bars | **`None` waits forever, and in 2008-09 that is an unhedged book through the drawdown** — the sweep must include a finite value |
  | `gate_rolls` | whether the same vol gate applies to ordinary expiry rolls | default off, as the policy was described; on is a sweepable extension |

  Two things this must not do: report a policy as good because it sat unhedged (the share of bars
  spent FLAT is a mandatory column), or present a threshold fitted on 20 years as a finding.

  **Amended 2026-09-20 — the phase now runs across THREE plans, and the trigger changed.** The
  drawdown trigger is PRIMARY (monetise when the underlying is X% below its running peak, because
  that is the loss event the insurance exists for); the value multiple above is retained as the
  comparator, and 13-01 reports how often the two fire together. 13-01 is the ENGINE only — its
  original parameter sweep was 13-02's work in the wrong file and has been removed from it. 13-02
  is the in-sample grid and surface; 13-03 is CPCV. Each plan is in-sample until 13-03.
- **Open calibration questions, measured in 13-01 and decided later:** `synthetic_iv_surface` adds
  `0.06 * sqrt(0.25) = 0.03` to `base` for a 63-bar tenor, which may double-count against IBKR's
  roughly 30-day ATM series; and `iv_floor = 0.10` sits above the real series' minimum of 0.065.

**Plans:**
- [x] 13-01: **COMPLETE 2026-09-26.** Option monetisation policy on the full real-IV history — v2
  pricing (level and moneyness together), `monetise_drawdown`/`monetise_multiple`, re-entry gate,
  `max_flat_bars`, and a one-command batch run over 2006-2026. Plan at
  `.paul/phases/13-walk-forward-validation/13-01-PLAN.md`. SUMMARY:
  `.paul/phases/13-walk-forward-validation/13-01-SUMMARY.md`.
  Published as a two-section site (`docs/index.html` hub, `docs/probing/`, `docs/validation/`
  with a rendered GFC write-up and generated premium-financing stats). Closing the human-verify
  checkpoint surfaced two bugs, both fixed: `option_monetisation_batch.py` had never once
  completed a run against the current engine (missing `ledger=NarrowLedger()`) — fixed, which also
  re-opened and satisfied AC-3b (70.6% trigger agreement within 5 bars) the same day it had been
  descoped for lack of exactly that run; and a stale `GITHUB_BRANCH` constant (still the feature
  branch after pushing straight to `master`), also fixed. AC-6's three artefacts — equity series,
  blotter (`sim.blotter()`), rule history — are genuinely persisted for the GFC window and the
  full history, for the batch's five named configs AND for the three real structures separately
- [x] 13-01.1: **COMPLETE 2026-09-20** — one full-history simulator run goes from a projected
  ~6.5 min to a measured **6.30 s / 5,201 bars / 1.21 ms/bar**, with equity **bit-identical** to the
  wide ledger. `NarrowLedger` is a constant-width `StateLedger` SUBCLASS handed in through the
  `ledger=` argument `PortfolioSimulator` already accepts, so nothing on 13-01's DO NOT CHANGE list
  moved and every existing caller keeps the wide ledger by construction. Also shipped
  `classify_option_events` (new `portutils/strategies/scoring.py`) and the ladder probe. **On its
  first real run the probe found 13-01's re-entry gate thrashing** — 281 monetisations against 48
  rolls over twenty years — which now blocks 13-02. Four findings routed into 13-01.
  SUMMARY: `phases/13-walk-forward-validation/13-01.1-SUMMARY.md`. Plan written 2026-09-20 at
  `phases/13-walk-forward-validation/13-01.1-PLAN.md`. 13-01 stopped mid-APPLY because the
  simulator is QUADRATIC in bars (`13-01-IMPLEMENTATION-CONTEXT.md` section 5: 5.99 ms/bar at 250
  bars, 28.63 at 2,000), which puts 13-01's own AC-5 run at ~45 min and 13-02's grid at ~11 hours.
  The cost is the RECORDER, not the rules and not the fill model: `Book` retains every option leg it
  has ever held, `Book.snapshot` iterates all of them, and `Ledger.record_book` flattens all of them
  into an ever-widening row — ~82 dead legs over a 20-year window. Fixed by a constant-width
  `StateLedger` SUBCLASS handed in through the `ledger=` argument `PortfolioSimulator` already
  accepts, so nothing on 13-01's DO NOT CHANGE list moves and every existing caller keeps the wide
  ledger by construction. Also delivers `research/validation/option_ladder_probe.py` — equity and
  spot with every fill marked, classified OPEN / ROLL / MONETISE and hoverable with that bar's
  state / drawdown / multiple / iv — because 13-01's mechanisms are so far proven only on synthetic
  paths, and a table of final values cannot say whether a trigger fired on the right BAR.
  **Blocks both 13-01's Task 3 and 13-02's grid**, and its SUMMARY carries the measured single-run
  constant both of them size from
- [ ] 13-02: **The in-sample grid and response surface** — plan written 2026-09-20 at
  `phases/13-walk-forward-validation/13-02-PLAN.md`. Cartesian product of moneyness x monetisation
  drawdown for the long put, each combination simulated ONCE over 2006-2026 and scored by slicing
  the persisted per-bar series. Metric: Calmar with a floored denominator (default 0.02), window
  peak reset at the slice start. Indicative windows include CALM regimes as well as drawdowns, and
  ranks are reported separately for each set. Surfaces fitted 1-D first, then a 2-D tensor smooth,
  per window AND pooled. Produces the trial count 13-03 needs. In-sample by construction; claims
  nothing validated
- [ ] 13-04: Synthetic versus listed put prices. **APPLY 2026-12-06, at checkpoint** (plan created same day) at
  `phases/13-walk-forward-validation/13-04-PLAN.md`. Renames `research/validation/` to
  `research/put_option_hedging/` and moves `hedge_sleeves.py` under `research/themes/`; then a cell
  script sets the synthetic v2 put price beside real IBKR prices for listed SPY, QQQ and SMH puts
  (real bars reach back only to 2026-10-27), backs out real IV to separate level from surface shape,
  and checks the November 2026 spike. Gate for the semis-versus-broad-tech hedge study.
- [ ] 13-03: To be defined during `/paul:plan` — CPCV procedure validation at N=6, k=2 (15 splits,
  5 out-of-sample paths), selection rule = argmax of the fitted surface, plus the PBO figure. Also
  still unscoped: the `cap = 1.28` sweep, hedge sizing (notional / overhedge) and a tenor axis.
  **Design decisions taken 2026-09-20 are recorded in
  [13-walk-forward-validation/CONTEXT.md](phases/13-walk-forward-validation/CONTEXT.md)**: drawdown
  as the primary monetisation trigger with the value multiple as comparator; long put only for the
  sweep; per-bar P&L persisted once per configuration so window scoring is a slice rather than a
  re-run; surrogate staged 1-D to 2-D tensor smooth; walk-forward and CPCV used for different
  questions. Methodology background lives in the `obsidian_notes` vault at
  `Knowledge/Finance/Quant finance/Out-of-sample validation of strategy parameters.md`

- [ ] 13-06: Put hedge V2, size and step selling. **APPLY done 2026-12-23**, UNIFY not run, at `phases/13-walk-forward-validation/13-06-PLAN.md`. 75% of V1's budget passes both cost gates in-sample.

- [ ] 13-08: Main report and Appendix C restated for a hedge that is paid for by selling SPY and reinvests in SPY. **APPLY done 2026-12-25** on local branch `feat/put-hedge-self-financed`, committed 2026-12-26, UNIFY awaits personal review, at `phases/13-walk-forward-validation/13-08-PLAN.md`. Follows 13-07 in the `put-hedge-v2` worktree.
- [ ] 13-09: Stepping down at every trigger and strike, as Appendix D.2, and the standalone repository brought up to date without the Quant Guild comparison. **APPLY done 2026-12-26**, UNIFY awaits personal review. Longer history, labelled drawdown types and regime models are listed there for later
- [ ] 13-10: Main put-hedging page, a time-boxed visual clean-up before the appendices. **First round done locally 2026-12-27**, awaiting personal review, at `phases/13-walk-forward-validation/13-10-PLAN.md`, handoff at `.paul/HANDOFF-2026-12-27-main-page-clean-up.md`.
- [ ] 13-05 (PARKED 2026-12-22, user: "let's hold back on that"): Confidence bands on the spline of
  score against strike. Return to it after the put-hedging write-up is cleaned up. Not planned yet.
  - **Why:** the P-spline peaks near 0.91x at the 8% trigger, but fitted to every individual score it
    explains only 1% of the variation. The bands would show whether 0.90x can be told apart from
    its neighbours.
  - **How:** resample the windows, refit the spline each time, shade the middle 90% of curves.
    Resample whole windows, never single scores, since all 13 strikes share a window's market.
  - **Small sample, raised by the user:** the windows overlap heavily (20 random ones amount to
    12 separate stretches). An ordinary bootstrap treats them as independent draws and gives bands that are
    too narrow. Use blocks of non-overlapping history, and consider more windows first.
  - **Cost:** the bootstrap needs NO new simulation, because it resamples scores already saved in
    `data/outputs/option_grid_extended/fresh_grid.csv`. New fresh-start windows do need simulating:
    the whole 21,567-run grid takes about 5 minutes on four cores (measured 2026-12-22). The time goes
    on the daily loop in `PortfolioSimulator.run`, about 40% of it on repricing the puts each day.
  - **Basis, settled 2026-12-22:** hedges start afresh each month and run for one year
    (`fresh_grid.csv`, 237 windows, about 19 separate years). At 8% the medians are flat from
    0.875x to 0.975x; the report follows 0.90x, within 0.02 of the top cell (0.975x at 20%). A first
    grid with 79 quarterly starts had 0.90x at 8% on top. Bands go on the monthly curve.
  - **Relation to 13-03:** this measures uncertainty in the fitted curve. CPCV measures whether the
    selection procedure holds out of sample. Neither replaces the other.

### Phase 14: Regime labelling and scenario guardrails

**Goal:** Name the environments the results are claimed across, and stress the conclusion against
coherent scenarios history has not produced.
**Depends on:** Phase 13
**Research:** Likely (regime taxonomy, scenario construction)

**Scope:**
- Regime labels over the long history (drawdown depth, rate direction, inflation, correlation state)
- Results reported per regime, so "worked on average" cannot hide a regime where it did not
- Scenario guardrails grounded in economic argument rather than resampled history

**Plans:**
- [ ] 14-01: To be defined during `/paul:plan`

### Phase 15: Conviction write-up — how much hedging is enough

**Goal:** The actual answer, written for a retail investor: which structures earn their complexity,
and how far a simple sleeve gets you.
**Depends on:** Phase 14
**Research:** Unlikely (synthesis of prior phases)

**Scope:**
- The 80/20 argument — what a retail investor can hold without a quarterly roll programme
- Every claim traced to a walk-forward result, with its regime coverage and its limitations stated
- Lands in `research/conviction/` per the repo's research conventions

**Plans:**
- [ ] 15-01: To be defined during `/paul:plan`

## Milestone v0.6: Any device, remotely hosted

**The goal (user, 2026-12-18):** use the engine from any device (laptop, tablet, phone), above all for analysis and decisions, and in time for sending and receiving orders. It is also deliberate practice in remote hosting with a Python back end. A second version of the app; the local console keeps working as it is.

### Phase 20: Remote architecture

**Goal:** the existing console on Render behind a login, with its data in Supabase, fed by the home PC, which keeps IB Gateway.
**Depends on:** Phase 10 (the console), Phase 17 (the scoring console it hosts)
**Scoping doc:** `.paul/phases/20-remote-architecture/CONTEXT.md` (hosting options, state, broker trade-offs, what to verify)

**Plans** (reordered 2027-01-02, when the user chose Render and Supabase; the December order started with FastAPI and React):
- [ ] 20-01: View-only console on Render, with a Supabase login, reading what the PC publishes. Done when it opens on the iPad with the PC off. **Live since 2027-01-02, with the hourly task on; being closed next:** the test with the PC off is left
- [ ] 20-10 (overnight, 2027-01-03): A more professional look (scroll bars, buttons, date slider), written interface rules, and browser checks that run by themselves
- [ ] 20-08 (overnight, after 20-10): A phone layout for the Console page: chart, suggested orders, then tickers, each of which collapses, with a clearer page menu and a full-screen chart
- [ ] 20-03 (next after the overnight run, user 2027-01-02): A refresh button: the site leaves a request in Supabase, and the PC refreshes from Gateway and publishes again
- [ ] 20-09 (overnight, after 20-08): A phone summary at the top of the Console page: value and return over the period, then the five largest themes. Later, a map of the largest holdings
- [ ] 20-02 (low priority, user 2027-01-02): Saving from the site: approvals, summaries and views go to Supabase tables, and the PC merges them into the ledger
- [ ] 20-04 (overnight if there is time, with invented numbers; real data needs its own yes): The finance dashboard as a page beside Themes, Calls and Conviction, laid out for a phone from the start, view only, in the same Supabase project and behind the same login. Full transactions may be uploaded, without account numbers
- [ ] 20-05: Orders from any device, paper first: approve or resize suggested orders on the site, and a small order sender on the PC checks and sends them through Gateway. The daily rebalance moves into the sender and waits for approval, so opening a dashboard no longer sends orders
- [ ] 20-06: Gateway away from the PC: decide between a small always-on server and a broker with a web API
- [ ] 20-07: Hosted scoring through the Claude API, or a queue for Claude Code on the PC
- Postponed: a FastAPI service and a React front end, unless wanted as practice

## Milestone v0.5: Strategy architecture consolidation

**The problem:** three systems compute portfolio decisions and none import each other —
`analysis/strategies.py` (vectorised, weights, no execution), `portfolio/rules.py`
(event-driven, units, executes into a `Book`), and `orders/kts.py` (live GUI, its own
weight ladder). Weight logic exists three times, units/turnover twice, and the richest
rationale in the codebase (`ForecastView`, kts.py:295) dies with the Tk window while
`Order.rationale` is never populated at all.

**The claim to be defended:** one rule abstraction, one sizing utility and one reflection
path can serve the offline sim, the vectorised sweep and the live GUI without any of them
losing what it currently does.

### Phase 16: Strategy architecture consolidation

**Goal:** A single `strategies/` home with rules as composable classes over a shared
observe → decide → execute → reflect lifecycle.
**Depends on:** Phase 2 (02-02, the rationale channel). Interacts with Phase 12 — see the
sequencing decision in CONTEXT.md
**Research:** Unlikely (consolidation of existing code, not new technique)

**Scope:**
- `strategies/rules/` — one class per rule, each with `propose_weights` / `propose_units` /
  `to_orders` / optional `rationale`
- One shared weight-delta → orders → notional → turnover utility in `portutils`, replacing
  three implementations
- Synthetic-instrument descriptors (option legs) as a utility rules call, not rule internals
- `run_strategies` — combines rules per timestamp across an asset scope
- Reflection through the existing `ReturnsCalculator` / `PerformanceSummary` / `Fill` paths,
  accepting both full and compressed order/fill payloads

**Added 2026-09-20, from `research/data_inspection/` — real implied-vol history as an
incremental layer on the option probe, NOT a rebuild.** 11-01 cached genuine (non-synthetic)
IBKR `OPTION_IMPLIED_VOLATILITY` for SPY/QQQ back to 2006-01-09
(`data/processed/iv_long_history.parquet`), measured against `vol.py`'s `base=0.16`:
SPY's own full-history mean is **0.166**, last-5yr mean **0.160** — matches `base` almost
exactly; QQQ runs richer, mean **0.203**. Two separate uses, on two different slices of that
same series, deliberately not conflated:
- **Here (Phase 16):** `research/option_overlay_probe.py` currently prices its ladder with
  `vol.py`'s frozen `base=0.16` over the probe's existing SHORT window (the same span as the
  `spy_kmlm` panel, 2025-07-28 to 2026-07-24 — one year, one regime). The incremental step is
  to add a cell (or cells) to that SAME script — layering richness onto the existing probe
  rather than opening a new file — that re-prices the same ladder over that SAME short window
  using the REAL SPY IV series sliced to that window, next to the synthetic `base=0.16` run,
  so the two can be compared directly on identical dates/strikes. This does NOT need the full
  2006-2026 history — only the slice matching the probe's own window — and does not touch
  `vol.py`'s `base` default itself (that stays a Phase 13 parameter question, not a Phase 16
  code change).
- **Not here (Phase 13):** the FULL 2006-2026 real IV series is what the walk-forward harness
  actually needs, since a rolling-origin split requires many years and many regimes of vol
  history, not one short window. See the new Phase 13 scope note below.

**Scoping doc:** `.paul/phases/16-strategy-architecture/CONTEXT.md` — the full refactor is
documented there regardless of what is built when. Two of the five design frictions are now
resolved: the kts weight ladder becomes `ConstrainedWeightRule` (a rule that recommends a
weight constrained by weight floors/caps AND turnover floors/caps), and `ForecastView`
becomes that rule's rationale payload rather than competing with `Order.rationale`.

**Plans — split by RISK, not by topic. Track A is new code and cannot regress anything;
Track B migrates working code and is separately gated and individually skippable.**

*Track A — new code, built into the stage structure from day one:*
- [ ] 16-01: Stage skeleton — `observe` / `constraints` / `sizing` / `orders` / `schedule` /
  `targets` / `instruments` / `rules`. Stage functions seeded from `weights_to_units` by
  COPY, leaving the original in place
- [~] 16-02: Option instruments — `instruments/options.py` (`OptionLeg`) and
  `schedule.py` (`RollCalendar`). Economics spec: 12-01 AC-1, AC-2.
  **Part-landed 2026-08-31, ahead of 16-01:** `instruments/vol.py` (`synthetic_iv_surface`)
  and `instruments/pricing.py` (`black_scholes_put`) exist and reproduce all four of 12-01's
  anchor numbers. Still owed: `SyntheticContract`, `OptionLeg` (delta, theta, a `price()`
  wrapping the pricer), `RollCalendar`. See the "Landed ahead of the plans" section of
  `.paul/phases/16-strategy-architecture/CONTEXT.md` and
  `research/option_overlay_probe.md`
  **Complete 2026-09-19** (`16-02-SUMMARY.md`): `black_scholes_call`/`black_scholes_delta`,
  `SyntheticContract`/`OptionLeg`, `RollCalendar`, 28 offline tests; built without the rest of 16-01's skeleton
- [x] 16-03: Option rules — `rules/options.py`, the three structures plus theta drag.
  Economics spec: 12-01 AC-3 through AC-6.
  **Complete 2026-09-20** (`16-03-SUMMARY.md`): the three structures run and ROLL through
  `PortfolioSimulator` via an additive synthetic-marks hook (16 pipeline CSVs byte-identical),
  10 offline tests, `fig_overlay_values` + Finding 7. Theta drag is reported as measured premium
  in cell 10 rather than as a `PerformanceSummary` field — that part of 12-01 AC-4 stays open
- [ ] 16-04: `ConstrainedWeightRule` written fresh against stages 2-3, tested standalone.
  kts.py untouched

*Track B — migrating existing code, each independently gated:*
- [ ] 16-05: Move the four existing rules onto the stage functions; retire the duplicate.
  Gate: 126 tests green + `rebalance_study.py` byte-identical
- [ ] 16-06: Rewire kts.py to `ConstrainedWeightRule`. Gate: golden-fixture parity.
  `ARM_LIVE = True` is committed — never bundle this with another plan
- [ ] 16-07: Vectorised runner and the `analysis/strategies.py` disposition

---
*Roadmap created: 2026-08-01 — migrated from 12 pre-existing plans in `.claude/plans/`*
*Last updated: 2027-01-02 — Phase 20 replanned around Render and Supabase, with the home PC publishing the data*
*Previously updated: 2026-12-18 — milestone v0.6 (any device, remotely hosted) scoped as Phase 20; 17-05 batch applied (34 proposed answers, 19 syntheses)*
*Previously updated: 2026-12-14 — v0.3 research half restructured into Phases 9, 17, 18, 19; the research plans moved from `.claude/plans/` into their phase folders*
*Previously updated: 2026-12-06 — 12-02 complete (listed IBKR options: contract fields, chain, resolve, greeks; paper put orders placed), prerequisite for 10-03/10-04*
*Previously updated: 2026-12-05 — Phase 10 Track B re-scoped into 10-02 (console shell, live read-only state), 10-03 (forward view of rebalancing and hedging) and 10-04 (gated order control); local Dash console recommended; top-level `models/` removed in favour of `src/portutils/analysis/`*
*Previously updated: 2026-09-26 — 13-01 COMPLETE: published as a two-section site, the
full-history batch run to completion for the first time (missing `ledger=NarrowLedger()` found and
fixed), AC-3b re-opened and satisfied the same day it was descoped (70.6% trigger agreement within
5 bars), the monetise/reopen thrash from 13-01.1 re-confirmed resolved. 13-02 unblocked*
*Previously updated: 2026-09-20 (latest) — 13-01.1 COMPLETE: one full-history run 6.5 min -> 6.3 s, equity bit-identical; the ladder probe found 13-01's monetise/reopen thrash (281 monetisations vs 48 rolls), which blocks 13-02 until 13-01 resolves it*
*Previously updated: 2026-09-20 (later) — Phase 13 gains 13-01.1, an interruption plan fixing the quadratic simulator cost found while implementing 13-01 Task 3; 13-01 Tasks 1-2 marked complete and Task 3 amended into a staged, probe-inspected ladder; 13-02 reduced to consuming 13-01.1's measured constant and its narrow-ledger artefact contract*
*Previously updated: 2026-09-20 — Phase 13 gains 13-01 (option monetisation policy on the full real-IV history, run as a batch script) and a 13-02 placeholder for the walk-forward split and sweep*
*Previously updated: 2026-08-31 — 10-01's static-export pattern seeded end to end into `docs/`; Phase 10 split into Track A (10-01 static) / Track B (10-02 gated live); Phase 11 gains 11-02 (IBKR message reference), the ragged-history blocker (now TWO sites: `panel.py` and `cache_prices.py`) and its measured starting position; 12-01 vol surface staged v1/v2*
