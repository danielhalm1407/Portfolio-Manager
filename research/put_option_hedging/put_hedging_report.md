# Hedging an equity portfolio with put options

**Question.** For a fixed premium budget, which put option best protects a holding in SPY, the S&P 500 ETF, and when should it be sold?

**Answer.** Of the 91 configurations tested, the most robust is a three-month put struck at 0.85× the price of SPY and sold once SPY falls 8% from its peak. It is chosen for drawdown-adjusted returns, and its main contribution is a smaller drawdown. Drawdown was smaller than that of SPY in {{n_dd_smaller}} of {{n_windows}} randomly drawn windows, yet return was higher in only {{n_ret_higher}}.

<div class="callout">

**Main limitation: timing.** The reduction in drawdown is consistent across the history tested, but the gain in return is not. It depends on how long before a fall the put was bought, on how expensive volatility was at purchase, and on a few extreme days ([detail below](#the-main-limitation-is-that-the-result-depends-on-timing)). This is a research result and not a strategy ready to trade.

</div>

## The hedge is bought quarterly and sold on an 8% drawdown

- **Buy** a put with 63 trading days to expiry, corresponding approximately to one quarter, and replace it at expiry.
- **Sell** once SPY closes 8% below its peak, provided the put is worth at least what it cost.
- **Wait** to buy again until implied volatility falls back to 18%, or until 126 trading days have passed.
- **Spend** the same premium at each purchase, whichever strike is chosen. A cheaper put therefore means more contracts rather than a smaller hedge ([Appendix C](../../docs/optimisation/index.html#each-strike-is-allocated-the-same-premium-budget)).

An outright put is used because the monetisation decision proved largely separable from the choice of structure, with put spreads and collars differing mainly in financing cost ([Appendix B](../../docs/validation/index.html#what-this-supports-and-what-it-does-not)). At-the-money puts are excluded as a practical choice, as they cost roughly 14% of notional a year ([Appendix A](../../docs/probing/index.html#protection-costs-fall-sharply-as-the-strike-falls)).

## Selling the put realises a gain that rolling gives back

Buying and rolling a put, without ever selling it early, can give a smoother path. As SPY falls, the put gains by construction and offsets part of the loss each day. This is clearest close to the money: through the crisis, a 0.95× put held to expiry reduced annualised volatility to {{roll95_vol}}, against {{roll_spy_vol}} for SPY.

Those gains are unrealised, however, and decay if the put is held. The 0.95× roll still lost {{roll95_loss}} through the crisis, and over the full history it returned {{roll95_full_ret}}, against {{full_spy_ret}} for SPY. At 0.85×, rolling was not smoother and lost {{roll85_loss}}. Selling the same put on an 8% drawdown reduced that loss to {{sell85_loss}} ([Appendix C](../../docs/optimisation/index.html#a-blind-roll-of-deep-out-of-the-money-puts-loses-more-than-it-protects)).

A sale also provides cash when prices are low. Over the medium to long term, this could be reinvested in SPY as others sell, adding exposure ahead of a recovery. These results do not include that step, as proceeds are held in cash.

The figure below holds the strike at 0.85× through the crisis and changes one thing: whether the put is rolled at expiry or sold on an 8% drawdown.

## Deeper strikes protect more in the crisis, yet one window cannot settle the strike

The next figure holds the 8% trigger fixed through the same crisis and changes only the strike. Every strike spends the same premium, so a deeper strike buys more contracts and gains more when it is sold. The loss narrows from {{strike95_loss}} at 0.95× to {{strike80_loss}} at 0.80×, against {{roll_spy_loss}} for SPY.

In the calm market of 2013 to 2015, the order reverses by a small margin, with a return of {{strike80_calm}} at 0.80× against {{strike95_calm}} at 0.95×. The choice therefore rests on many windows.

## The median score identifies a 0.85× strike with an 8% trigger

Each configuration receives one score, its final wealth relative to SPY divided by its maximum drawdown relative to SPY. SPY therefore scores 1, and a higher score represents a better balance of return and drawdown ([derivation in Appendix C](../../docs/optimisation/index.html#the-relative-score-measures-performance-against-spy-on-a-common-scale)). I score 13 strikes and seven selling rules over {{n_windows}} random windows between 2006 and 2026.

### The mean rewards a few exceptional windows, and the median does not

The figure below shows all {{n_windows}} scores for two configurations: the best by mean and the best by median. The best by mean, a 0.75× strike with a 20% trigger, beat SPY in only {{mean_pick_wins}} of {{n_windows}} windows. Its mean of {{mean_pick_mean}} is lifted by the March 2020 crash and its aftermath, while its median is {{mean_pick_median}}. The best by median beat SPY in {{n_score_better}} ([Appendix C](../../docs/optimisation/index.html#across-twenty-random-windows-the-robust-optimum-is-085-with-an-8-trigger)).

### The 8% trigger has the best median at every strike from 0.70× to 0.95×

The trigger is the clearer finding. The strike is less exact, as 0.875× and 0.90× score within 0.02 of the {{median_score}} at 0.85×. The figure below shows the median score for every strike and trigger.

### A spline through the medians peaks close to 0.85×

Below, I fix the trigger at 8% and fit a penalised B-spline to the median score at each strike. It peaks at {{spline_peak}}×, and varies little between 0.80× and 0.90×. The evidence therefore supports a range of strikes more than one exact level. The medians also hide the spread between windows: fitted to every individual score, the same method explains only {{spline_all_r2}} of the variation ([method in Appendix C](../../docs/optimisation/index.html#a-penalised-spline-lets-the-data-choose-its-smoothness)).

### A surface over both choices peaks in the same region

The final step fits a surface to the median score across strike and trigger together. It peaks at a {{surface_strike}}× strike with a {{surface_trigger}} trigger, beside the chosen grid point. The dark red band near an 18% trigger is an artefact of the fit: no configuration was tested there, and the medians at 16% and 20% lie well above it.

## The hedge reduces drawdown in every period, at a cost in rising markets

The hedge runs continuously from 2006, so it enters each period with a position already open. Returns exclude dividends, both for SPY and for the hedged portfolio.

{{period_table}}

Hedging cost about {{calm_cost}} percentage points of return in the calm period and {{mixed_cost}} in the mixed one. Over the full history, the hedged portfolio returned {{full_cagr}} a year against {{full_spy_cagr}} for SPY, although that lead is fragile.

Each figure below carries three panels: the hedged portfolio against SPY, the value of the put as a multiple of its premium, and implied volatility. Triangles mark the opening and the sale of a hedge, diamonds mark a scheduled replacement, and bars at the top of the lower panel mark time spent unhedged.

### In the crisis, the hedge was sold four times, the last at 6.8 times its cost

After the sale in September 2008, implied volatility stayed too high to buy again until the 126-day limit reopened the hedge in March 2009. The portfolio was therefore unhedged for the worst of the fall, yet entered it from a higher level.

### In the calm period, every put was replaced without a sale

SPY never fell 8% from its peak, so the trigger was not reached. Puts briefly reached up to 6.4 times their cost, yet still expired almost worthless.

### In the mixed period, one sale recovered roughly the cost of the put

The hedge was sold in September 2020 for about what it cost. Later puts lost their value as the market rose.

### In 2026, the same rules led to two different results

The orange line is the hedge running since 2006, and the green line is the same hedge started on 2 January 2026. The shaded period played no part in choosing the hedge.

The running hedge was sold in the March fall at {{march_mult}} times its cost. The newly started hedge was not, as its put was close to expiry and had lost most of its value ([Appendix C](../../docs/optimisation/index.html#the-deep-puts-lost-their-value-because-the-trough-came-with-little-time-left-on-the-leg)).

## The main limitation is that the result depends on timing

**A put bought too long before a fall has little left to give.** Close to expiry, a put barely responds to a fall in SPY or a rise in volatility. This is why the hedge started in January 2026 missed the March sale. It returned {{fresh08_ret}} in 2026, against {{latest_ret}} for the hedge running since 2006 and {{latest_spy_ret}} for SPY.

**A put bought when volatility is already high has less to gain.** Its premium is expensive at purchase, so a later spike raises it by a smaller multiple. Where SPY fell more than 5% during the life of a 0.85× put, those bought with implied volatility above 18% peaked at a median of {{entry_high_mult}} times their cost, against {{entry_low_mult}} times for those bought at or below it. The rule waits for volatility to fall only after a sale, and not at a scheduled replacement.

**One day can change the outcome.** For the hedge started in January, the 8% trigger sold on {{fresh08_sold}} at {{fresh08_mult}} times cost. A 10% trigger sold on {{fresh10_sold}} at {{fresh10_mult}} times cost, and returned {{fresh10_ret}} over the year.

**A few days account for the long-run lead.** The hedged portfolio ended {{lead_all}} ahead of SPY. Without its best three days relative to SPY ({{best_days}}), it would have ended {{lead_ex3_behind}} behind. These were volatility spikes, when modelled option prices are least reliable.

## The evidence is in-sample and rests on modelled prices

**Out-of-sample evidence is limited.** Only the period after 18 September 2026 played no part in the scoring. SPY returned {{unseen_spy}} over it, against {{unseen_ret}} for the running hedge. This is encouraging, but it is one sell-off over 11 weeks.

**Option prices are modelled.** They use historic implied volatility rather than option quotes, and overstate the response to a volatility spike. For a 0.90× SPY put in the November 2026 sell-off, the model gained 283% against 186% for the listed contract ([Appendix A](../../docs/probing/index.html#modelled-puts-gain-more-than-listed-puts-in-a-volatility-spike)).

**Trading costs are excluded.** This flatters deep out-of-the-money puts most, as they require more contracts.

The supporting tables are in [Appendix C](../../docs/optimisation/index.html#the-chosen-hedge-reduces-drawdown-consistently-yet-its-lead-in-return-rests-on-a-few-days).

## The next stage is to put the proceeds to use

- **Reinvesting in the market.** Proceeds from a sale would buy more SPY after a fall, testing whether the hedge can fund purchases at lower prices.
- **Meeting a need for cash.** An investor who needs liquidity during a fall could sell the put, realising its gain, rather than sell the equity holding at a loss.

## Further tests are needed before the hedge could be traded

- **Combinatorial purged cross-validation (CPCV)** would repeat the selection on many combinations of training and held-out periods, testing the method of choosing a hedge rather than one hedge.
- **Simulated markets**, for instance from a GARCH model in which volatility changes over time, would test falls of different speeds and depths.
- **Staggered expiries** would split the budget across puts expiring at different times, reducing the dependence on when any one put was bought.
- **Option quotes and trading costs** would replace modelled prices.

## Appendices

The three studies behind this report build on each other and read best in order.

### [Appendix A: Testing option price dynamics over recent drawdowns](../../docs/probing/index.html)

Foundationally, I construct an artificial options pricer and examine how an outright protective put, a put spread and collar price and behave through one probing window. In particular, I explore the pricer's own mechanics, the smirk, term structure, and the cost of carrying a hedge, worked out step by step against a synthetic implied-vol surface.

### [Appendix B: Option hedge structures compared over the GFC](../../docs/validation/index.html)

The following stage seeks to develop a strategy tailored to work around a put option's dynamics, primarily in rolling a hedge as long as it is reasonable, closing a hedge at a drawdown trigger, banking the gain (as opposed to allowing the option to decay), and waiting for cheaper insurance before re-opening. The stage compares four option structures and one monetisation policy against each other and a blind-roll control.

### [Appendix C: Optimising put option moneyness for drawdown-adjusted returns](../../docs/optimisation/index.html)

Extending this idea further, I then optimise how far out of the money a put should be struck, and how far the market should fall before the hedge is closed. A full parameter sweep is scored on windows spanning market environments including crises and calm stretches. It also compares puts with [a holding in energy](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall).
