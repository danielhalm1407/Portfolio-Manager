---
phase: 13-walk-forward-validation
plan: 06
subsystem: strategies
tags: [options, put-hedge, sizing, step-selling, reinvestment, attribution, in-sample]

requires:
  - phase: 13-walk-forward-validation
    plan: "01"
    provides: the monetise / wait / reopen option rule and v2 pricing
provides:
  - SteppedPutRule (sell in thirds, or step down to a lower strike)
  - reinvest option on SellToFundRule and run_config (proceeds into SPY the same day)
  - a size and selling-rule comparison over 237 one-year windows
  - shared trade blotter and return attribution for hedge strategies
  - Appendix D and D.1 of the published put-hedging report
affects: [13-03]

key-files:
  created:
    - research/put_option_hedging/size_and_steps_comparison.py
    - research/put_option_hedging/put_hedging_v2_report.md
    - research/put_option_hedging/put_hedging_v2_appendix.md
    - src/pipelines/put_hedging_v2_report.py
    - src/portutils/strategies/attribution.py
    - src/portutils/strategies/blotter.py
    - src/portutils/strategies/ratchet.py
    - src/portutils/viz/legend_filters.py
    - tests/test_put_steps.py
    - tests/test_strategy_blotter.py
    - tests/test_skill_references.py
  modified:
    - src/portutils/strategies/rules/options.py
    - src/portutils/strategies/scoring.py
    - src/pipelines/option_grid_sweep.py
    - src/pipelines/option_grid_figures.py
    - src/pipelines/put_hedging_report.py

key-decisions:
  - "All proceeds go into SPY; the 3% cash reserve is set aside, not rejected"
  - "No cap on gains, so no collars"
  - "Cost limits stay at 2 points in the median window and 5 in a window with no sale"

duration: "2026-12-23 to 2026-12-24"
completed: "2026-12-25T10:28:32Z"
description: "75% of V1's hedge size passes both cost limits in-sample; stepping down protects best against bad drawdowns but ends behind SPY over 20 years"
type: Summary
about: "Portfolio-Manager"
---

# Phase 13 Plan 06: Put hedge V2, size and step selling

**At 75% of its original size the hedge passes both cost limits, and stepping down to a lower strike gives the best protection against bad drawdowns, at the price of ending behind SPY from 2006 to 2026. Everything here is in-sample with modelled option prices, so no rule is validated yet.**

## Performance

| Metric | Value |
|---|---|
| Work done | 2026-12-23 to 2026-12-24 |
| Loop closed | 2026-12-25 |
| Tasks | 3 of 3 |
| Commits | `a3ff7c4`, `42de6db`, `b3ed722` (merged in pull requests 18 and 19) |

## Acceptance criteria results

| Criterion | Status | Evidence |
|---|---|---|
| AC-1: sizes compared | Pass | 50%, 75%, 100% and the 5% yearly cap, each on the same 237 windows. Cost, no-sale cost and drawdown recomputed from the saved rows on 2026-12-25 and they match the plan |
| AC-2: the step rules do what is written | Pass | `tests/test_put_steps.py` covers step spacing, the worth-its-cost guard, lower strike with the same expiry, no borrowing and no idle cash. The saved rows show no negative cash |
| AC-3: nothing published changes by default | Pass | `reinvest` is off by default and the live hedge (`hedge_overlay.py`) is untouched. The plan records 515 tests passing |

**Limit of the test evidence.** The 515 figure was recorded with the first commit. The two later commits changed code and tests, and no full-suite result is recorded for them. The suite was not rerun at UNIFY, at the user's request.

## Results

237 one-year windows from 2006, premium paid by selling SPY, full volatility-spike haircut, 2% spread on options. "Bad drawdown" is the 90th percentile.

| Case | Median Cost | Cost, No Sale | Bad Drawdown | 2007-09 Drawdown | Return 2006-2026 |
|---|---|---|---|---|---|
| Limit, or SPY | 2 | 5 | 32.2% | 56.5% | 466% |
| V1 at 50% | 1.2 | 3.0 | 26.4% | 49.0% | 477% |
| **V1 at 75%** | **1.8** | **4.5** | **24.7%** | **45.2%** | **482%** |
| V1 at 100% | 2.5 | 6.0 | 23.5% | 42.0% | 486% |
| V1, 5% yearly cap | 1.8 | 5.7 | 25.8% | 45.1% | 446% |
| All at 8%, into SPY (75%) | 1.8 | 4.5 | 26.1% | 50.3% | 549% |
| All at 5%, into SPY (75%) | 1.2 | 4.3 | 26.5% | 53.6% | 399% |
| Thirds, into SPY (75%) | 1.6 | 4.3 | 25.5% | 50.9% | 408% |
| Step down, into SPY (75%) | 1.7 | 4.3 | 20.6% | 47.6% | 439% |

- **Size:** both 50% and 75% pass the two cost limits. 100% fails both, and the 5% yearly cap fails the no-sale limit.
- **Step down** has the lowest bad drawdown, but V1 with proceeds in cash still did better in 2007-09.
- **V1's proceeds into SPY** gives the highest 20-year return and gives back about 5 points of the 2007-09 protection.
- **Quant Guild rule, from January 2022:** 91.1% as taught, 54.3% with puts at modelled prices, 52.4% for SPY. Most of its advantage is the price it assumes for the put.

The full tables and the cautions on reading them are in Section 3 of [13-06-PLAN.md](13-06-PLAN.md).

## Decisions made by the user

| Decision | Effect |
|---|---|
| All proceeds into SPY | Replaces the earlier "cash reserve first" answer. The 3% reserve becomes a later check |
| No cap on gains | Collars are dropped |
| Keep the 2 and 5 point cost limits | Used to judge size |
| Publish V2 as Appendix D | One figure also appears on the main report |

## Deviations from the plan

All additions were made at the user's request.

| Deviation | Effect |
|---|---|
| Published pages changed, although the plan listed them under DO NOT CHANGE | Appendix D and D.1 added, and a section and figure on the main report. The user lifted that boundary on 2026-12-24 |
| Shared blotter, attribution and STEP event built | Reusable by later strategy studies. `classify_option_events` now tells a step from a roll by its expiry |
| Quant Guild comparison and cost basis added | Comparison only. Its accounting was corrected in `b3ed722`, and 91.1% is now the headline figure |
| `strategy-simulation` and `figure-conventions` skills added | Conventions for later work |

## Known and not fixed

- On a phone, chart titles are cut at the right edge and the 2022 legend runs slightly off it.
- The Appendix D page is about 11.6 MB, or about 2 MB as sent by the server.

## What comes next

**13-03, the out-of-sample test (CPCV), is not yet planned.** It is the check that decides whether any of this holds, and it needs one rule frozen first.

Not to be started without the user's word:

1. Stepping down from an 8% trigger. It would be chosen after seeing these results, so it only counts once tested out of sample.
2. The 3% cash reserve.
3. A date range the reader can choose on the charts.

**Points to carry into 13-03:** the windows overlap heavily, the 75% size was suggested after the 50% result was known, and the step-down rule also restores its hedge at each 63-day replacement whatever the volatility, an effect that has not been separated.

**Blockers:** none.

---
*Phase: 13-walk-forward-validation, Plan: 06. Loop closed 2026-12-25. Phase 13 is not complete.*
