# Stepping down to a lower strike: the range of outcomes by trigger and strike

## Abstract

Does replacing the put at a lower strike, rather than selling it outright, give a narrower range of outcomes? I find that it does relative to SPY, and that relative to selling every put it narrows drawdowns but not ending equity. With a 0.90× strike and an 8% trigger, one window in ten had a drawdown beyond {{late_dd10}}, against {{sell_dd10}} when every put is sold and {{spy_dd10}} for SPY alone. One in ten ended below {{late_eq10}} per $100, against {{sell_eq10}} and {{spy_eq10}}.

[Appendix D](../../docs/put-hedging-v2/index.html) compares the two rules at one strike and two triggers. This page extends stepping down to every trigger from 4% to 15% and every strike from 0.70× to 1.00×, over the same {{n}} one-year windows, one starting each month between 2006 and 2025.

<div class="callout">

**In-sample.** The windows overlap, and {{n_drawdown}} of the {{n}} contain a fall of at least 10%, yet these come from few separate falls. The largest differences on this page come from 2007 to 2009.

</div>

## Strategy design

- **Buy** a three-month put with the same premium budget at every strike, paid for by selling SPY.
- **Step down** once SPY closes below its price at purchase by the trigger, provided the put is worth at least what it cost. Every put is sold, and the same number is bought at the same multiple of the new, lower SPY price, with the same expiry.
- **Reinvest** the difference between the two premiums in SPY on the same day.
- **Repeat** after a further fall of the same size, measured from the close on the day of the last step. The put is replaced at expiry as usual, so the portfolio is never without one.

Selling every put follows the [main report](../../docs/put-hedging/index.html): the proceeds buy SPY, and no put is held until implied volatility falls to 18% or 126 trading days pass.

## Primary results

### Outcomes by trigger, at a 0.90× strike

Below, I hold the strike at 0.90× and vary the fall that triggers each step. The first panel shows the score, which divides ending equity relative to SPY by maximum drawdown relative to SPY ([definition in Appendix C](../../docs/optimisation/index.html#the-relative-score-measures-performance-against-spy-on-a-common-scale)). The two beneath it show its parts. The best outcomes, drawdown and calm windows, and the rule that sells every put can be added from the legend.

<!--FIGURE:steps-trigger-->

- **The median score is highest at 8%, at {{late_score}}.** It is {{early_score}} at 5% and falls to {{far_score}} at 15%, where only {{far_fell}} of windows contain a step and more puts expire worthless.
- **The worst 10% of scores improves with an earlier trigger, but only slightly.** One window in ten scores below {{early_score10}} at 5%, {{late_score10}} at 8% and {{far_score10}} at 15%. No trigger brings this level up to the 1.00 of SPY.
- **Bad drawdowns are about a third smaller than those of SPY at every trigger.** The level exceeded by one window in ten is {{late_dd10}} at 8%, against {{spy_dd10}} for SPY. The worst single drawdown is {{late_ddmax}} against {{spy_ddmax}}.
- **Ending equity is less dispersed than that of SPY.** From the worst 10% to the best 10%, $100 became {{late_eq10}} to {{late_eq90}} at 8%, against {{spy_eq10}} to {{spy_eq90}} for SPY. The price is a lower median, at {{late_eq}} against {{spy_eq}}.

### The medians change little with the trigger, because smaller steps are taken more often

At a 0.90× strike, the median score stays between {{mid_score_lo}} and {{mid_score_hi}} across the triggers, the median drawdown between {{mid_dd_lo}} and {{mid_dd_hi}}, and median ending equity between {{mid_eq_lo}} and {{mid_eq_hi}}. Below, I show how often the hedge steps at each trigger and how much each step moves from the puts into SPY.

<!--FIGURE:steps-cash-->

- **Frequent small steps and rare large ones move a similar amount into SPY.** At 4% the hedge steps {{t4_steps}} times a year on average and moves {{t4_each}} points each time. At 12% it steps {{t12_steps}} times and moves {{t12_each}}. Over a year, this comes to {{t4_year}} and {{t12_year}} points. Beyond 12% the total falls, to {{t15_year}} at 15%.
- **The portfolio holds the same number of puts after a step as before it.** The trigger therefore changes the strike of the hedge during a fall, but never whether there is one.
- **The earliest triggers are often held back.** At 4%, the put was worth less than it cost on {{t4_held}} of the days on which SPY had fallen far enough, so no step was taken. At 8% this was {{t8_held}}.
- **The trigger matters more within a single window, but no trigger is best consistently.** The gap between the best and worst trigger is {{reach}} of score in the median window. The trigger that scores highest differs from window to window, and none is best in more than {{best_share}} of those in which it makes a difference. These differences largely cancel in the median.

The median cost is less even, rising from {{t4_cost}} points a year at 4% to {{t8_cost}} at 8% and {{t15_cost}} at 15%. A later trigger leaves more puts to expire without a step.

### Outcomes by strike, with the trigger fixed

Below, I hold the trigger at 5%, the step followed in Appendix D, and vary the strike. The 8% step, and selling every put at 8%, can be added from the legend.

<!--FIGURE:steps-strike-->

The strike changes the worst outcomes more than the trigger does. Moving it from 0.90× towards the market improves the lowest scores and worsens the deepest drawdowns. The figures here are for the 8% step, and the 5% step gives the same ordering.

- **A strike nearer the market raises the lowest scores.** One window in ten scores below {{k80_score10}} at 0.80×, {{k90_score10}} at 0.90×, {{k95_score10}} at 0.95× and {{k100_score10}} at 1.00×. The lowest scores come from windows in which SPY never falls far enough to sell, and a put near the market still gains something from a small fall.
- **Strikes at or below 0.90× limit the deepest drawdowns.** The level exceeded by one window in ten is {{k80_dd10}} at 0.80× and {{k90_dd10}} at 0.90×, rising to {{k95_dd10}} at 0.95× and {{k100_dd10}} at 1.00×. The same premium buys more of the cheaper puts, which gain more in a large fall.
- **0.90× has the highest median score at 8%, between the two.** It scores {{k90_score}}, against {{k80_score}} at 0.80× and {{k100_score}} at 1.00×.

## Comparison with selling every put

### Stepping down limits drawdowns more, but does not narrow the range of ending equity

Below, I compare the two rules at each trigger, with the strike held at 0.90×.

<!--FIGURE:steps-spread-->

- **Bad drawdowns are smaller.** Across the {{cells}} combinations of strike and trigger, the drawdown exceeded in one window in ten is smaller for stepping down in {{wins_dd90}}.
- **Bad ending values are not better.** The ending value that one window in ten falls below is higher for stepping down in only {{wins_eq10}} of the {{cells}}. The range from the worst 10% to the best 10% is narrower in {{wins_gap}}. At 0.90× and 8% it is {{late_gap}} per $100, against {{sell_gap}} for selling every put and {{spy_gap}} for SPY.
- **The worst 10% of scores is the same.** All {{low_n}} of the windows with the lowest scores at 0.90× and 8% had no early sale. Both rules then hold the same put to expiry, so only the strike or the size of the hedge can improve them.
- **It costs more in a typical year.** The median cost at 8% is {{late_cost}} points of return a year, against {{sell_cost}}, as each step pays for another put.

Window by window at 8%, stepping down reduced the maximum drawdown by more than one point in {{dd_better}} windows and increased it by more than one point in {{dd_worse}}. It ended more than $1 per $100 ahead in {{eq_better}} and more than $1 behind in {{eq_worse}}. In {{same}} windows the two were identical.

### Much of the advantage comes from the 2007 to 2009 crisis

Excluding every window that includes part of the fall from October 2007 to March 2009 leaves {{n_ex}} windows. The drawdown exceeded in one in ten is then {{late_ex_dd10}} for stepping down at 8% and {{sell_ex_dd10}} for selling every put, a difference of about one point instead of nearly five. The range of ending equity is wider for stepping down, at {{late_ex_gap}} against {{sell_ex_gap}}.

The crisis suits stepping down because SPY fell for a long time. The portfolio that had sold every put was unhedged through much of the fall, whereas the other always held one.

## Fitted surfaces over strike and trigger

### The score is highest between 0.90× and 0.95×, and its worst 10% improves towards the market

Below, I fit one smooth surface through all {{cells}} combinations for each of five measures of the score: the median, the worst 10%, the worst 20%, and the median in drawdown and in calm windows. The printed numbers are the tested values, and all five charts share one colour scale.

<!--FIGURE:surface-median-->
<!--FIGURE:surface-worst10-->
<!--FIGURE:surface-worst20-->
<!--FIGURE:surface-drawdown-->
<!--FIGURE:surface-calm-->

- **The median has a broad plateau and not a single best point.** From 0.85× to 1.00× and from 5% to 12%, every combination scores between {{plateau_lo}} and {{plateau_hi}}. The highest tested value is {{best_median}}, at {{best_median_strike}}× and {{best_median_trigger}}.
- **The worst 10% depends on the strike and hardly on the trigger.** It is above 1.00 at every trigger only from {{tenth_ahead}}× upwards, and its highest tested value is {{best_worst10}} at {{best_worst10_strike}}×. The worst 20% has the same shape.
- **Drawdown windows favour a later trigger.** The highest tested median there is {{best_drawdown}}, at {{best_drawdown_strike}}× and {{best_drawdown_trigger}}.
- **Calm windows say little about the trigger.** SPY rarely falls far enough to cause a step, and there are only {{n_calm}} of them.

### The worst 10% of drawdowns and of ending equity, against SPY

The score combines two outcomes that move in opposite directions as the strike changes. Below, I show them separately, each as the difference from the worst 10% of SPY in points of starting value.

<!--FIGURE:tail-dd-->
<!--FIGURE:tail-equity-->

Every combination saves drawdown against SPY at this level, and strikes between 0.80× and 0.90× save the most.

## Strikes near the market at smaller budgets

### A smaller budget lowers the cost of these strikes, but also removes the protection

Strikes between 0.95× and 1.00× have the best worst 10% of scores above, at a higher cost and with deeper bad drawdowns. Here, I test whether a smaller premium budget keeps the first and improves the other two. Below, I vary the budget from 25% to 75% for four rules, including a put held to expiry, as a put near the market gains least from an early sale. The 0.90× strike is shown for reference, and the flat line is the strategy followed in the main report.

<!--FIGURE:near-step-8-->
<!--FIGURE:near-step-5-->
<!--FIGURE:near-sell-8-->
<!--FIGURE:near-blind-roll-->

I set the test before running it. A smaller hedge had to have a higher worst 10% of scores than the strategy followed and a bad drawdown no deeper, at a median cost no higher.

- **None of the {{near_n}} combinations at 0.95× or nearer passes.** At 1.00× with a step at 8%, reducing the budget from 75% to 25% lowers the median cost from {{full100_cost}} to {{tiny100_cost}} points a year. The bad drawdown rises from {{full100_dd90}} to {{tiny100_dd90}}, against {{bench_dd90}} for the strategy followed.
- **The advantage in the lowest scores shrinks as well.** One window in ten scores below {{full100_score10}} at the larger budget and {{tiny100_score10}} at the smaller. A very small hedge scores close to 1 because the portfolio is then almost SPY alone.
- **Holding these puts to expiry protects well and costs about twice as much.** At 0.95× and a 62.5% budget the bad drawdown is {{hold95_dd90}}, at a median cost of {{hold95_cost}} points a year against {{bench_cost}}.
- **Smaller budgets work better at 0.90×.** All {{near_pass}} combinations that pass are at that strike. Stepping down at 8% with a 50% budget has a bad drawdown of {{small90_dd90}} and costs {{small90_cost}} points a year.

That last result also depends on 2007 to 2009. Without those windows its bad drawdown is {{small90_dd90_ex}}, against {{bench_dd90_ex}} for the strategy followed. Its median score is also lower over all windows, at {{small90_score50}} against {{bench_score50}}, as is the ending value that one window in ten falls below, at {{small90_eq10}} against {{bench_eq10}}. The conclusions at 50% and 62.5% budgets are the same without the limit on volatility spikes.

## What the results support

- **Against SPY, stepping down is the more stable holding.** Drawdowns and ending equity are both less dispersed, for a lower median ending value.
- **Against selling every put, it is better protection in a long fall and not a more predictable strategy.** It suits an investor whose main concern is the deepest drawdown.
- **The higher median score depends on the pricing model.** The model limits how far a volatility spike raises the price of a put. Without that limit, stepping down and selling every put both score {{raw_late_score}} at 8%, and the drawdown exceeded in one window in ten is still smaller, at {{raw_late_dd10}} against {{raw_sell_dd10}}.
- **No combination is a recommendation.** Each of the {{cells}} was scored on the same overlapping windows, so the highest is partly luck. A longer history with more separate falls is needed before the two rules can be told apart with confidence.
