# PAUL handoff · Put hedging after 13-07

25 December 2026 · Phase 13 · [13-07 plan](phases/13-walk-forward-validation/13-07-PLAN.md) · APPLY complete for the local review, UNIFY pending personal review. [13-06](phases/13-walk-forward-validation/13-06-SUMMARY.md) is closed.

## Resume here

Run `/paul:resume` in `.claude/worktrees/put-hedge-v2` on `claude/loving-shannon-nzsszo`. That worktree owns this plan and PAUL state. Its `review_13_07` output is an earlier diagnostic. The latest local [Appendix D](../../../../docs/put-hedging-v2/index.html) and [D.1](../../../../docs/put-hedging-v2-appendix/index.html) are in the main Portfolio-Manager checkout on `master`, three directories above the worktree. Start with the main checkout's `docs/put-hedging-v2/index.html`.

Both checkouts have uncommitted changes. Inspect `git status --short` in each and compare the relevant files, including untracked ones. Reconcile the hedge changes before regenerating anything. Preserve the parallel dashboard and unrelated PAUL work. Do not overwrite the main report with the worktree preview. No remote has been updated in this review.

## Editorial decision

The user wants to take the reinvestment question into the consolidated report. What happens if the hedge pays out during a fall and I use the proceeds to buy SPY while it is cheaper? The trade buys more of the recovery and increases exposure to a further decline. Show both outcomes.

| Page | What belongs there |
|---|---|
| Main, `docs/put-hedging/index.html` | Sell all eligible puts into SPY. Lead with the funding mechanics, trigger comparison, what gets reinvested, how long protection is absent and how the portfolio fares through a continued decline and recovery. Compare with SPY and funded blind roll. Show one matched cash comparison to isolate the effect of reinvestment. |
| Appendix C, `docs/optimisation/index.html` | Refresh the strike and trigger analysis for the funded sell-all strategy. Extend the same surface or add a matched slice for stepping down into SPY. Hold the premium budget constant across strikes and report contract counts. Check whether the earlier strike relationship survives. |
| Appendix D and D.1 | Keep the detailed choice between selling all, partial sales, same-expiry steps, waiting and renewing, plus Quant Guild and the trade records. Link here for the step-down contrast. Avoid duplicating the strike sweep. |

## Why start with 8%

I recommend 8% as the worked example and 5% as the early-sale comparison. Both outright sales passed the 2-point median annual cost limit and the 5-point median limit in years without an early sale. Selling at 5% cost less. Waiting for 8% reduced the 90th-percentile drawdown by 2.67 percentage points. Holding proceeds in cash reduced that drawdown further but missed the overall cost limit. The 5% step protected more in the tail and is worth showing once alongside the outright sale.

These are in-sample results for 237 monthly starts at 75% of budget and a 0.90× strike, from `data/outputs/put_hedge_v2/size_and_steps_13_07.csv` in the main checkout. Cost is SPY return less portfolio return in percentage points. The last column is the 90th percentile of each strategy's maximum drawdown across all starts.

| Rule | Median cost | Median cost without early sale | Starts with early sale | 90th percentile drawdown |
|---|---:|---:|---:|---:|
| Blind roll | 4.57 | 4.57 | 0 | 18.25% |
| Sell all at 8%, into cash | 2.04 | 4.77 | 130 | 22.27% |
| Sell all at 5%, into SPY | 1.26 | 4.76 | 174 | 26.30% |
| Sell all at 8%, into SPY | 1.67 | 4.77 | 130 | 23.64% |
| Step down at 5%, into SPY | 1.78 | 4.76 | 174 | 19.60% |
| Step down at 8%, into SPY | 2.19 | 4.77 | 130 | 18.97% |

The 4%–15% sweep is outstanding. The user specified the inclusive range. I suggest one percentage point increments, giving 12 triggers. Larger falls were too rare to justify extending the headline comparison to 20%. Show the actual count of eligible sales, starts with a sale and distinct episodes at every trigger. Keep no-sale years in the full sample. A rare trigger can resemble blind roll. Do not infer an optimum from one crisis.

## What must change before restating the main page

1. Reconcile the old calculations. `put_hedging_report.fresh_run` calls `option_grid_sweep.run_config` with funding and reinvestment off by default. Trace fresh starts, standing runs, rolling windows, cached scores, splines, examples and the legacy D excerpt. Identify where negative cash financed puts at no cost. Retain a reproducible legacy baseline and change one assumption at a time.
2. Use the reviewed `CASES` and `SellToFundRule`. Pay from cash first and sell owned SPY for the shortfall. Reinvest surplus option cash into SPY and reconcile cash, units, marked puts and equity every day. Disclose modelled prices, spike adjustment, 2% each side for purchases and early sales, intrinsic settlement, free SPY trades, dividend and cash treatment. Keep the funded cash comparator identical except for where the surplus goes.
3. Measure the trigger from SPY at purchase or renewal. Require executable proceeds to cover the purchased put's cost. After a full sale, wait for IV at or below 18% or the 126-session limit. Record days unhedged and subsequent losses. Avoid a rule that switches off protection at a trough identified in hindsight.
4. A step sells the put, buys the lower strike with the same expiry and invests the positive difference. It resets the reference while the original 63-session clock continues. A renewal can consume SPY and raise effective basis during recovery. Realised profit subtracts the old premium, while net cash subtracts the replacement premium. Quote total fills and points of initial capital. Keep these distinctions in the examples.
5. Reprice C and the main page consistently. Recompute benchmark percentiles once per start, including the corrected SPY 90th percentile of 30.15%. Report terminal equity and drawdown separately alongside the relative score, including weaker years and sale frequency. Compare a fixed trigger across strikes before interpreting any joint optimum.

## Checks already completed

- Each year starts on the first trading day of a month and ends at the 252nd close. A drawdown window contains a SPY peak-to-trough fall of at least 10%. SPY finished positive in 93 of 142 such windows, with median ending wealth of $106.09 per $100. In the January 2008 start it ended at $62.29 and the hedges at $65.88–$72.69.
- The eight calm windows ended higher with less than 5% drawdown. They overlap in 2016–18. All seven hedges had identical daily paths and decay because none sold early. The remaining 87 windows are mixed. All 237 SPY paths and 91 strategy paths were checked. Component medians are separate. Each best or worst point uses one actual year ranked by relative equity divided by relative drawdown.
- D has six additional static four-panel examples, 2018 and 2020, July 2016 and February 2017, 2014 and 2021. Keep independent starts, no period selectors or Dash. Only the four-panel charts repeat individual trade types under a strategy. Elsewhere each strategy has one Trade markers circle alongside the global shape filters. Hiding markers preserves the lines. Blind roll uses the cash orange at reduced opacity. Preserve the shared legends, ordinal dates and separate lines for sold and replacement orders.
- Use the shared `trade_hover`, `event_customdata` and `trade_date` functions for every panel. The October 2018 roll displayed 3rd Oct 2018 and 5th Jul 2018 in all four browser hovers. The cross-panel regression tests exercise step and partial sales, rolls and opening trades in the four-panel, attribution and cost-basis charts. The shared figure skill now records the convention.
- The classroom formula resets for free on every new closing low and retains the first 2.5% in cash. The modelled version requires a positive bid less replacement ask and retains the one-year expiry. There were 34 versus 19 steps in 2022. Neither sells the original SPY holding to step down.
- The main checkout's local D and D.1 were rebuilt with `python -m pipelines.put_hedging_v2_report` in `venv-stats` with the project root and `src` on `PYTHONPATH`. Browser checks passed and 90 tests passed across `test_put_review.py`, `test_strategy_blotter.py`, `test_skill_references.py` and `test_attribution.py`.

## Next actions in order

1. Reconcile the two checkouts and confirm personal review before UNIFY. Review the current D alongside the original 13-07 acceptance criteria.
2. Plan the funded restatement and the 12-trigger comparison. Reproduce the two existing sale rows first. Extend C and rebuild the consolidated narrative from the same outputs. Check every caption and link locally. The separate standalone remote is a later publication step.
3. Agree the candidate and selection criterion with the user. Record all inspected sizes, strikes, triggers and rules, including the post-review 75% size and 8% step. Freeze the candidate, re-entry policy, pricing, cost gates and benchmark before 13-03 CPCV. Account for overlapping windows, purge leakage and document the embargo and trial count. The existing sample has informed selection. No out-of-sample claim is warranted.

## Working references in the main checkout

- Main and C use `src/pipelines/put_hedging_report.py`, `option_grid_sweep.py`, `option_grid_extension.py` and the corresponding `research/put_option_hedging/put_hedging_report.md` and `option_moneyness_optimisation.md`.
- D uses `research/put_option_hedging/size_and_steps_comparison.py`, `src/pipelines/put_hedging_v2_report.py`, `option_grid_figures.py` and `research/put_option_hedging/put_hedging_v2_report.md` and `put_hedging_v2_appendix.md`.
- Reuse `src/portutils/strategies/` for rules, fills, attribution and scoring, and `src/portutils/viz/` for theme and legend filters. Follow the shared strategy, figure, Markdown and published-writing skills. The Codex project skills in `.agents/skills/` point to the Claude conventions in `.claude/skills/`.
