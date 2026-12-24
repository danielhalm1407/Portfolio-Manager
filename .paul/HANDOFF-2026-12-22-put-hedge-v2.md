# Handoff: put hedge V2, re-entry and use of proceeds

> **Current plan:** [13-06-PLAN.md](phases/13-walk-forward-validation/13-06-PLAN.md) has the strategy, the tests and the results. This file is the background record; where they differ, the plan is right.

**Date:** 2026-12-22
**Read first:** this file, then `research/put_option_hedging/put_hedging_report.md`.
**Question to settle:** is a rolled and monetised SPY put hedge good enough to use with real money, and with which re-entry rule and use of proceeds?

## Where things stand

- V1 is finished. Report and Appendices A to C are merged here (PR #13, `8f97eeb`) and copied to the public repo `danielhalm1407/equity-put-hedging` (`e1fe9ff`).
- V2 work happens in Portfolio-Manager. It moves to its own repo only if it proves itself. Do not add it to `equity-put-hedging`.
- V1 hedge: 0.90x strike, sell at an 8% drawdown if worth at least cost, 63-day puts, buy back at IV <= 0.18 or after 126 trading days, proceeds held in cash.
- User's concerns: too long unhedged, idle cash, limited benefit from other underlyings. Proceeds should serve two aims: cash when it is needed, and buying SPY after a fall.

## What V1 costs, over 237 one-year windows

- Smaller drawdown than SPY in 86%. Median cost 2.0 points of return; more than 7 points in the worst tenth.
- No put was sold in 70 windows (30%). Those cost a median of 5.4 points.
- Gross premium averages 7.9% of starting value a year. Sales are what bring the net cost down.

## Exploratory test, 2026-12-22

Script: `research/put_option_hedging/reentry_and_reinvestment_scan.py` (45 seconds). In-sample, modelled prices, no trading costs. "Bad drawdown" is the 90th percentile; SPY's is 30.1%.

| Buy Back When | Time Unhedged | Median Score | Median Cost | Bad Drawdown | 2007-09 Return | 2007-09 Drawdown |
|---|---|---|---|---|---|---|
| IV <= 0.18 or 126 days (V1) | 17% | 1.24 | 2.0 | 23.5% | -32.3% | 40.6% |
| IV <= 0.18 or 63 days | 15% | 1.24 | 2.1 | 23.0% | -34.4% | 43.1% |
| IV <= 0.18 or 21 days | 9% | 1.21 | 2.7 | 23.9% | -28.4% | 37.3% |
| IV <= 0.22 or 126 days | 9% | 1.23 | 2.3 | 23.6% | -42.9% | 50.2% |
| IV <= 0.25 or 126 days | 6% | 1.20 | 2.9 | 23.7% | -43.1% | 50.3% |
| IV <= 0.30 or 126 days | 4% | 1.21 | 3.3 | 20.0% | -36.5% | 44.2% |
| Any IV (at once) | 1% | 1.22 | 3.4 | 19.3% | -30.0% | 35.3% |

- Buying back sooner does not improve the typical year and costs more. Buying back at once helps in the worst years.
- The order is uneven, and 2007-09 is one path. Do not pick a threshold from this table.
- V1 was unhedged for 71% of 2007-09, so the concern is valid for long crises.

| V1 Hedge, Proceeds | Median Score | Median Cost | Bad Drawdown | 2007-09 Drawdown |
|---|---|---|---|---|
| Held in cash | 1.24 | 2.0 | 23.5% | 40.6% |
| SPY on the day of sale | 1.19 | 1.1 | 25.9% | 51.9% |
| SPY in thirds after 1, 2 and 3 months | 1.22 | 1.8 | 23.7% | 50.0% |

- Reinvesting recovers cost in a typical year and gives back much of the protection in a long crisis.
- The same cash cannot serve liquidity and reinvestment. A split is needed.

## Step 1 done, 2026-12-23: premium funding

`run_config(fund_premium=True)` now sells SPY whenever cash cannot cover a premium (`SellToFundRule` in `src/portutils/strategies/rules/options.py`, tests in `tests/test_premium_funding.py`). The default is still off, so published V1 pages do not change. Script: `research/put_option_hedging/premium_funding_restatement.py`. In-sample, modelled prices, no trading costs.

| Chosen Hedge, 237 One-Year Windows | V1 as Published | Premium Funded by Selling SPY |
|---|---|---|
| Median score | 1.24 | 1.30 |
| Smaller drawdown than SPY | 86% | 89% |
| Median cost, points of return | 2.0 | 2.1 |
| Mean cost | 0.0 | 0.4 |
| Cost exceeded in the worst tenth | 7.0 | 7.7 |
| Median cost, 70 windows with no sale | 5.4 | 5.9 |
| Bad drawdown (90th percentile) | 23.5% | 22.2% |
| Largest free overdraft, share of starting value | 4.4% median, 19.7% worst | none |
| Return, 2006 to 2026 | 593% | 545% |

- The overdraft flattered V1's return, by 0.3 points in the median window and 0.4 on average. It did not flatter the drawdown: borrowing kept more SPY in the portfolio.
- Do not read the higher score as a better hedge. The funded version holds about 4% less SPY by the end of a typical year, and the score rewards that on its own: the same smaller holding with no puts scores 1.04, which accounts for nearly all of the rise from 1.24 to 1.30.
- 0.90x is still the best strike at the 8% trigger (1.300, with 0.925x at 1.295). Other triggers were not rerun.
- The gate of a median cost at or below 2 points is now narrowly missed (2.1), and the 5-point gate for years with no sale is missed (5.9), before any trading costs.

## Step 2 done, 2026-12-23: spike haircut and bid/ask costs

Both are options on the put rule, off by default: `spike_speed` (uses `damp_spike` in `src/portutils/strategies/instruments/vol.py`) and `half_spread`. Tests: `tests/test_put_costs.py`. Script: `research/put_option_hedging/spike_and_spread_restatement.py`. All cases fund premium by selling SPY. In-sample.

| 0.90x, 8% Trigger, 237 One-Year Windows | Step 1 | Half Haircut, 2% Spread | Full Haircut, 2% Spread | Full Haircut, 5% Spread |
|---|---|---|---|---|
| Median score | 1.30 | 1.27 | 1.26 | 1.24 |
| Smaller drawdown than SPY | 89% | 89% | 90% | 89% |
| Median cost, points of return | 2.1 | 2.5 | 2.5 | 2.8 |
| Median cost, windows with no sale | 5.9 | 6.0 | 6.0 | 6.1 |
| Median sale price as a multiple of cost | 3.2 | 2.9 | 2.8 | 2.7 |
| 2007-09 return (SPY -48.5%) | -31.6% | -32.9% | -34.1% | not run |
| 2006 to 2026 return (SPY 466%) | 545% | 510% | 486% | not run |

- **Gates:** the drawdown gate passes (90% against 75%), in-sample only. Both cost gates fail (2.5 against 2, 6.0 against 5).
- **Strike:** with the full haircut and 2% spread, 0.90x and 0.925x score the same (1.255 and 1.254). 0.925x is slightly cheaper (2.3 points, 5.6 with no sale) and has a smaller drawdown than SPY in 93% of windows. No strike from 0.70x to 1.00x passes either cost gate, so changing the strike does not fix the cost.
- **Haircut:** a 30-day volatility is restated for the option's own remaining life. Fitted to the listed SPY 0.90x put on 28 days, it gives +185% for the November sell-off against +186% listed and about +281% before. On the ES March 2027 put it cuts the error after 27 October from about 2.6 to 0.9 volatility points, but it made calm days worse, so it applies only above 15% volatility.
- **Limits:** the haircut rests on one short spike. In a long crisis such as 2008 it is probably too harsh, hence the half-strength case. The 2% spread is an assumption: last trades sat a median 1.5% from the midpoint, 5.5% in the worst tenth. No quoted bid/ask history was available, and spreads widen in a crash.
- **Correction needed on the published Appendix A** (`option_ladder_prices_probe.md`, and the same reading in `ibkr_options_probe.md`): both blame the skew of out-of-the-money volatility. By 20 November the 695 put was at the money (SPY 689.81), so skew added almost nothing. The gap is tenor: 30-day volatility was applied to a four-month put. Not edited, because it is published prose.

## Outside reference: Quant Guild lecture 138

"How to Protect your Stock Portfolio Against a Market Crash", `crash.ipynb`. It sells a 1.5x at-the-money SPY put at the exact 2025 low (8 April) and puts all proceeds into CAT and NVDA the same day. The date is found with hindsight, so it is not a usable rule. Selling and reinvesting one day later ends at 163 instead of 191 (start 100, no hedge 148). It pays the premium by holding fewer shares, as step 1 now does. Its second example, a 95/85 put spread against a 90 put, is relevant to step 4.
The usable rules are in lectures 121 and 126: at each 63-day reset, reinvest all available hedge cash if the period's return is -5% or worse. Both use simulated prices and a free collar (long 0.90x put, short 1.28x call, no premium), so take the rule, not the results. `RollingCollarRule` already carries that rule.

## Known problem to fix first (fixed 2026-12-23, see above)

The simulator holds one unit of SPY from day one and pays premium from a cash balance that starts at zero. Cash can go negative at no interest, which is free borrowing. This flatters V1 by an unmeasured amount and makes the scan's full-history reinvestment figures unusable. V2 should fund premium by selling SPY, or charge interest, and then restate V1.

## Proposed order of work

1. Done 2026-12-23. Fix premium funding and restate V1 on the 237 windows.
2. Done 2026-12-23. Haircut spike gains. The listed put gained 186% where the model gained 283%. Add bid/ask costs.
3. Staggered expiries: three smaller puts a month apart, to reduce dependence on the purchase date.
4. Keep part of the hedge on after a sale (for example sell half, or roll down at once), rather than searching for an IV threshold.
5. Split proceeds: a cash reserve first, the rest into SPY by a rule fixed in advance.
6. Test a half-size premium budget.
7. Freeze ONE rule, then run it through CPCV (13-03) and simulated crises.

## Gates before real money (cost gates agreed with the user 2026-12-23)

- Survives steps 1 and 2 with a smaller drawdown than SPY in at least 75% of held-out windows.
- Median cost at or below 2 points, and at or below 5 points in a year with no sale.
- Results do not reverse when the start date moves by a few weeks.
- Two quarterly cycles in the paper account, with fills compared to the model.
- Then start at half size or less.

## Practical constraint

One SPY contract covers 100 shares, and the V1 budget holds about 2.5 puts per share. One contract therefore matches roughly 40 shares of SPY, or about $30,000. Smaller holdings cannot follow the rule exactly, and staggering multiplies the minimum.

## Still open from V1

- GitHub Pages is not yet switched on for `equity-put-hedging` (Settings, Pages, `main`, `/docs`).
- Check whether IBKR and Yahoo terms allow the data to be public.
- Then point the Portfolio-Manager front page at the new site and remove the duplicate report. Making this repo private comes last.

## To resume

> Read `.paul/HANDOFF-2026-12-22-put-hedge-v2.md` then `.paul/HANDOFF-2026-12-23-quant-guild-put-rules.md`. Confirm the proposed settings with me, then settle size (step 6) before steps 4 and 5, with `fund_premium=True`, `spike_speed=SPIKE_SPEED` and `half_spread=0.02`.
