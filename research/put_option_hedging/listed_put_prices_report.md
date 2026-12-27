# Comparing modelled put prices with listed puts on SPY, QQQ and SMH

## Abstract

How closely do the modelled prices behind this research follow puts that were actually listed? I compare the two through the sell-off of autumn 2026 and find that the model follows the 0.90× SPY put closely. From 30 October to 20 November 2026, the modelled price rose {{spy_090_model}}, against {{spy_090_listed}} for the listed put. This is the put to which the model's response to volatility spikes was fitted, so the match shows a successful fit and not an independent test.

The fit does not carry over to other underlyings. Over the same dates, the model overstated the gain of a 0.90× put on QQQ, at {{qqq_090_model}} against {{qqq_090_listed}}, and particularly on SMH, at {{smh_090_model}} against {{smh_090_listed}}.

<div class="callout">

**Main limitation:** the comparison covers one sell-off, {{days}} trading days and four puts. IBKR provides no price history for expired options, so the model cannot be compared with listed puts in 2008 or 2020 in this way.

</div>

## How the modelled prices are built

Historical prices of listed puts are limited, so I calculate them from the price of the underlying and its implied volatility, in three steps.

- **Implied volatility level:** I start from the 30-day at-the-money implied volatility that IBKR reports for the underlying each day.
- **Volatility by strike and expiry:** a lower strike or a longer expiry receives a higher implied volatility ([the volatility surface in Appendix A](../../docs/probing/index.html#the-volatility-surface)). Any rise in the level above 15% is reduced for puts with more than a month to expiry, as the market expects part of a spike to fade before they expire.
- **Price:** the Black-Scholes-Merton formula for a European put then gives the price ([the formula in Appendix A](../../docs/probing/index.html#the-option-value)).

The standard Black-Scholes-Merton model assumes one constant volatility and normally distributed returns. Allowing volatility to vary by strike reflects that large falls are more frequent than a normal distribution implies, which is why lower strikes carry a higher implied volatility. The model also reproduces a cost of protection that [rises steeply with the strike](../../docs/probing/index.html#protection-costs-fall-sharply-as-the-strike-falls).

The slope of volatility across strikes uses plausible values for an equity index and is not fitted to listed prices. Only the limit on volatility spikes is fitted, to the 0.90× SPY put below.

## The model follows the SPY put it was fitted to, and is less accurate for the others

Below, I compare the price of each listed put with its modelled price, and beneath it the implied volatility behind each. The buttons switch between the four puts. All expire on 19 March 2027, with strikes set relative to the price of the underlying on 27 October 2026. The dotted line shows the model without the limit on volatility spikes.

<!--FIGURE:put-0-->

<!--FIGURE:put-1-->

<!--FIGURE:put-2-->

<!--FIGURE:put-3-->

The table gives the price of each put at the start and end of the sell-off, and its change between them.

{{table}}

### The limit on volatility spikes corrects the 0.90× SPY put

Without the limit, the modelled 0.90× put rose {{spy_090_plain}}, well above the listed {{spy_090_listed}}. With it, the modelled price differs from the listed price by {{spy_090_error}} on an average day.

At the money, the limit makes the match worse. The modelled put rose {{spy_100_model}}, against {{spy_100_listed}} for the listed one and {{spy_100_plain}} without the limit. The model prices this put too high before the fall, so it gains by a smaller multiple.

### The limit is not suited to QQQ and SMH

The limit treats any implied volatility above 15% as a spike. That is reasonable for SPY, whereas the implied volatility of SMH is far higher even in calm markets. The model therefore lowers the volatility of an SMH put on an ordinary day, and prices it at a median of {{smh_090_ratio}} times its listed price. A put that starts too cheap then gains by too large a multiple when the market falls.

For QQQ the effect is smaller. The limit brings the modelled gain closer to the listed one, from {{qqq_090_plain}} to {{qqq_090_model}}, yet it remains above {{qqq_090_listed}}.

## What this means for the results

- **The main results use puts on SPY,** where the model follows the listed 0.90× put closely over this sell-off. They remain dependent on a limit fitted to one short spike, which is probably too severe for a long crisis such as 2008 ([the effect on each strike](../../docs/put-hedging/index.html#deeper-strikes-tend-to-protect-more-in-a-crisis-yet-a-single-window-such-as-the-gfc-cannot-decide-the-best-strike)).
- **Comparisons that use QQQ or SMH puts are less reliable.** The gains of SMH puts [in Appendix C](../../docs/optimisation/index.html#hedging-with-different-underlyings) in particular could be overstated, and a limit set relative to each underlying's usual volatility would be needed to improve them.

## Assumptions

- **Listed prices** are the last hourly midpoint between bid and ask on each day, and not traded prices.
- **Early exercise:** listed puts on these ETFs can be exercised before expiry, whereas the model prices puts that cannot. The implied volatility of each listed put allows for early exercise.
- **Interest rate and dividends:** the model uses 2% and no dividends, as in the rest of this research. The implied volatility of the listed puts uses 3.85% and approximate dividend yields of 1.2% for SPY, 0.6% for QQQ and 0.4% for SMH.
- **Data error:** IBKR reported an implied volatility of 126% for QQQ on 30 November 2026, for one day only. I leave that day out of the modelled QQQ price.

The listed prices were collected with [a step-by-step script](synthetic_vs_listed_put_prices.py), which also covers puts on S&P 500 and Nasdaq 100 futures ([full notes](../data_inspection/ibkr_options_probe.md)).
