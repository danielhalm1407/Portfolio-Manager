# Hedging an equity portfolio with put options

## Abstract

This research note investigates to what extent strategically holding, monetising and reinvesting the proceeds from put options against SPY, an S&P 500 ETF, reliably improves risk-adjusted performance against holding SPY alone across market environments. In contrast to diversifiers, which can suddenly become strongly positively correlated with market beta during periods of stress, puts can be more dependable as a hedge because they are negatively correlated by design. Moreover, puts can often be purchased at relatively low premiums during calmer market environments before being monetised at particularly high multiples during downturns, providing cash to build market exposure at depressed prices ahead of a recovery.

I find that an optimal trading strategy leaning on these principles outperforms SPY on select metrics of risk-adjusted returns (including the ratio of relative ending equity to relative maximum drawdown) over most one-year periods between 2006 and 2026. Over {{year_n}} such periods, one starting each month, the strategy scored above SPY on this ratio in {{grid_wins}} ({{year_score_share}}) and had a smaller maximum drawdown in {{year_dd_n}} ({{year_dd_share}}). The benefit is greater in the periods in which SPY performs worst. In the worst 10% of cases, the maximum drawdown was at least {{lv_all8_dd_worst10}} against {{lv_spy_dd_worst10}} for SPY, a saving of {{worst_dd_saved}} percentage points. In the worst 10% of cases by ending equity, $100 of equity dropped to {{lv_all8_equity_worst10}} or less by the end of the period, compared to {{lv_spy_equity_worst10}} for SPY.

*See the full results [here](#results).*

***Notes on strategy design and the choice of optimal strategy***

*The strategy followed is self-financing: each premium is paid by selling SPY, and no cash is borrowed. It buys three-month puts at 0.90× the spot price, sells them all once SPY falls 8% from its price at purchase, and uses the proceeds to buy more SPY while it is cheaper. It then buys puts again either when a put expires or, after a sale, once implied volatility has fallen.*

*The strategy's performance across windows in different market environments was evaluated at a range of combinations of strike and drawdown trigger, to determine the most robust choice of parameters out of those combinations while ensuring parameter sensitivity was not excessive.*

*Strikes that are further out of the money experience greater variability in their risk-adjusted performance within a given period when the drawdown trigger is changed, whereas strikes closer to the money are less sensitive to this trigger. Indeed, for an 8% trigger, strikes between 0.85× and 1.00× spot perform similarly. While monetising at greater drawdowns (in excess of 8%) may exhibit higher median scores across windows overall, this result is not dependable across environments, principally given that drawdowns of that magnitude are particularly rare.*

***Notes on pricing***

*As historical prices of listed puts are limited, prices are instead calculated from historical spot prices and implied volatility, using a modified Black-Scholes-Merton model in which implied volatility varies by strike and time to expiry. The model is designed to reflect [key stylised facts](../../docs/probing/index.html) (e.g. fat tails, through a higher implied volatility at lower strikes, and a cost of protection that is steeply convex and increasing with respect to strike). Its response to volatility spikes has been calibrated to closely match the listed 0.90× SPY put through the sell-off of November 2026, although the match is weaker for puts on QQQ and SMH ([comparison in Appendix A.2](../../docs/listed-put-prices/index.html)).*

<div class="callout">

**Main limitations:**

**Timing:** the size of the benefit depends on how long before a fall the put was bought, on how expensive volatility was at purchase, and on a few extreme days ([detail below](#results-depend-significantly-on-timing)).

**Small sample size:** the {{grid_n}} one-year periods used to choose the hedge overlap, and amount to only approximately {{grid_effective}} separate years. The hedge has been tested only on the returns SPY realised between 2006 and 2026, and not over a longer history or on simulated return paths.

This is therefore a research result and not a strategy ready to trade.

</div>

## Introduction: strategy design and motivations

This section sets out why puts are used to hedge SPY in general, and then the motivation behind the chosen rules and parameters of the hedge (e.g. selling the puts early and buying SPY with the proceeds).

### Puts are a more dependable hedge in theory, as they are designed to gain when SPY falls

**Negative correlation by design:** a put on SPY gives the right to sell it at a fixed price, so its value rises as SPY falls, with all else equal. A diversifier relies instead on a correlation that can change, particularly when interest rates rise. In 2022, long-dated US Treasuries (TLT) lost 31%, against 18% for SPY. In 2026, as the ten-year yield rose from 4.2% to 5.0%, gold (GLD) fell alongside SPY in both of its main sell-offs, by 13% in the spring and 11% in the autumn.<sup>1</sup> Energy similarly reduced drawdown mainly [where energy drove the fall](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall).

**Buying insurance when it is cheap, and selling it when it is expensive:** puts cost less when investors are less concerned and implied volatility is low, and those bought at such times [gained by a larger multiple](#results-depend-significantly-on-timing) when SPY fell. Implied volatility tends to rise as the market falls, so the puts can often be sold at a high price just as SPY becomes cheaper. In the 2007 to 2009 crisis, the last sale was at [4.8 times the cost of the puts](#great-financial-crisis-oct-2007-to-mar-2009-hedge-sold-four-times-the-last-at-48-times-its-cost). Buying SPY with the proceeds [lowers the effective cost basis](#monetising-puts-allows-the-cash-to-be-reinvested-into-more-units-of-the-underlying-at-a-lower-effective-cost-basis) and leaves [more units to benefit from a recovery](#holding-more-units-of-spy-led-to-a-stronger-recovery-through-2010).

This dependability has a price. The premium is lost when no fall arrives, and the gain depends on [when the put was bought](#results-depend-significantly-on-timing).

<sup>1</sup> Total returns from Yahoo Finance prices, over calendar 2022, and from peak to trough of SPY in 2026 (27 January to 30 March, and 6 October to 15 December). Treasuries did offset part of the autumn fall, with a gain of 7%.

### The hedge is bought quarterly, sold on an 8% fall, and the proceeds buy SPY

- **Buy** a put with 63 trading days to expiry, corresponding approximately to one quarter, and replace it at expiry.
- **Pay** for each put with any cash in hand, then by selling SPY. No cash is borrowed, so protection always costs some of the holding it protects.
- **Sell** every put once SPY closes 8% below its price when the put was bought, provided the put is worth at least what it cost ([reason in Appendix C](../../docs/optimisation/index.html#puts-are-only-monetised-if-they-are-worth-at-least-what-they-cost)). The choice of 8% is explained [below](#an-8-trigger-is-chosen-for-its-lower-cost-as-later-triggers-score-similarly), and [Appendix D](../../docs/put-hedging-v2/index.html#on-score-drawdown-and-equity-the-selling-rules-differ-most-in-the-worst-years) compares it with a sale at 5%.
- **Reinvest** the proceeds in SPY on the same day, so that no cash is held ([reason in Appendix C](../../docs/optimisation/index.html#motivation-for-reinvesting-the-proceeds-in-spy), [comparison of different reinvestment strategies in Appendix D](../../docs/put-hedging-v2/index.html#on-score-drawdown-and-equity-the-selling-rules-differ-most-in-the-worst-years)).
- **Wait** to buy a put again until implied volatility falls back to 18%, or until 126 trading days have passed.
- **Spend** the same premium at each purchase, whichever strike is chosen. A cheaper put therefore means more contracts rather than a smaller hedge ([Appendix C](../../docs/optimisation/index.html#each-strike-is-allocated-the-same-premium-budget)). The budget is three quarters of the premium of one 0.95× put for each unit of SPY, the largest of three sizes at which this rule kept the median cost within two points a year ([Appendix D](../../docs/put-hedging-v2/index.html#choosing-the-size-of-the-hedge)). A budget set as [a fixed share of the portfolio](../../docs/optimisation/index.html#a-fixed-share-of-portfolio-value-as-an-alternative-budget) is an alternative.

An outright put is used because the monetisation decision proved largely separable from the choice of structure, with put spreads and collars differing mainly in financing cost ([Appendix B](../../docs/validation/index.html#what-this-supports-and-what-it-does-not)). At-the-money puts are excluded as a practical choice, as they cost roughly 14% of notional a year ([Appendix A](../../docs/probing/index.html#protection-costs-fall-sharply-as-the-strike-falls)).

### Monetising is preferred over rolling, in order to realise profits on puts as opposed to letting them expire

Buying and rolling a put, without ever selling it early, can give a smoother path. As SPY falls, the put gains by construction and offsets part of the loss each day. Through the crisis, a 0.90× put held to expiry reduced annualised volatility to {{roll_vol}}, against {{roll_spy_vol}} for SPY.

Those gains are unrealised, however, and decay if the put is held. The 0.90× roll still lost {{m_blind_crisis_loss}} through the crisis, against {{m_spy_crisis_loss}} for SPY, and over the full history it returned {{d_blind_full_ret}}, against {{full_spy_ret}} for SPY. Rolling puts further below the market did worse, and at 0.80× lost more than SPY itself ([rolling deeper puts in Appendix C](../../docs/optimisation/index.html#a-blind-roll-of-deep-out-of-the-money-puts-loses-more-than-it-protects)). Selling the 0.90× put after an 8% fall reduced the loss in the crisis to {{m_cash_crisis_loss}} when the proceeds were kept in cash, and to {{m_spy8_crisis_loss}} when they bought SPY.

The advantage of selling [depends on the strike](../../docs/optimisation/index.html#monetising-helps-deeper-strikes-which-would-otherwise-decay-but-not-strikes-close-to-the-market). Over one-year periods, selling raises the [median score](#the-median-score-supports-a-range-of-strikes-just-below-the-market) of the 0.90× put from {{roll_grid_median}} to {{grid_median}}. At 0.95×, rolling scores slightly higher, at {{roll95_grid_median}} against {{sell95_grid_median}} ([grid in Appendix C](../../docs/optimisation/index.html#the-median-score-of-every-strike-and-trigger)).

Keeping the proceeds in cash protected better while SPY was still falling. The strategy followed here gives up part of that protection to own more SPY before a recovery, as the next two sections set out.

The figure below holds the strike at 0.90× through the crisis and compares rolling the put at expiry with selling it after an 8% fall and buying SPY, the strategy followed here. The last panel shows the units of SPY each portfolio holds. Every premium is paid by selling some of them, and only the rules that reinvest buy them back. The version that keeps the proceeds in cash can be added from the legend with the other rules, and [Appendix D](../../docs/put-hedging-v2/index.html#reinvesting-in-spy-during-the-great-financial-crisis-increased-exposure-at-a-lower-cost-basis-as-the-market-was-falling) compares them in detail.

### Monetising puts allows the cash to be reinvested into more units of the underlying, at a lower effective cost basis

The effective cost basis is the starting capital, less any cash in hand, divided by the units of SPY held. It is the price at which SPY returns the portfolio to its starting value, with open puts counted as worthless. For an investor who buys SPY and holds it, the basis never moves from the ${{m_spy_start}} first paid.

Each premium raises the basis, and each sale of puts lowers it. By the low of SPY on {{m_low_day}}, selling at 8% and reinvesting had lowered it from ${{m_spy_start}} to ${{m_spy8_basis_low}}, with {{m_spy8_units_low}} units of SPY held for every one at the start. Keeping the proceeds in cash lowered it to ${{m_cash_basis_low}} without adding a unit. Under the blind roll it rose to ${{m_blind_basis_low}}, as SPY was sold every quarter to pay for the next put.

The reduction is not permanent. SPY did not reach the trigger again until May 2010, so the puts bought in between expired, and the basis had risen to ${{m_spy8_basis_end}} by the end of 2010, still below the price first paid.

Below, the two uses of the proceeds are compared with holding SPY alone, and the other rules can be added from the legend.

#### Holding more units of SPY led to a stronger recovery through 2010

A comparison that ends in March 2009 shows the cost of buying SPY in a falling market and none of the benefit. From the low to the end of 2010, SPY gained {{m_spy_low_gain}}. The portfolio that had reinvested gained {{m_spy8_low_gain}}, against {{m_cash_low_gain}} with the proceeds in cash and {{m_blind_low_gain}} under the blind roll, whose puts cost {{m_blind_low_puts}} points over the recovery.

The larger recovery did not fully repay the larger fall by then. From October 2007 to December 2010, reinvesting returned {{m_spy8_long_ret}} and cash {{m_cash_long_ret}}, against {{m_spy_long_ret}} for SPY. Over the full history the additional units mattered more, with a return of {{d_all8_full_ret}} against {{d_v1_full_ret}} in cash and {{d_spy_full_ret}} for SPY.

Below, I compare the blind roll with the 8% sale, both into cash and into SPY. The upper panel shows the value of each portfolio, and the lower panel the part of its return earned by SPY and the part earned by its puts. The unrealised gain on SPY is larger for the portfolio that reinvested, as it held more units through the recovery. The buttons switch between the recovery, the decline before it and the whole period, and each view counts from its own first day.

## Methodology: choosing the optimal parameters (strike and drawdown trigger)

I choose both on the median score over one-year periods. Many combinations score similarly, so I follow a 0.90× strike with an 8% trigger, mainly because it costs less than selling later. The sub-sections below cover the overall ranking, the trigger, the strike, and how the two interact.

*The previous analyses that motivated this one are summarised in [Appendix C](../../docs/optimisation/index.html#previous-observations-motivate-this-analysis).*

### The median score supports a range of strikes just below the market

Each configuration receives one score, its final wealth relative to SPY divided by its maximum drawdown relative to SPY. SPY therefore scores 1, and a higher score represents a better balance of return and drawdown ([derivation in Appendix C](../../docs/optimisation/index.html#the-relative-score-measures-performance-against-spy-on-a-common-scale)). I score 13 strikes and 13 selling rules, which are a sale at every whole percentage point from 4% to 15% and holding to expiry. Each hedge is started at the beginning of a month and held for one year, giving {{grid_n}} periods.

Configurations are ranked by their median score, so that a few exceptional periods cannot decide the ranking ([example in Appendix C](../../docs/optimisation/index.html#the-median-score-of-every-strike-and-trigger)). With the 8% trigger, strikes from 0.85× to 1.00× have median scores between {{plateau_lo}} and {{plateau_hi}}, too close to separate.

I follow 0.90× with an 8% trigger, which has a median of {{grid_median}} and scores above SPY in {{grid_wins}} of {{grid_n}} periods. It is not the single best configuration. A {{best_strike}}× strike with a trigger of {{best_trigger}} scores {{best_median}}, a difference too small to rely on given approximately {{grid_effective}} separate years of history. A {{roll_best}}× put held to expiry scores the same, yet its median cost is {{roll_best_cost}} points of return a year, against {{sell8_spy_cost}} for the hedge followed here.

### An 8% trigger is chosen for its lower cost, as later triggers score similarly

Reinvesting could have changed how far SPY should fall before the puts are sold. I therefore tested every whole percentage point from 4% to 15%. At the 0.90× strike, the median score is {{sell8_spy_score}} at 8%, {{sell10_spy_score}} at 10%, {{sell11_spy_score}} at 11% and {{sell13_spy_score}} at 13%. Closer to the market a later sale scores higher, and at 0.95× the median is {{near_8}} at 8% against {{near_11}} at 11% and {{near_13}} at 13%.

These differences are sensitive to a few market falls. At 0.90×, the 8% and 13% triggers give the same score in {{late_same}} of the {{grid_n}} periods. Of the others, 8% scores higher in {{late_worse}} and 13% in {{late_better}}. The sales at 8% come from only {{sell8_spy_episodes}} separate falls, and leaving out the periods around a single one can move the best trigger to {{fall_other}} ([the falls compared in Appendix C](../../docs/optimisation/index.html#the-trigger-matters-mainly-in-windows-with-a-deep-fall)). The scores alone therefore do not separate 8% from a later trigger.

A later sale does protect more in the largest falls. In the {{cut20_n}} periods in which the maximum drawdown of SPY was at least 20%, a 13% trigger reduced it by a median of {{cut20_13}} points, against {{cut20_8}} at 8%.

I keep 8% because it costs less. The median cost at 0.90× rises from {{sell8_spy_cost}} points a year at 8% to {{sell10_spy_cost}} at 10% and {{sell13_spy_cost}} at 13%, as a deeper trigger is reached less often and more puts expire worthless. Selling at 5% costs less, at {{sell5_spy_cost}} points, but protects less in the worst periods. Someone who values protection in a severe crisis above the annual cost could reasonably choose a later trigger ([every trigger compared in Appendix C](../../docs/optimisation/index.html#an-8-trigger-remains-a-reasonable-choice-when-the-proceeds-buy-spy)).

### Choosing a strike is a trade-off between time decay and convexity

A put struck close to the market keeps its value for longer, but gains by a smaller multiple when the market falls. A put struck far below can gain many times its cost, yet loses its value quickly if no fall arrives ([illustration in Appendix C](../../docs/optimisation/index.html#deeper-out-of-the-money-puts-carry-more-convexity-and-decay-faster)). The best strike sits between the two.

Below, I fix the trigger at 8% and fit a penalised B-spline to the median score at each strike. It peaks at {{spline_peak}}× and is nearly flat from 0.85× to 1.00×. This is a rough relationship and not a precise optimum. Fitted to every individual score, the strike explains only {{spline_all_r2}} of the variation, as the market conditions in each period matter far more ([method in Appendix C](../../docs/optimisation/index.html#a-penalised-spline-lets-the-data-choose-its-smoothness)).

The best strike also depends on the market. The figure therefore shows the median for drawdown and calm periods beside the median of all of them, and horizontal lines for the 10th and 90th percentiles. Mixed periods, and the best and worst period at each strike, can be added from the legend. In periods where SPY fell by at least 10%, the median is highest at {{drawdown_strike}}×, whereas in mixed periods it keeps rising to {{mixed_strike}}×. Only {{calm_n}} of the {{grid_n}} periods count as calm, so their median is a weak guide.

A strike nearer the market is also more dependable. At-the-money puts scored above SPY more often, in {{grid_wins100}} of {{grid_n}} periods, but by a smaller margin.

### Deeper strikes tend to perform well only when monetised after smaller drawdowns

The first figure below extends the fit to both choices ([method in Appendix C](../../docs/optimisation/index.html#extending-the-fit-to-both-parameters-with-a-tensor-product-surface)), using the score of every strike and drawdown trigger tested. It opens on the median, and the buttons switch to the worst 10% and 20% of periods, and to the median of the drawdown and calm periods. The numbers are the tested scores, and white is the score of SPY.

The median shows two routes to a similar score. A put close to the market scores well whether it is sold late or simply rolled, and the highest point of the surface is there, at {{surface_strike}}× with a {{surface_trigger}} trigger. A put further below the market needs an early sale, and its score falls away once the trigger is deeper than approximately 9%. The surface is nearly level around that point, however, so its exact position carries little information. The highest median actually tested is {{best_median}}, at {{best_strike}}× and {{best_trigger}}. The chosen 0.90× and 8% sits where the two regions meet, at a lower cost than the highest point.

In the worst 10% of periods the strike matters more than the trigger, and strikes nearer the market hold up better. With the 8% trigger, that score is {{sf_score10_90}} at 0.90× and {{sf_score10_100}} at 1.00×.

The second and third figures draw the same surfaces for the two parts of the score, maximum drawdown and ending equity, and white is again the level of SPY. Every combination has a smaller median drawdown than SPY, and also a lower median ending equity. The trigger matters most in the worst 10% of periods, where the two pull in opposite directions. At 0.90×, a later sale limits the drawdown more, at {{sf_dd10_90_15}} with a 15% trigger against {{sf_dd10_90_4}} with 4%, whereas an earlier sale preserves more equity, at {{sf_eq10_90_5}} per $100 with a 5% trigger against {{sf_eq10_90_15}} with 15% ([both explained in Appendix C](../../docs/optimisation/index.html#maximum-drawdown-by-strike-and-trigger)).

The recent energy shock shows what the trigger changes. In March 2026, SPY fell {{spy_fall}}, so an 8% trigger sold the hedge and a 10% trigger did not. The 8% trigger gave the higher return over the year for both the 0.95× put, at {{spy_095_t08_ret}} against {{spy_095_t10_ret}}, and the 0.90× put, at {{spy_090_t08_ret}} against {{spy_090_t10_ret}} ([both triggers compared in Appendix C](../../docs/optimisation/index.html#an-8-trigger-would-have-monetised-the-spy-hedge-in-march-as-well-as-november)). Across many periods, 8% is chosen for [its lower cost rather than for the highest score](../../docs/optimisation/index.html#an-8-trigger-remains-a-reasonable-choice-when-the-proceeds-buy-spy).

## Results

### Primary results

I test a strategy that buys three-month puts on SPY at 0.90× its spot price, sells them all once SPY falls 8% from its price at purchase, and reinvests the proceeds in more SPY. The [step-by-step design](#the-hedge-is-bought-quarterly-sold-on-an-8-fall-and-the-proceeds-buy-spy) is set out in more detail above. This combination is chosen for its robustness across market environments and its low cost, but does not strictly have the highest score of those tested (although [the difference is too small to rely on](#the-median-score-supports-a-range-of-strikes-just-below-the-market)).

#### Over most periods, the hedge reduces drawdown for a small cost in return

Below, I start the strategy afresh in each of {{year_n}} one-year windows and compare it with SPY alone and with a blind roll, which holds the same puts to expiry. The other selling rules, [explained in Appendix D](../../docs/put-hedging-v2/index.html#comparing-the-selling-rules), can be added from the legend. The first panel shows the score, and the two beneath it show what the score is built from. For each window, the score divides ending equity relative to SPY by maximum drawdown relative to SPY, so SPY scores 1 and a higher score is better ([definition in Appendix C](../../docs/optimisation/index.html#the-relative-score-measures-performance-against-spy-on-a-common-scale)).

<!--FIGURE:measures-->

- **In the median case, the strategy is ahead of SPY on the score and on drawdown, and slightly behind on ending equity.** It scores {{lv_all8_score_median}}. Its maximum drawdown is {{lv_all8_dd_median}} against {{lv_spy_dd_median}} for SPY, and $100 becomes {{lv_all8_equity_median}} against {{lv_spy_equity_median}}.
- **In the worst 10% of cases, it is ahead on drawdown and on ending equity, but not on the score.** One window in ten had a drawdown beyond {{lv_all8_dd_worst10}}, against {{lv_spy_dd_worst10}} for SPY, and one in ten ended below {{lv_all8_equity_worst10}}, against {{lv_spy_equity_worst10}}. One in ten also scored below {{lv_all8_score_worst10}}. These are different windows, in which the hedge cost more than it saved.
- **The blind roll protects more in the worst cases and costs more in the others.** One window in ten had a drawdown beyond {{lv_blind_dd_worst10}}, yet its median ending equity is only {{lv_blind_equity_median}} and its median score {{lv_blind_score_median}}.

Each level is found separately in each panel, so the three need not come from the same window. [Appendix D](../../docs/put-hedging-v2/index.html#on-score-drawdown-and-equity-the-selling-rules-differ-most-in-the-worst-years) shows the same comparison for every selling rule tested.

#### Deeper strikes tend to protect more in a crisis, yet a single window, such as the GFC, cannot decide the best strike

Every strike spends the same premium, so a deeper strike buys more contracts and gains more when SPY falls far enough ([equal budgets in Appendix C](../../docs/optimisation/index.html#an-equal-premium-budget-compares-strikes-for-the-same-money)). There are {{saved_n}} one-year periods in which SPY fell at least 20% below its starting price. At the low of SPY, the 0.80× hedge was ahead of the 0.95× hedge in {{saved_ahead}} of them. In the median period, it had saved {{saved80}} percentage points relative to SPY, against {{saved90}} at 0.90× and {{saved95}} at 0.95×. The advantage has a limit, as 0.70× saved only {{saved70}} ([every strike and crisis in Appendix C](../../docs/optimisation/index.html#for-a-given-premium-deeper-strikes-tend-to-protect-more-at-the-low-of-a-crisis)).

The next figure holds the 8% trigger fixed through the 2007 to 2009 crisis and changes only the strike. It is a case in which the advantage nearly disappears by March 2009, with a loss of {{strike80_loss}} at 0.80× and {{strike95_loss}} at 0.95×, against {{roll_spy_loss}} for SPY. The 0.80× puts gained less on the smaller falls before September 2008, and every strike then held SPY without puts through the steepest part of the fall. The result also depends on the pricing model, which limits how far a volatility spike raises the price of a put. That limit was fitted to one short spike and is probably too severe for 2008. Without it, the losses are {{strike80_loss_plain}} and {{strike95_loss_plain}}. The chart opens on these two strikes, and 0.85× and 0.90× can be added from the legend.

In the calm market of 2013 to 2015, no put was sold and every strike spent the same premium. The strike therefore made almost no difference, with a return of {{strike80_calm}} at 0.80× and {{strike95_calm}} at 0.95×. A deeper put does cost more in an ordinary year, however, because it expires worthless more often. The median cost is {{deep_cost}} points a year at 0.80×, against {{deep_cost_90}} at 0.90×. Crises alone would favour a deeper strike, so the choice rests on many periods.

### Robustness across multiple windows: the hedge helps most in a crisis, yet incurs a cost in rising markets

Each hedge below starts on the first day of its period. Returns exclude dividends, both for SPY and for the hedged portfolio.

{{period_table}}

The hedge reduced the loss in the crisis by approximately 8 percentage points. It cost approximately {{calm_cost}} points of return in the calm period and {{mixed_cost}} in the mixed one, where the drawdown was no smaller than that of SPY. Over the full history, the hedged portfolio returned {{full_cagr}} a year against {{full_spy_cagr}} for SPY, although that lead is fragile. Appendix C compares every strike across [three crises](../../docs/optimisation/index.html#in-crises-every-strike-reduces-maximum-drawdown-relative-to-spy) and [three calm markets](../../docs/optimisation/index.html#in-calm-markets-hedging-costs-become-more-pertinent-whichever-strike-is-chosen).

A broader diversifier is an alternative to paying for puts. A fixed holding in energy, however, reduced drawdown mainly [where energy drove the fall](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall).

Each figure below carries four panels: the hedged portfolio against SPY, the value of the put as a multiple of its premium, implied volatility, and the units of SPY held. Triangles mark the opening and the sale of a hedge, diamonds mark a scheduled replacement, and bars at the top of the volatility panel mark time spent unhedged. Each figure opens on the strategy followed. Triggers of 4%, 6% and 10% at the same 0.90× strike, and strikes of 0.80× and 0.70× with the same 8% trigger, can be added from the legend.

#### Great Financial Crisis (Oct 2007 to Mar 2009): hedge sold four times, the last at 4.8 times its cost

After the sale in September 2008, implied volatility stayed too high to buy again until the 126-day limit reopened the hedge in March 2009. The portfolio was therefore unhedged for the worst of the fall, and held {{m_spy8_units_max}} units of SPY through it. It had entered the fall from a higher level, and finished the period {{crisis_ret}} against {{crisis_spy_ret}} for SPY.

#### Calm period (Jan 2013 to Jun 2015): each put was rolled and never monetised, eroding returns by {{calm_cost}} percentage points

SPY never fell 8% from its price at the last purchase, so the trigger was not reached and each put was rolled at expiry. Puts briefly reached up to 3.4 times their cost, yet still expired almost worthless. The last panel shows the cost directly, as a little SPY was sold each quarter to pay for the next put. Of the alternatives in the legend, only the 4% trigger led to a sale.

#### Mixed period (Jun 2020 to Jun 2021): no fall was deep enough to trigger a sale of the hedge

SPY fell 9.8% from its peak, but less than 8% from its price when each put was bought. The puts lost their value as the market rose, and the hedged portfolio finished behind SPY on return with the same drawdown. None of the alternatives in the legend led to a sale either, so their lines almost coincide.

#### 2026 (Jan 2026 to Dec 2026): hedge sold in March and in November

**I also conducted a deeper analysis of 2026, which I strongly recommend reading alongside this section** ([full analysis in Appendix C](../../docs/optimisation/index.html#deconstruction-of-approaches-to-protection-in-2026-from-the-iran-war-to-the-ai-sell-off)). It asks whether a different hedge would have worked better, and sells every hedge after the same 8% fall.

- **Puts on a different underlying did not work better.** Beneath the index, money rotated between sectors, and semiconductors fell much further than SPY. Puts on QQQ or on SMH, the semiconductor ETF, might therefore have been expected to pay more. For the same premium, a SPY holding returned {{cross_qqq_ret}} with QQQ puts and {{cross_smh_ret}} with SMH puts, against {{cross_spy_ret}} with SPY puts, and none of the three had a clearly smaller drawdown ([summary comparison](../../docs/optimisation/index.html#summary-comparison), [each underlying on its own](../../docs/optimisation/index.html#individual-comparisons-of-each-underlying)).
- **A larger holding in energy returned slightly more, with a deeper drawdown.** Spending the put premium on XLE, the energy sector ETF, changed little, with a return of {{spy_div_ret}} and a drawdown of {{spy_div_dd}} ([put hedge against energy](../../docs/optimisation/index.html#an-energy-diversifier-funded-by-the-same-budget-reduced-drawdown-by-less-than-the-put-hedge)). Holding {{mix_weight}} of the portfolio in XLE returned {{spy_mix_ret}} with a drawdown of {{spy_mix_dd}}, against {{y26_90_8_ret}} and {{y26_90_8_dd}} for the hedge followed here. Energy rose with the oil shock in March, but fell alongside SPY in the autumn. The same holding deepened the drawdown in the COVID crash ([energy across seven windows](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall)).

In the figure below, the hedge was sold on {{y26_90_8_sold1}} at {{y26_90_8_mult1}} times its cost, and on {{y26_90_8_sold2}} at {{y26_90_8_mult2}} times. Each sale bought SPY, which is why the last panel ends above one unit. The shaded period played no part in the scores.

#### The value of the hedge improves with time, and over the long term it has performed well

The table below starts a new hedge at the beginning of each month since 2006 and compares it with SPY over four lengths of time. A score above SPY means that the reduction in drawdown outweighed any return given up.

**How to read the table:** length is how long each hedge is held, and each row covers every window of that length, one starting in each month. The first two columns give the percentage of those windows in which the statement in the heading was true. The last two give the median difference from SPY across the same windows.

{{length_table}}

<sup>1</sup> Of all windows of that length, the percentage in which the maximum drawdown of the hedged portfolio was smaller than that of SPY.

<sup>2</sup> Of all windows of that length, the percentage in which the hedged portfolio had a relative score above 1, which is the score of SPY.

<sup>3</sup> Hedged portfolio less SPY, in percentage points. A negative change in drawdown is an improvement, and a negative change in return is the cost of the hedge.

The benefit grows with time, as a longer period is more likely to contain a fall. The median cost disappears over two years, the only length at which more than half of the hedges finished ahead of SPY. The cost is not always small: in one of every ten one-year periods, the hedge gave up more than {{year_cost_p90}} percentage points of return.

Over the full history, a single hedge held since 2006 returned {{d_all8_full_ret}}, against {{d_spy_full_ret}} for SPY. That lead rests on [a few days](#results-depend-significantly-on-timing) in which volatility spiked.

**Every hedge starts afresh.** Apart from that one, each result in this report opens the hedge on the first day of the period shown. A hedge already running since 2006 looks better, with a smaller drawdown than SPY in {{running_dd_share}} of one-year periods, as it can enter a period holding a put that has already gained. An investor starting today has no such put.

These periods overlap heavily and include the history used to choose the hedge, so the percentages describe the past rather than the probability of a future result.

## Conclusion

### Final evaluation

The hedge is best suited to an investor who wishes to remain invested in SPY, seeks to limit the depth of its drawdowns, and can accept a small cost in most years. It had a smaller maximum drawdown than SPY in {{year_dd_share}} of one-year periods, at a median cost of {{year_cost}} percentage points of return, and it helped most in the periods in which SPY performed worst. It is less suited to an investor who seeks a higher return, as it finished behind SPY in the calm and mixed periods, and its lead over the full history rests on a few days.

The evidence supports a range of strikes just below the market rather than one optimal combination, so a 0.90× strike with an 8% trigger is a reasonable choice and not a precise optimum. All of these results are in-sample and rest on modelled prices. The hedge is therefore a candidate for further testing and not yet a strategy ready to trade, and the limitations below set out what remains to be established.

### Primary limitations

#### Results depend significantly on timing

**A put bought too long before a fall has little left to give.** Close to expiry, a put barely responds to a fall in SPY or a rise in volatility. By March 2026, the put bought in January was close to expiry and sold for only {{y26_90_8_mult1}} times its cost. A 0.85× put bought on the same day was worth less than it cost, so it was not sold, and that hedge returned {{y26_85_8_ret}} for the year against {{latest_ret}} ([Appendix C](../../docs/optimisation/index.html#deeper-puts-had-decayed-by-the-march-trough-because-they-were-close-to-expiry)).

**A put bought when volatility is already high has less to gain.** Its premium is expensive at purchase, so a later spike raises it by a smaller multiple. Where SPY fell more than 5% during the life of a 0.90× put, those bought with implied volatility above 18% peaked at a median of {{entry_high_mult}} times their cost, against {{entry_low_mult}} times for those bought at or below it. The rule waits for volatility to fall only after a sale, and not at a scheduled replacement.

**One day can change the outcome.** In November 2026, the 8% trigger sold on {{y26_90_8_sold2}} at {{y26_90_8_mult2}} times cost, which was the low of that month. A 6% trigger sold two trading days earlier at {{y26_90_6_mult2}} times cost, and returned {{y26_90_6_ret}} over the year against {{y26_90_8_ret}}.

**A few days account for the long-run lead.** Over the full history, the hedged portfolio ended {{lead_all}} ahead of SPY. Without its best three days relative to SPY ({{best_days}}), it would have ended {{lead_ex3_behind}} behind. These were volatility spikes, when modelled option prices are least reliable.

##### Rolling forward before expiry, or longer-dated puts, could reduce this dependence

Rolling each put forward before it nears expiry, or buying puts with a longer time to expiry, would leave more value in the hedge whenever a fall arrives. The results might then depend less on when each put was bought, although I have not yet tested either.

#### Initial analysis: re-hedging at a lower strike could reduce time dependency

Once the puts are sold, the portfolio stays unhedged for {{sell8_spy_flat}} trading days in the median year with a sale, and it holds more SPY during that time. An alternative is to monetise incrementally, by stepping down: sell the puts, buy the same number at a lower strike, and invest only the difference in SPY. The portfolio then never goes without protection, so the result could depend less on when the next fall arrives.

Initial results favour it. With the same 8% trigger, stepping down has the higher median score at {{step_n_better}} of the {{step_n}} strikes. At 0.90× it scores {{step8_score}} against {{sell8_spy_score}}, and reduces the drawdown exceeded in one period in ten from {{sell8_spy_bad}} to {{step8_bad}}, at a median cost of {{step8_cost}} points a year against {{sell8_spy_cost}}. I compare the two strike by strike in [Appendix C](../../docs/optimisation/index.html#re-hedging-at-a-lower-strike-could-improve-on-selling-every-put), and trade by trade in [Appendix D](../../docs/put-hedging-v2/index.html#stepping-down-to-a-lower-strike-keeps-the-portfolio-hedged-and-can-reduce-the-worst-drawdowns). [Appendix D.2](../../docs/put-hedging-v2-steps/index.html) tests every trigger and strike, and finds that stepping down limits the worst drawdowns more, yet does not narrow the range of ending equity.

The hedge could also meet a need for cash. An investor who needs liquidity during a fall could sell the put, realising its gain, rather than sell the equity holding at a loss.

Below, I compare the selling rules at the 0.90× strike on score, maximum drawdown and ending equity, over {{d_n}} one-year periods. Filled circles are medians over all periods, and rings are medians over those in which SPY fell by at least 10%. Short lines mark the worst 10% of all periods. In the lower two panels, a line across the panel marks the same result for SPY. All of these results are in-sample ([each rule explained in Appendix D](../../docs/put-hedging-v2/index.html#comparing-the-selling-rules)).

#### The evidence is in-sample and rests on modelled prices

**Out-of-sample evidence is limited.** Only the period after 18 September 2026 played no part in the scoring. SPY returned {{unseen_spy}} over it, against {{unseen_ret}} for the hedge started in January. This is encouraging, but it is one sell-off over 14 weeks, and the decision to reinvest was made after it.

**Option prices are modelled.** They use historic implied volatility rather than option quotes. Unadjusted, the model overstates the response to a volatility spike: for a 0.90× SPY put in the November 2026 sell-off, it gained 283% against 186% for the listed contract ([Appendix A](../../docs/probing/index.html#modelled-puts-gain-more-than-listed-puts-in-a-volatility-spike)). The results here reduce that response, by an amount estimated from that one contract.

**Trading costs are assumed.** Each put is bought at 2% above its modelled price and sold early at 2% below it, whichever strike is used. Puts far below the market usually trade on wider spreads, so this still flatters them. SPY trades carry no cost.

The supporting tables are in [Appendix C](../../docs/optimisation/index.html#the-chosen-hedge-reduces-drawdown-in-most-years-yet-its-long-run-lead-rests-on-a-few-days).

#### Reliability must be further tested before the hedge can be traded

- **Combinatorial purged cross-validation (CPCV)** would repeat the selection on many combinations of training and held-out periods, testing the method of choosing a hedge rather than one hedge.
- **Simulated markets**, for instance from a GARCH model in which volatility changes over time, would test falls of different speeds and depths.
- **Staggered expiries** would split the budget across puts expiring at different times, reducing the dependence on when any one put was bought.
- **Option quotes and trading costs** would replace modelled prices.

The [closing assessment in Appendix C](../../docs/optimisation/index.html#additional-analysis-is-needed-to-validate-the-strategys-out-of-sample-performance-and-the-robustness-of-its-optimal-parameters) sets out what the evidence is insufficient to establish.

## Appendices

The studies behind this report build on each other and read best in order.

### [Appendix A: Testing option price dynamics over recent drawdowns](../../docs/probing/index.html)

Foundationally, I construct an artificial options pricer and examine how an outright protective put, a put spread and collar price and behave through one probing window. In particular, I explore the pricer's own mechanics, the smirk, term structure, and the cost of carrying a hedge, worked out step by step against a synthetic implied-vol surface.

### [Appendix A.2: Comparing modelled put prices with listed puts on SPY, QQQ and SMH](../../docs/listed-put-prices/index.html)

As the results rest on modelled prices, I compare the pricer with listed puts through the sell-off of November 2026. The comparison covers the 0.90× SPY put to which the model was calibrated, an at-the-money SPY put, and 0.90× puts on QQQ and SMH.

### [Appendix B: Option hedge structures compared over the GFC](../../docs/validation/index.html)

The following stage seeks to develop a strategy tailored to work around a put option's dynamics, primarily in rolling a hedge as long as it is reasonable, closing a hedge at a drawdown trigger, banking the gain (as opposed to allowing the option to decay), and waiting for cheaper insurance before re-opening. The stage compares four option structures and one monetisation policy against each other and a blind-roll control.

### [Appendix C: Optimising put option moneyness for drawdown-adjusted returns](../../docs/optimisation/index.html)

Extending this idea further, I then optimise how far out of the money a put should be struck, and how far the market should fall before the hedge is closed. A full parameter sweep is scored on windows spanning market environments including crises and calm stretches. Its opening section sets out [why the proceeds of a sale buy SPY](../../docs/optimisation/index.html#motivation-for-reinvesting-the-proceeds-in-spy), and it also compares puts with [a holding in energy](../../docs/optimisation/index.html#a-fixed-allocation-to-energy-reduced-drawdown-only-where-energy-drove-the-fall).

### [Appendix D: Making the put hedge affordable](../../docs/put-hedging-v2/index.html)

The latest stage examines how the proceeds of the hedge are put to use. I compare how large the hedge should be, whether its puts should be sold all at once or in steps, and what buying SPY with the proceeds adds, trade by trade.

### [Appendix D.2: Stepping down to a lower strike](../../docs/put-hedging-v2-steps/index.html)

Extending the comparison of selling rules, I examine whether replacing the put at a lower strike, rather than selling it outright, gives a narrower range of outcomes, at every drawdown trigger from 4% to 15% and every strike from 0.70× to 1.00×.
