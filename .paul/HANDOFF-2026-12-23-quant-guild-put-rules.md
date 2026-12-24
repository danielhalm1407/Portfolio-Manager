# Handoff: which Quant Guild put rules to bring into Portfolio-Manager

> **Current plan:** [13-06-PLAN.md](phases/13-walk-forward-validation/13-06-PLAN.md) has the strategy, the tests and the results. This file is the background record; where they differ, the plan is right.

**Date:** 2026-12-23
**Status:** proposal. The user wants to look more closely before anything is built. Do not start coding from this file without their go-ahead.
**Read first:** `.paul/HANDOFF-2026-12-22-put-hedge-v2.md`. It holds the results so far and the order of work. This file adds to its steps 4 and 5 and does not replace it.

## Conclusion

No Quant Guild lecture is a complete, realistic put hedge. Three of them each supply one usable part, and Portfolio-Manager already has the realistic pricing they lack.

| Part Needed | Best Source | What to Take | What to Leave |
|---|---|---|---|
| When to take money from the put | Lecture 116 | Harvest when the put reaches a new high, after the premium is repaid | Its pricing and its results |
| When to buy shares with it | Lectures 121 and 126 | At a fixed reset, buy only if the period ended down 5% or more | The free collar, and simulated prices |
| How to pay for the put | Lecture 138 | Hold fewer shares to pay the premium. Done in step 1 as `fund_premium=True` | The sale date, which is hindsight |
| A sanity check | Lecture 120 | A put held to expiry, with no selling rule, as a comparison case | The "rolling put" chart. It is a formula that is told the crisis dates |

## What each lecture does

- **116, long put, not a collar.** One at-the-money SPY put bought on 3 January 2022, valued at strike minus price, with no expiry. Each new high is taken as cash. The first 2,500 repays the premium and the rest buys SPY that day.
- **121 and 126, collar, same code.** Long put 10% below, short call 28% above, renewed every 63 trading days. Valued at strike minus price, which is correct at the quarter end because the options expire then. The collar is assumed to be free. At 45% volatility it would cost about 2.4% a quarter.
- **138, long put.** Priced with Black-Scholes, sold once on the exact 2025 low, all proceeds into CAT and NVDA.
- **120, long put.** One-year Nvidia put, 12 contracts, never sold early.

## Why 116's result should not be used

Rerun on 2026-12-23 with IBKR daily closes, start value 100,000, to 7 December 2026:

| Case | Final Value | Largest Fall |
|---|---|---|
| Buy and hold from January 2022 | 150,958 | 25.4% |
| 116 as written: 2.5% buys full cover | 186,779 | 19.0% |
| 2.5% buys what it could afford, 34% cover | 158,208 | 19.8% |
| Full cover, paying about 6.9% | 171,035 | 19.0% |

- The last two rows assume a one-year put at 20% volatility. They are still generous, because cash is counted at intrinsic value.
- Taking cash while staying protected means selling the put and buying one with a lower strike. With SPY at 430 against a 477.71 strike, nine months left and 25% volatility, that raises about 30 a share, not 48.
- The put is bought on the highest close before the 2022 fall. It is one start date and one path.

## Proposed experiments

Keep the existing order. Step 3 (staggered expiries) is unaffected.

**Step 4, keep part of the hedge on after a sale.** Add 116's rule as a candidate, priced realistically:

1. When the put is worth at least a set multiple of its cost, and at a new high by a set margin, sell it and buy a lower strike with the same expiry.
2. Keep the difference as cash. Charge `half_spread` on both trades and use `spike_speed`.
3. Compare it with selling everything (V1), selling half, and holding to expiry (120).

It would be a new rule beside `PortfolioBudgetPutRule` in `src/portutils/strategies/rules/options.py`. The base class sells the whole position in `_monetise`, so a strike move needs its own path. Taking cash at every new high would trade on 29 or more days in a year like 2022, so a minimum step is needed or costs will dominate.

**Step 5, split the proceeds.** Add 126's rule as a candidate:

1. Fill a cash reserve first.
2. At each 63-day reset, buy SPY with the rest only if the period ended down 5% or more.
3. Compare it with cash only, and with buying on the day of sale.

`RollingCollarRule._on_roll` already does the buying step for the collar. The same decision needs to work for a put with no short call.

**Tests both need:** premium funded, haircut and spread switched on, all 237 one-year windows, start dates moved by a few weeks, and 2007-09 shown separately. Fix the parameters before looking at results.

## A warning from the results already in hand

V1's proceeds test found that reinvesting recovers cost in a typical year but gives back much of the protection in a long crisis. The 2007-09 drawdown went from 40.6% with cash to 51.9% when SPY was bought on the day of sale. 116 and 138 look good partly because 2022 and 2025 recovered. A rule that buys on the way down must be judged on 2007-09 as well.

Both cost gates already fail at step 2 (2.5 points against 2, and 6.0 against 5). Neither idea lowers the premium. They can only improve what is recovered, so they may not be enough on their own.

## Decisions for the user (answered 2026-12-23, see the next section)

1. Which aim comes first: cash in a crisis, or more SPY after a fall? The same money cannot do both.
2. Is giving up gains above 28% a quarter acceptable? If so, a properly priced collar is a third way to lower the cost, and `RollingCollarRule` exists to test it.
3. Are the 2-point and 5-point cost gates right? They were suggested, not agreed.

## Decisions made by the user, 2026-12-23

1. **Proceeds:** cash first, then SPY. Fill a fixed reserve, and only the rest may buy SPY.
2. **Upside cap:** no. Collars are dropped, so do not test `RollingCollarRule` as a candidate.
3. **Cost gates:** keep 2 points in the median window and 5 points in a window with no sale.

**What follows from them.** Step 5 cannot change a window in which nothing is sold, and step 4 can only do so if its rule sells earlier than V1's. The no-sale cost is 6.0 against a gate of 5, no strike passes, and collars are out. A smaller premium budget (step 6) is therefore the main way left to pass that gate, and it should be settled first.

Quick check of size, same 237 windows, full haircut and 2% spread, `hedge_ratio=0.5`. In-sample, run from a scratch script and not saved:

| 0.90x, 8% Trigger | Full Size | Half Size | Gate |
|---|---|---|---|
| Median cost, points | 2.5 | 1.2 | 2 |
| Median cost, windows with no sale | 6.0 | 3.0 | 5 |
| Smaller drawdown than SPY | 90% | 90% | 75% |
| Bad drawdown (SPY 30.1%) | 23.5% | 26.4% | none |
| 2007-09 drawdown (SPY 56.5%) | 42.0% | 49.0% | none |

- Half size passes every gate, but gives roughly half the protection. The drawdown gate counts how often the fall is smaller, not by how much, so it cannot tell the two apart.
- Cost scales almost in line with size, so about 80% should just pass both cost gates. That is an estimate, not a run.

**Proposed settings, not yet agreed.** Written before any step 4 or 5 result was seen, but after seeing the sizes of V1's past sales:

- **Size:** 75% of the V1 budget (`hedge_ratio=0.75`), with 50% and 100% shown beside it.
- **Step 4:** when the put is worth 2 times what it cost, sell it and buy a put at 0.90x of the current price with the same expiry. The new put must double in turn before the next move, which is the minimum step. Compare with selling everything, selling half, and holding to expiry.
- **Step 5 reserve:** two purchases' worth of premium, about 3% of the portfolio at full size (a purchase averages 1.4%). V1's sales from 2006 to 2026 raised 1.6% to 9.5% of the portfolio, so a typical sale of about 5% fills the reserve and leaves some for SPY. Premium is still paid from cash first, so the reserve keeps the hedge going without selling SPY in a fall.
- **Step 5 buying rule:** at each 63-day reset, buy SPY with cash above the reserve only if the period ended down 5% or more.

## Where the detail is

In the private Obsidian vault, under `Knowledge/Building Projects/`:

- `Project knowledge/Different ways to use puts to hedge.md`: comparison, ranking, and which lectures are collars.
- `Examples and resources/QuantGuild Library/`: explanatory notes inside the folders for lectures 116, 120 and 138, the rest under `Lecture notes/`, and the sortable `Quant Guild lectures.base`.

This repository is public, so summarise the vault here and do not copy its text.

## Other loose ends

- The Quant Guild repository belongs to the lecturer and is read-only. Local changes there are uncommitted. The user has not decided whether to make a private copy.
- `ibkr_data.py` in lecture 116 got no answer from TWS on port 7497 on 2026-12-23. The cause was not investigated. The cached IBKR prices in `data/raw/market/price_store_20261208_092228/ibkr/` were used instead.

## To resume

> Read `.paul/HANDOFF-2026-12-22-put-hedge-v2.md`, then `.paul/HANDOFF-2026-12-23-quant-guild-put-rules.md`. The three decisions are made. Confirm the proposed settings with me, then settle size (step 6) before steps 4 and 5.
