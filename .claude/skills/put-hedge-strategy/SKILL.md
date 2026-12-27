---
name: put-hedge-strategy
description: The logic, assumptions and settled findings of the SPY put-hedging research in Portfolio-Manager (main report and Appendices A to D). Use automatically before running, changing, reviewing, summarising or drawing any conclusion about the put hedge, including strikes and moneyness, monetisation triggers, premium budgets, reinvestment, crisis protection, medians and scores, in research/put_option_hedging, src/pipelines/option_grid_*.py, src/pipelines/put_hedging_*.py or docs/put-hedging*, even when the user only asks a question about the results. Load strategy-simulation as well when a run is needed, figure-conventions for charts and publish-writing-style for prose.
---

# The put hedge: logic and findings

Read this before saying what the hedge does. It holds what the strategy is, what each comparison keeps fixed, and which findings have been tested. Numbers here date from 2026-12-26. The pages compute theirs from the runs, so if the two differ, trust the runs and update this file.

## The strategy

1. Hold SPY. Buy three-month puts on it, by default at 0.90× the SPY price.
2. Pay each premium by selling SPY. Never borrow, and never keep cash aside for it.
3. Sell every put once SPY closes 8% below its price when the put was bought, if the put is worth at least what it cost.
4. Buy SPY with the proceeds that same day.
5. Buy puts again when implied volatility is back to 18%, or after 126 trading days. A put that expires is replaced at once.

`src/pipelines/option_grid_sweep.py::run_funded` is this strategy. The blind roll never sells early and keeps any surplus from an expiry in cash.

**Puts on another underlying follow that underlying.** SMH puts sell on an 8% fall in SMH since purchase, whether the portfolio holds SMH or SPY. SMH also reopens on its own volatility, at or below the 70th percentile of its previous 252 trading days, because 18% never occurs there. Pass that percentile the volatility from before the window.

## Equal budgets: the rule that is easiest to forget

**Every strike spends the same premium at each purchase.** A deeper put is cheaper, so the hedge buys more of them. At 75% size and typical volatility, that is 0.75 puts per unit of SPY at 0.95×, about 1.9 at 0.90× and about 12 at 0.80×. `BudgetMatchedPutRule` does the sizing.

- "75% size" means three quarters of the original budget **for every strike**. It never means that a deeper strike has a smaller hedge.
- One put per unit at every strike compares spending, not strikes. Do not use it.
- Appendix D and the last section of D.2 vary the size. Nothing else should.

## What has been found

| Finding | Evidence |
|---|---|
| Deeper strikes save more in a crisis, for the same money | At the low of SPY, 0.80× was ahead of 0.95× in 30 of 31 one-year windows with a fall of 20% or more. Median loss avoided: 5.4 points at 0.80×, 4.4 at 0.90×, 3.0 at 0.95× |
| The advantage has a limit | 0.70× saved 3.7 points, as its puts have often decayed before SPY falls 8% |
| Deeper strikes cost more in ordinary years | Median cost 2.9 points a year at 0.80×, 1.7 at 0.90× |
| Deep puts must be sold early | Rolled to expiry, 0.80× lost more than SPY alone in 2007 to 2009 |
| Strikes from 0.85× to 1.00× have similar median scores | 237 one-year windows, 8% trigger |
| Protection in falls does not cost score elsewhere | Rank correlation of the 169 configurations between drawdown windows and the rest: +0.68 |
| 8% is chosen for its cost, not its score | At 0.90×, 8%, 10% and 11% tie at 1.19 and 13% scores 1.17. Median cost is 1.7, 3.1, 3.3 and 4.0 points a year |
| A later sale protects more in large falls | Where the maximum drawdown of SPY was 20% or more, 13% cut it by 8.0 points and 8% by 5.0 |
| Stepping down limits drawdowns more than selling every put, and does not narrow ending equity (Appendix D.2) | Same 237 windows, 156 combinations. Bad drawdown smaller in 154, bad ending equity higher in only 37. At 0.90× and 8%: 19.0% against 23.6%, and $93.83 against $94.63. Without the 2007 to 2009 windows the drawdown gap falls from 4.7 points to about 1 |
| The lowest scores are windows without a sale | All 24 of the worst tenth at 0.90× and 8%, so both rules score the same there. Only the strike or the size moves them: 0.96 at 0.90×, 1.06 at 1.00× |
| Smaller budgets do not rescue strikes near the market | None of 60 combinations from 0.95× to 1.00× at 25% to 75% matches the followed strategy on worst-10% score, bad drawdown and cost together. The five that pass are all at 0.90×, and the 50% step at 8% trails it on drawdown outside 2007 to 2009 (18.6% against 17.3%) |
| Stepping down's higher median score depends on the limit on volatility spikes | 1.24 against 1.19 with it, 1.21 for both without |
| Reinvesting deepens the crisis loss and speeds the recovery | From October 2007 to the low, and from the low to December 2010 |

## Assumptions that move the answer

- **The limit on volatility spikes** is a scaling, not a ceiling: a three-month put receives 48% of any rise in 30-day volatility above 15%, and a one-month put all of it. The separate hard cap of 85% never binds for a three-month put. The limit (`spike_speed`, `src/portutils/strategies/instruments/vol.py::damp_spike`) was fitted to one short spike in November 2026. It is probably too severe for 2008, and takes most from the deepest strikes. It does not suit QQQ or SMH puts, as it treats any volatility above 15% as a spike: over November 2026 the modelled 0.90× SMH put gained 444% against 188% listed (Appendix A.2). Before reporting any comparison of strikes, run it with and without (`fresh_crises`, `fresh_undamped` in `src/pipelines/put_hedging_report.py`).
- **The start date.** A hedge begun in October 2007 shows almost no difference between strikes. Most other dates do.
- **Every window starts its own hedge.** The 237 one-year windows choose the strike and trigger, on their **median** score, reported for all windows and for drawdown, mixed and calm ones. The six named windows (GFC, COVID, 2022 and three calm periods) only illustrate. Slices of one hedge begun in 2006, mean scores and the twenty random windows were dropped on 2026-12-26.

## Explaining a put's price

The split of a put's value (SPY price, implied volatility level, skew slide, time decay) averages each input's effect over all 24 orders of moving the four, so the parts add up exactly to the change. It is not "one input changed, the rest held constant", which leaves a gap. Price it with the run's own `spike_speed`. Appendix A explains each input, and `src/portutils/strategies/attribution.py::attribute_leg` computes it.

## Before stating or withdrawing a finding

1. **Check it against the table above.** If a new result contradicts a finding, treat it as a possible error first. Tell Daniel, and show which single assumption changed it.
2. **Never generalise from one crisis or one start date.** Count the windows, then the separate falls behind them. The 8% sales come from only 17 falls.
3. **Keep protection and score apart.** The median score is mostly ordinary years. Protection is the loss at SPY's low, or the maximum drawdown, in windows with a deep fall.
4. **Read the tested numbers, not the fitted surface.** The cross on a contour marks the top of a smooth surface, not a tested combination.
5. **Change one assumption at a time** when explaining a change (`research/put_option_hedging/self_financing_restatement.py`).
6. **Say "in-sample".** Nothing here has been tested on unseen data.

## Where things are

| Page | Write-up | Built by |
|---|---|---|
| Main report | `research/put_option_hedging/put_hedging_report.md` | `src/pipelines/put_hedging_report.py` |
| Appendix A.2, modelled against listed puts | `research/put_option_hedging/listed_put_prices_report.md` | `src/pipelines/listed_put_prices_report.py` |
| Appendix C, strikes and triggers | `research/put_option_hedging/option_moneyness_optimisation.md` | `src/pipelines/option_grid_sweep.py --publish-only`, with `option_grid_extension.py` |
| Appendix D.2, stepping down by trigger and strike | `research/put_option_hedging/put_hedging_steps_report.md` | `src/pipelines/put_hedging_steps_report.py` |
| Appendix D, size, steps and reinvestment | `research/put_option_hedging/put_hedging_v2_report.md` | `src/pipelines/put_hedging_v2_report.py` |

The Quant Guild comparison stays in Appendix D only, and is left out of the standalone research repository, `danielhalm1407/equity-put-hedging`. `src/pipelines/export_put_hedging.py` makes that copy and stops if any mention is left. Add new pages, modules and tests to its lists.
