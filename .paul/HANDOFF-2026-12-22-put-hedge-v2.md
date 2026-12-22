# Handoff: put hedge V2, re-entry and use of proceeds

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

## Known problem to fix first

The simulator holds one unit of SPY from day one and pays premium from a cash balance that starts at zero. Cash can go negative at no interest, which is free borrowing. This flatters V1 by an unmeasured amount and makes the scan's full-history reinvestment figures unusable. V2 should fund premium by selling SPY, or charge interest, and then restate V1.

## Proposed order of work

1. Fix premium funding and restate V1 on the 237 windows.
2. Haircut spike gains. The listed put gained 186% where the model gained 283%. Add bid/ask costs.
3. Staggered expiries: three smaller puts a month apart, to reduce dependence on the purchase date.
4. Keep part of the hedge on after a sale (for example sell half, or roll down at once), rather than searching for an IV threshold.
5. Split proceeds: a cash reserve first, the rest into SPY by a rule fixed in advance.
6. Test a half-size premium budget.
7. Freeze ONE rule, then run it through CPCV (13-03) and simulated crises.

## Suggested gates before real money (not yet agreed with the user)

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

> Read `.paul/HANDOFF-2026-12-22-put-hedge-v2.md` and start at step 1: fix how premium is funded, then restate V1.
