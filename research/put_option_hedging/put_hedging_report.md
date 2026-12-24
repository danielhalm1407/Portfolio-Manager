# Hedging an equity portfolio with put options

## Abstract

Does holding put options against SPY, the S&P 500 ETF, improve on holding SPY alone? I find that over most one-year periods it does, for a small cost in return. Of {{year_n}} one-year periods between 2006 and 2026, one starting each month, the hedged portfolio had a smaller maximum drawdown than SPY in {{year_dd_n}} ({{year_dd_share}}). The median drawdown was {{year_dd}} against {{year_spy_dd}} for SPY, at a median cost of {{year_cost}} percentage points of return.

The strategy monetises its puts during drawdowns rather than always holding them to expiry, which contributes most for strikes further below the market. I buy three-month puts, sell them once SPY falls 8% from its peak, and repurchase either when a put expires or, after a sale, once implied volatility has fallen. The exact strike matters less, as strikes between 0.875× and 0.975× of the SPY price perform similarly, and I follow the 0.90× strike throughout.

<div class="callout">

**Main limitation: timing.** The size of the benefit depends on how long before a fall the put was bought, on how expensive volatility was at purchase, and on a few extreme days ([detail below](#results-depend-significantly-on-timing)). The sample is also small: the {{grid_n}} one-year periods used to choose the hedge overlap, and amount to only about {{grid_effective}} separate years. This is a research result and not a strategy ready to trade.

</div>

## Over most periods, the hedge reduces drawdown for a small cost in return

The table below starts a new hedge at the beginning of each month since 2006 and compares it with SPY over four lengths of time. The score divides relative wealth by relative drawdown, so a score above SPY means that the reduction in drawdown outweighed any return given up.

{{length_table}}

The benefit grows with time, as a longer period is more likely to contain a fall. The cost is not always small: in one of every ten one-year periods, the hedge gave up more than {{year_cost_p90}} percentage points of return.

**Every hedge starts afresh.** Each result in this report opens the hedge on the first day of the period shown. A hedge already running since 2006 looks better, with a smaller drawdown than SPY in {{running_dd_share}} of one-year periods, partly because its earlier sales had built up cash. An investor starting today has no such cash.

These periods overlap heavily and include the history used to choose the hedge, so the percentages describe the past rather than the probability of a future result.

## The hedge is bought quarterly and sold on an 8% drawdown

- **Buy** a put with 63 trading days to expiry, corresponding approximately to one quarter, and replace it at expiry.
- **Sell** once SPY closes 8% below its peak, provided the put is worth at least what it cost ([reason in Appendix C](../../docs/optimisation/index.html#the-drawdown-trigger-is-restricted-to-hedges-that-have-earned-their-premium)).
- **Wait** to buy again until implied volatility falls back to 18%, or until 126 trading days have passed.
- **Spend** the same premium at each purchase, whichever strike is chosen. A cheaper put therefore means more contracts rather than a smaller hedge ([Appendix C](../../docs/optimisation/index.html#each-strike-is-allocated-the-same-premium-budget)). A budget set as [a fixed share of the portfolio](../../docs/optimisation/index.html#a-fixed-share-of-portfolio-value-as-an-alternative-budget) is an alternative.

An outright put is used because the monetisation decision proved largely separable from the choice of structure, with put spreads and collars differing mainly in financing cost ([Appendix B](../../docs/validation/index.html#what-this-supports-and-what-it-does-not)). At-the-money puts are excluded as a practical choice, as they cost roughly 14% of notional a year ([Appendix A](../../docs/probing/index.html#protection-costs-fall-sharply-as-the-strike-falls)).

## Selling the put realises a gain that rolling gives back

Buying and rolling a put, without ever selling it early, can give a smoother path. As SPY falls, the put gains by construction and offsets part of the loss each day. This is clearest close to the money: through the crisis, a 0.95× put held to expiry reduced annualised volatility to {{roll95_vol}}, against {{roll_spy_vol}} for SPY.

Those gains are unrealised, however, and decay if the put is held. The 0.95× roll still lost {{roll95_loss}} through the crisis, and over the full history it returned {{roll95_full_ret}}, against {{full_spy_ret}} for SPY. At 0.90×, rolling lost {{roll_loss}}, more than SPY itself ([rolling deeper puts in Appendix C](../../docs/optimisation/index.html#a-blind-roll-of-deep-out-of-the-money-puts-loses-more-than-it-protects)). Selling the same put on an 8% drawdown reduced that loss to {{sell_loss}}.

The advantage of selling [depends on the strike](../../docs/optimisation/index.html#monetisation-rescues-deep-strikes-from-time-decay-but-has-a-marginal-impact-on-the-near-strike). Over one-year periods, selling raises the median score of the 0.90× put from {{roll_grid_median}} to {{grid_median}}. At 0.95×, rolling and selling score almost the same, at {{roll95_grid_median}} and {{sell95_grid_median}} ([grid in Appendix C](../../docs/optimisation/index.html#restarted-in-every-window-strikes-nearer-the-market-score-best)).

A sale also provides cash when prices are low. Over the medium to long term, this could be reinvested in SPY as others sell, adding exposure ahead of a recovery. These results do not include that step, as proceeds are held in cash. [Initial results](#initial-results-show-that-reinvesting-raises-the-long-run-return-yet-deepens-the-loss-in-a-long-crisis) of adding it are set out below.

The figure below holds the strike at 0.90× through the crisis and changes one thing: whether the put is rolled at expiry or sold on an 8% drawdown.

## Deeper strikes protect more in the crisis, yet one window cannot settle the strike

The next figure holds the 8% trigger fixed through the same crisis and changes only the strike. Every strike spends the same premium, so a deeper strike buys more contracts and gains more when it is sold ([equal budgets in Appendix C](../../docs/optimisation/index.html#an-equal-premium-budget-allows-deep-out-of-the-money-puts-to-exhibit-strong-crisis-performance)). The loss narrows from {{strike95_loss}} at 0.95× to {{strike80_loss}} at 0.80×, against {{roll_spy_loss}} for SPY.

In the calm market of 2013 to 2015, no put was sold and every strike spent the same premium. The strike therefore made almost no difference, with a return of {{strike80_calm}} at 0.80× and {{strike95_calm}} at 0.95×. One crisis would favour the deepest strike, so the choice rests on many periods.

## The median score supports a range of strikes just below the market

Each configuration receives one score, its final wealth relative to SPY divided by its maximum drawdown relative to SPY. SPY therefore scores 1, and a higher score represents a better balance of return and drawdown ([derivation in Appendix C](../../docs/optimisation/index.html#the-relative-score-measures-performance-against-spy-on-a-common-scale)). I score 13 strikes and seven selling rules. Each hedge is started at the beginning of a month and held for one year, giving {{grid_n}} periods.

Configurations are ranked by their median score, because a few exceptional periods can dominate a mean ([example in Appendix C](../../docs/optimisation/index.html#across-twenty-random-windows-the-robust-optimum-is-085-with-an-8-trigger)). With the 8% trigger, strikes from 0.875× to 0.975× have median scores between {{plateau_lo}} and {{plateau_hi}}, too close to separate.

I follow 0.90× with an 8% trigger, which has a median of {{grid_median}} and scores above SPY in {{grid_wins}} of {{grid_n}} periods. It is not the single best configuration. A {{best_strike}}× strike with a {{best_trigger}} trigger scores {{best_median}}, a difference too small to rely on given about {{grid_effective}} separate years of history.

The choice of periods also affects the result. Over {{n_windows}} random windows of two months to two years, with each hedge again started afresh, the best median at the 8% trigger is at {{random_best_strike}}×. {{n_short}} of those windows last no longer than a single put, however, so they barely test the rule for selling ([comparison in Appendix C](../../docs/optimisation/index.html#restarted-in-every-window-strikes-nearer-the-market-score-best)).

### The strike balances time decay against the gain in a fall

A put struck close to the market keeps its value for longer, but gains by a smaller multiple when the market falls. A put struck far below can gain many times its cost, yet loses its value quickly if no fall arrives ([illustration in Appendix C](../../docs/optimisation/index.html#deeper-out-of-the-money-puts-carry-more-convexity-and-decay-faster)). The best strike sits between the two.

Below, I fix the trigger at 8% and fit a penalised B-spline to the median score at each strike. It peaks at {{spline_peak}}× and is nearly flat from 0.875× to 0.975×. This is a rough relationship and not a precise optimum. Fitted to every individual score, the strike explains only {{spline_all_r2}} of the variation, as the market conditions in each period matter far more ([method in Appendix C](../../docs/optimisation/index.html#a-penalised-spline-lets-the-data-choose-its-smoothness)).

The best strike also depends on the market. The legend of the figure adds the median for each type of period, along with the best and worst period at each strike. In periods where SPY fell by at least 10%, the median is highest at {{drawdown_strike}}×, whereas in mixed periods it keeps rising to {{mixed_strike}}×. Only {{calm_n}} of the {{grid_n}} periods count as calm, so their median is a weak guide.

A strike nearer the market is also more dependable. At-the-money puts scored above SPY more often, in {{grid_wins100}} of {{grid_n}} periods, but by a smaller margin.

### A surface over strike and trigger shows that deeper strikes need an early sale

The figure below extends the fit to both choices ([method in Appendix C](../../docs/optimisation/index.html#extending-the-fit-to-both-parameters-with-a-tensor-product-surface)), using the median score of every strike and drawdown trigger tested. It shows two routes to a similar score. A put close to the market scores well whether it is sold early or simply rolled, and the highest point of the surface is there, at {{surface_strike}}× with a {{surface_trigger}} trigger. A put further below the market needs an early sale, and its score falls away once the trigger is deeper than about 10%. The chosen 0.90× and 8% sits where the two regions meet. The grid of scores behind the surface is in [Appendix C](../../docs/optimisation/index.html#restarted-in-every-window-strikes-nearer-the-market-score-best).

The recent energy shock shows what the trigger changes. In March 2026, SPY fell {{spy_fall}}, so an 8% trigger sold the hedge and a 10% trigger did not. For the 0.95× put, the 8% trigger gave the higher return over the year, at {{spy_095_t08_ret}} against {{spy_095_t10_ret}}. For the 0.90× put, the 10% trigger did better, as it sold a day later in November ([both triggers compared in Appendix C](../../docs/optimisation/index.html#an-8-trigger-would-have-monetised-the-spy-hedge-in-march-as-well-as-november)). Across many periods, 8% is chosen for [robustness rather than for the highest score](../../docs/optimisation/index.html#the-drawdown-trigger-must-be-chosen-for-robustness-rather-than-for-its-in-sample-optimum).

## The hedge helps most in a crisis, at a cost in rising markets

Each hedge below starts on the first day of its period. Returns exclude dividends, both for SPY and for the hedged portfolio.

{{period_table}}

The hedge reduced the loss in the crisis by about 16 percentage points. It cost about {{calm_cost}} points of return in the calm period and {{mixed_cost}} in the mixed one, where the drawdown was also slightly larger than that of SPY. Over the full history, the hedged portfolio returned {{full_cagr}} a year against {{full_spy_cagr}} for SPY, although that lead is fragile. Appendix C compares every strike across [three crises](../../docs/optimisation/index.html#in-crises-every-strike-reduces-maximum-drawdown-relative-to-spy) and [three calm markets](../../docs/optimisation/index.html#in-calm-markets-hedging-costs-become-more-pertinent-and-deeper-strikes-cost-more).

A broader diversifier is an alternative to paying for puts. A fixed holding in energy, however, reduced drawdown mainly [where energy drove the fall](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall).

Each figure below carries three panels: the hedged portfolio against SPY, the value of the put as a multiple of its premium, and implied volatility. Triangles mark the opening and the sale of a hedge, diamonds mark a scheduled replacement, and bars at the top of the lower panel mark time spent unhedged.

### In the crisis, the hedge was sold four times, the last at 5.3 times its cost

After the sale in September 2008, implied volatility stayed too high to buy again until the 126-day limit reopened the hedge in March 2009. The portfolio was therefore unhedged for the worst of the fall, yet entered it from a higher level.

### In the calm period, every put was replaced without a sale

SPY never fell 8% from its peak, so the trigger was not reached. Puts briefly reached up to 3.9 times their cost, yet still expired almost worthless.

### In the mixed period, one sale did not cover the cost of the hedge

The hedge was sold in October 2020 at 1.8 times its cost. The other puts lost their value as the market rose, and the hedged portfolio finished behind SPY on both return and drawdown.

### In 2026, the hedge was sold in both falls

**I also conducted a deeper analysis of 2026, which I strongly recommend reading alongside this section** ([full analysis in Appendix C](../../docs/optimisation/index.html#deconstruction-of-approaches-to-protection-in-2026-from-the-iran-war-to-the-ai-sell-off)). It asks whether a different hedge would have worked better, and sells puts on a 10% drawdown rather than 8%, so its returns differ from those in the table above.

- **Puts on a different underlying did not work better.** Beneath the index, money rotated between sectors, and semiconductors fell much further than SPY. Puts on QQQ or on SMH, the semiconductor ETF, might therefore have been expected to pay more. For the same premium, a SPY holding returned {{cross_qqq_ret}} with QQQ puts and {{cross_smh_ret}} with SMH puts, against {{cross_spy_ret}} with SPY puts, and none of the three had a clearly smaller drawdown. Much of the lead of the SPY puts came from one sale at the November low ([summary comparison](../../docs/optimisation/index.html#summary-comparison), [each underlying on its own](../../docs/optimisation/index.html#individual-comparisons-of-each-underlying)).
- **A larger holding in energy worked better, but only in this kind of shock.** Spending the put premium on XLE, the energy sector ETF, changed little, with a return of {{spy_div_ret}} and a drawdown of {{spy_div_dd}} ([put hedge against energy](../../docs/optimisation/index.html#an-energy-diversifier-funded-by-the-same-budget-fell-behind-the-put-hedge-on-spy-and-qqq-once-the-ai-sell-off-arrived)). Holding {{mix_weight}} of the portfolio in XLE returned {{spy_mix_ret}} with a drawdown of {{spy_mix_dd}}, ahead of the hedge followed here on both. The same holding deepened the drawdown in the COVID crash ([energy across seven windows](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall)).

In the figure below, the hedge was sold on {{y26_90_8_sold1}} at {{y26_90_8_mult1}} times its cost, and on {{y26_90_8_sold2}} at {{y26_90_8_mult2}} times. The shaded period played no part in choosing the hedge.

## Primary limitations

### Results depend significantly on timing

**A put bought too long before a fall has little left to give.** Close to expiry, a put barely responds to a fall in SPY or a rise in volatility. By March 2026, the put bought in January was close to expiry and sold for only {{y26_90_8_mult1}} times its cost. A 0.85× put bought on the same day was worth less than it cost, so it was not sold, and that hedge returned {{y26_85_8_ret}} for the year against {{latest_ret}} ([Appendix C](../../docs/optimisation/index.html#the-deep-puts-lost-their-value-because-the-trough-came-with-little-time-left-on-the-leg)).

**A put bought when volatility is already high has less to gain.** Its premium is expensive at purchase, so a later spike raises it by a smaller multiple. Where SPY fell more than 5% during the life of a 0.90× put, those bought with implied volatility above 18% peaked at a median of {{entry_high_mult}} times their cost, against {{entry_low_mult}} times for those bought at or below it. The rule waits for volatility to fall only after a sale, and not at a scheduled replacement.

**One day can change the outcome.** In November 2026, the 8% trigger sold on {{y26_90_8_sold2}} at {{y26_90_8_mult2}} times cost. A 10% trigger sold on {{y26_90_10_sold1}} at {{y26_90_10_mult1}} times cost, and returned {{y26_90_10_ret}} over the year.

**A few days account for the long-run lead.** The hedged portfolio ended {{lead_all}} ahead of SPY. Without its best three days relative to SPY ({{best_days}}), it would have ended {{lead_ex3_behind}} behind. These were volatility spikes, when modelled option prices are least reliable.

### The evidence is in-sample and rests on modelled prices

**Out-of-sample evidence is limited.** Only the period after 18 September 2026 played no part in the scoring. SPY returned {{unseen_spy}} over it, against {{unseen_ret}} for the hedge started in January. This is encouraging, but it is one sell-off over 11 weeks.

**Option prices are modelled.** They use historic implied volatility rather than option quotes, and overstate the response to a volatility spike. For a 0.90× SPY put in the November 2026 sell-off, the model gained 283% against 186% for the listed contract ([Appendix A](../../docs/probing/index.html#modelled-puts-gain-more-than-listed-puts-in-a-volatility-spike)).

**Trading costs are excluded.** This flatters deep out-of-the-money puts most, as they require more contracts. [Appendix D](../../docs/put-hedging-v2/index.html) includes a spread on every put.

The supporting tables are in [Appendix C](../../docs/optimisation/index.html#the-chosen-hedge-reduces-drawdown-in-most-years-yet-its-long-run-lead-rests-on-a-few-days).

### The next iteration of the strategy is to put the proceeds to use

- **Reinvesting in the market.** Proceeds from a sale would buy more SPY after a fall, testing whether the hedge can fund purchases at lower prices. Initial results follow, with the full analysis in [Appendix D](../../docs/put-hedging-v2/index.html).
- **Meeting a need for cash.** An investor who needs liquidity during a fall could sell the put, realising its gain, rather than sell the equity holding at a loss.

### Initial results show that reinvesting raises the long-run return, yet deepens the loss in a long crisis

Below, I compare five ways of selling the puts, each at three sizes of hedge, over {{d_n}} one-year periods. V1 is the strategy followed in this report, which keeps the proceeds in cash. The other four buy SPY with them. These results include a 2% spread on puts and sell SPY to pay for premiums, so V1 looks worse here than above.

At three quarters of the original size, buying SPY after each sale returned {{d_all8_full_ret}} between 2006 and 2026, against {{d_v1_full_ret}} when the proceeds stayed in cash and {{d_spy_full_ret}} for SPY. The purchases came too early in the 2007 to 2009 crisis, however, and the maximum drawdown rose from {{d_v1_crisis_dd}} to {{d_all8_crisis_dd}}. Stepping down to cheaper puts as SPY falls protected best in the worst periods, yet returned {{d_down_full_ret}} and finished behind SPY. No rule was best on both return and protection. All of these results are in-sample.

### Reliability must be further tested before the hedge can be traded

- **Combinatorial purged cross-validation (CPCV)** would repeat the selection on many combinations of training and held-out periods, testing the method of choosing a hedge rather than one hedge.
- **Simulated markets**, for instance from a GARCH model in which volatility changes over time, would test falls of different speeds and depths.
- **Staggered expiries** would split the budget across puts expiring at different times, reducing the dependence on when any one put was bought.
- **Option quotes and trading costs** would replace modelled prices.

The [closing assessment in Appendix C](../../docs/optimisation/index.html#additional-analysis-is-needed-to-validate-the-strategys-out-of-sample-performance-and-the-robustness-of-its-optimal-parameters) sets out what the evidence does and does not establish.

## Appendices

The studies behind this report build on each other and read best in order.

### [Appendix A: Testing option price dynamics over recent drawdowns](../../docs/probing/index.html)

Foundationally, I construct an artificial options pricer and examine how an outright protective put, a put spread and collar price and behave through one probing window. In particular, I explore the pricer's own mechanics, the smirk, term structure, and the cost of carrying a hedge, worked out step by step against a synthetic implied-vol surface.

### [Appendix B: Option hedge structures compared over the GFC](../../docs/validation/index.html)

The following stage seeks to develop a strategy tailored to work around a put option's dynamics, primarily in rolling a hedge as long as it is reasonable, closing a hedge at a drawdown trigger, banking the gain (as opposed to allowing the option to decay), and waiting for cheaper insurance before re-opening. The stage compares four option structures and one monetisation policy against each other and a blind-roll control.

### [Appendix C: Optimising put option moneyness for drawdown-adjusted returns](../../docs/optimisation/index.html)

Extending this idea further, I then optimise how far out of the money a put should be struck, and how far the market should fall before the hedge is closed. A full parameter sweep is scored on windows spanning market environments including crises and calm stretches. It also compares puts with [a holding in energy](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall).

### [Appendix D: Making the put hedge affordable](../../docs/put-hedging-v2/index.html)

The latest stage seeks to put the proceeds of the hedge to use. I compare how large the hedge should be, whether its puts should be sold all at once or in steps, and what buying SPY with the proceeds adds, with trading costs included. It also sets the strategy beside [a classroom version of the same idea](../../docs/put-hedging-v2/index.html#in-2022-a-classroom-version-of-the-hedge-did-better-because-its-puts-were-almost-free).
