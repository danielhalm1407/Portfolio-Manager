---
phase: 12-option-overlay
plan: 02
subsystem: ingestion
tags: [ibkr, tws-api, options, reqSecDefOptParams, reqContractDetails, tickOptionComputation]

requires:
  - phase: 04
    provides: IBApp request pattern (next_req_id, store + Event, req_errors, error() sweep)
provides:
  - contract() option/FOP fields (strike, right, multiplier, trading_class)
  - get_option_chain(), get_contract_details(), resolve_contract()
  - IBApp.tickOptionComputation greeks storage with sentinel cleaning
  - a live probe and a paper order harness proving a resolved option is orderable
affects: [10-03 hedge view, 10-04 gated orders, 13 strike selection]

key-files:
  created:
    - tests/test_option_contracts.py
    - research/data_inspection/ibkr_option_contracts_probe.py
    - orders/paper_put_order.py
    - .claude/skills/cell-scripts/SKILL.md
  modified:
    - src/portutils/ingestion/ibkr_requests.py
    - src/portutils/ingestion/ibkr_requests.md
    - .claude/rules/python.md

key-decisions:
  - "Fully specified candidate search, not partial-spec lookup, to find a listed contract"
  - "SPX options route on SMART; exchange CBOE gets no reply"
  - "ES/NQ FOP deferred: CME lookups get no reply on this paper account"

duration: ~1 session
completed: 2026-12-06T00:00:00Z
description: "Listed IBKR options are now describable, discoverable, resolvable and quotable from portutils, and a resolved SPY and SMH put were ordered on paper"
type: Summary
about: "Portfolio-Manager"
---

# Phase 12 Plan 02: Real option contracts at IBKR Summary

**Listed IBKR options are now describable, discoverable, resolvable and quotable from `portutils`, and two resolved near-the-money puts (SPY, SMH) were accepted as paper orders.**

## Acceptance Criteria Results

| Criterion | Status | Notes |
|-----------|--------|-------|
| AC-1: Contracts for every instrument class | Pass | Default path field-for-field unchanged; OPT/FOP fields pinned by tests |
| AC-2: Option chain discovery | Pass | One row per (exchange, trading_class); refusal returns promptly |
| AC-3: One contract resolves to exactly one listing | Pass | `resolve_contract` single/zero/many and prompt error-200 refusal pinned; live conIds returned |
| AC-4: Implied vol and greeks arrive | Pass (intermittent live) | Storage and sentinels pinned offline; live delayed greeks seen once (SPY 655P IV 0.244, delta -0.172), absent on later Sunday runs |
| AC-5: Nothing existing regresses | Pass | 309 passed, 1 known failure (`test_debug_cell_script_is_disarmed_and_gated`, ARM_LIVE) |
| AC-6: Live confirmation on paper TWS | Pass as amended | SPY/SMH/SPX chains and puts resolved; ES/NQ deferred (account-side, see amendments) |

## Accomplishments

- `contract()` describes listed options and futures options without changing any existing caller.
- `get_option_chain()` returns the chain; `get_contract_details()` returns every matching listing;
  `resolve_contract()` insists on exactly one.
- Live, on paper (2026-12-06): SPY 655P 20270319 (conId 827057480), SMH 395P 20270319
  (conId 869080487), SPX 6570P monthly (conId 940859696) resolved.
- Beyond scope, at the user's request: `orders/paper_put_order.py` placed BUY 1 LMT DAY orders for
  SPY 728P 20270226 (conId 919215265, limit 22.27) and SMH 440P 20270319 (conId 869080707, limit
  41.55) on paper account DUP102412. TWS holds both as PreSubmitted. A resolved contract is
  orderable directly through the existing `OrderApp.place_order` and `limit_order`, so no
  option order builder is needed.

## Files Created/Modified

| File | Change | Purpose |
|------|--------|---------|
| `src/portutils/ingestion/ibkr_requests.py` | Modified | Option fields on `contract()`, chain/details/resolve helpers, `tickOptionComputation`, `error()` sweep of the new events, `_describe` fix |
| `src/portutils/ingestion/ibkr_requests.md` | Modified | Section 5: describing, discovering and quoting options, with measured findings |
| `tests/test_option_contracts.py` | Created | 27 offline tests (stub app replays callbacks) |
| `research/data_inspection/ibkr_option_contracts_probe.py` | Created | Read-only live probe, cells 1-8 |
| `orders/paper_put_order.py` | Created | Paper-guarded order harness: near-the-money SPY/SMH puts |
| `.claude/skills/cell-scripts/SKILL.md` | Created | Cell-script conventions (repeated `# N. Title` line, labelled prints, explained skips) |
| `.claude/rules/python.md` | Modified | Points `# %%` scripts at the cell-scripts skill |

## Decisions Made

| Decision | Rationale | Impact |
|----------|-----------|--------|
| Search fully specified candidates closest first | Chain strikes are a union across expiries, and partial-spec `reqContractDetails` was refused (SPY) or silent (SPX); full specs answered in under a second | Strike selection in 10-03 reuses this search |
| `get_contract_details` split from `resolve_contract` | Listing all matches and insisting on one are different questions | Library has both |
| SPX options on SMART | CBOE gets no reply; SMART resolves | ROADMAP instrument table corrected |
| Price option limits from hourly bars | TWS refuses daily (EODChart) bars for options | Order harness uses hourly MIDPOINT |

## Deviations from Plan

| Type | Count | Impact |
|------|-------|--------|
| Spec amendment | 1 | Candidate search and `get_contract_details`, recorded in the plan's `<amendments>` |
| Auto-fixed | 1 | `_describe` printed the unset strike as 1.79769e+308 |
| Scope additions | 2 | cell-scripts skill (user instruction); paper order harness (user request, outside "no orders" scope, paper-only guard) |
| Deferred | 4 | Below |

### Deferred Items

- ES/NQ futures and FOP: every CME lookup gets no reply on the paper account. Check futures
  permissions/market-data on the account, then rerun probe cell 5.
- Retry the partial-spec lookup (expiry + right, no strike) on a weekday; if reliable it replaces
  the candidate search with an exact strike list.
- Strike selection for hedges: floor at ~80% of spot, rank by liquidity (open interest, volume,
  spread); choose "first expiry at least 90 days out" rather than "nearest 90 days" (10-03 / Phase 13).
- Stale line anchors in sections 0-2 of `ibkr_requests.md` after the insertions.

## Issues Encountered

| Issue | Resolution |
|-------|------------|
| User's chain request timed out | Stale/duplicate connection on the same client id; kernel restart |
| First live picks refused (union strikes, `2SPY` class) | Name the standard class; candidate search |
| Delayed greeks intermittent on a Sunday | Cell 7 polls up to 20 s; recheck on a weekday |

## Post-UNIFY addendum (2026-12-06, user request)

The search and pricing helpers moved from the scripts into `ibkr_requests.py`, so the console
(10-03) can import them: `select_chain_row`, `candidate_expiries` (`rule='nearest'|'at_least'`),
`find_listed_option`, `last_option_price`. The order harness uses `at_least` 90 days (SPY now
resolves to 730P 20270319). The probe delegates to the same functions. 5 tests added; suite 331
passed, 1 known failure. Measured at the same time: option bars reach back only ~6 weeks
(from 2026-10-27), daily option bars are refused, and underlying-level
`OPTION_IMPLIED_VOLATILITY` gives SMH from 2011-12 and SOXX from 2010-10.

## Next Phase Readiness

**Ready:** 10-03 (hedge view) and 10-04 (gated orders) can call the chain, resolve and greeks
helpers, and the order path for a resolved option is proven on paper.

**Concerns:** the two paper orders were placed from client 142 and are DAY limits at Friday's
hourly midpoint, so they may fill at Monday's open; cancel in TWS if unwanted.

**Blockers:** None. Phase 12 is not complete: 12-01 has no SUMMARY (superseded into 16-02/16-03).

---
*Phase: 12-option-overlay, Plan: 02*
*Completed: 2026-12-06*
