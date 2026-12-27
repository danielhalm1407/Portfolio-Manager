# Optimising put option moneyness for drawdown-adjusted returns

*SPY, 5,201 daily bars, 2006-01-09 → 2026-09-18, priced with the ticker's own measured implied volatility. {{rank_n}} parameter combinations, each started afresh in {{grid_n}} one-year windows. Every put is sized to the same premium budget and paid for by selling SPY. Script: [`option_moneyness_optimisation.py`](option_moneyness_optimisation.py).*

# Abstract

This study optimises two parameters of a put hedge on SPY: how far out of the money the put is struck, and how far the market must fall before the put is sold to bank its gain. The hedge pays for itself. Each premium is met by selling SPY, and the proceeds of an early sale buy SPY back at a lower price. Every configuration spends the same premium budget, and is scored on its return and maximum drawdown relative to SPY.

Started afresh in each of {{grid_n}} one-year windows and sold after an 8% fall, strikes between 0.85× and 1.00× of the SPY price have similar median scores. At 0.90×, triggers of 8%, 10% and 11% score almost the same, and closer to the market a later sale or none at all scores slightly higher. This ranking depends on {{sell8_spy_episodes}} separate market falls and cannot settle the trigger. The [main report](../../docs/put-hedging/index.html) follows **0.90× with an 8% trigger**, mainly because a later sale costs more in a typical year. All results are in-sample, and an out-of-sample test is a later stage.

An earlier version of this page paid for its puts with cash that could fall below zero at no charge, kept the proceeds of each sale in cash, and excluded trading costs. Every figure and table below has been recalculated. Strikes below the market still [save more at the low of a crisis](#for-a-given-premium-deeper-strikes-tend-to-protect-more-at-the-low-of-a-crisis), although by less than before, and holding a put near the market to expiry becomes a stronger alternative. [Changing one assumption at a time](#the-assumptions-changed-since-the-initial-strategy-design-account-for-the-weaker-results) shows that the borrowing itself mattered little.

# Introduction

## Previous observations motivate this analysis

A preceding analysis in [pricing the hedge](../../docs/probing/index.html) demonstrateted that the cost of buying protection is steeply convex and increasing with respect to the strike. For instance, an at-the-money put costs roughly 14% of notional a year, a 0.90× put about 3.4%, and a 0.80× put almost nothing. It also served to exhibit that a hedge leg can reach multiples of its initial value at one or more points along its path, yet still expire worthless.

Furthermore, [running the hedge structures](../../docs/validation/index.html) through the 2007-09 crisis evidenced that adding a monetisation rule could contribute an additional seven percentage points of returns against an otherwise identical blind roll.

Both of those results used hand-picked parameters: a 0.90× strike and a 10% monetisation trigger, chosen to exercise the mechanism rather than selected. A threshold tested on the window that motivated it establishes nothing about the threshold. This analysis therefore asks the parameter question directly: **how far out of the money should the put be struck, and how far should the market fall before the hedge is closed?**

The answer must be read across both kinds of regime. In a crisis window more protection always appears better, because the carry it cost during the preceding quiet years falls outside the window. Scored on crises alone, the exercise would mechanically select the most expensive hedge available. The calm windows are what turn it into a trade-off rather than a tautology.

## Design of the empirical optimisation analysis

The design has three parts: the strategy itself, the strikes and triggers over which it is tested, and the windows on which its performance is judged.

### Strategy design

#### Premiums are paid by selling SPY, and early sales buy it back

Nothing is borrowed. A premium is paid first from any cash in hand, which for this strategy is what the expiring put returned that day, and then by selling SPY. When the trigger sells the puts, the proceeds buy SPY at that day's close. The strategy therefore holds no cash between trades, and the number of SPY units it holds falls with each premium and rises with each sale.

Two comparisons do hold cash. The blind roll never sells early and keeps any surplus from an expiry towards its next premium, and a matched version of the 8% sale keeps its proceeds in cash to isolate the effect of reinvesting them.

Each put is bought at {{c_spread}} above its modelled value and sold before expiry at {{c_spread}} below it. At expiry it settles at its intrinsic value. The response of implied volatility to a spike is reduced to match a listed put, which [rose less than modelled ones](../../docs/probing/index.html#modelled-puts-gain-more-than-listed-puts-in-a-volatility-spike). SPY trades carry no cost, and dividends are excluded.

#### Each strike is allocated the same premium budget

Every put is sized to an **equal premium budget**. At each roll or reopen, the hedge buys as many contracts at its strike as {{c_size}} of the premium of one 0.95× put would buy, per unit of SPY held. A 0.95× hedge therefore holds three puts for every four units, and a 0.80× hedge many times more. [Appendix D](../../docs/put-hedging-v2/index.html#choosing-the-size-of-the-hedge) explains the choice of three quarters.

This choice matters to a significant degree. Buying one put per unit at every strike, as the first version of this study did, compares a 0.80× hedge that cost almost nothing with a 0.95× hedge that cost several times as much. The deep strike's value could reach seven times its premium and still barely move the portfolio, so the strike axis was in effect a *spend* axis. Holding the spend fixed turns the question into the one worth asking: **for the same money, which strike protects best?** Over the full history this budget costs between {{spend_lo}} and {{spend_hi}} of equity a year, depending on how often each configuration monetises and reopens.

#### The assumptions changed since the initial strategy design account for the weaker results

Six assumptions differ from the version of this page first published. Below, I add them one at a time at three strikes, always with an 8% trigger, and give the return through the 2007 to 2009 crisis and the median score over the one-year windows. The last step is the strategy tested on this page.

<!--FIGURE:levels-assumptions-->

Paying for premiums by selling SPY made little difference, and slightly improved the result in the crisis, as the portfolio then held a little less SPY while it fell. In the crisis, the three changes that mattered were the smaller hedge, the smaller response of implied volatility to a spike, and buying SPY with the proceeds before the market had reached its low. The smaller hedge applies equally to every strike, as each now spends three quarters of the original budget. The response to a spike does not, because it reduced the gain on the 0.80× puts most.

For a hedge begun in October 2007, that change removes the advantage of the 0.80× strike by March 2009. This does not generalise. Over all windows with a deep fall, strikes between 0.80× and 0.85× [save the most for the same premium](#for-a-given-premium-deeper-strikes-tend-to-protect-more-at-the-low-of-a-crisis). The adjustment was also fitted to a single short spike, and is probably too severe for 2008, when volatility remained high for months.

### Parameter ranges tested

I search the full Cartesian product of two parameters, {{rank_n}} combinations in total:

| axis | values |
|---|---|
| strike, as a fraction of spot | every 0.025 from 0.700 to 1.000 |
| monetisation trigger, fall from the SPY price at purchase | none (blind roll), and every whole percentage point from 4% to 15% |

The tenor is held fixed at 63 trading days, corresponding approximately to 1 quarter. The "none" column is the blind roll (excluding any monetisation trigger), the reference against which the monetisation question is asked. After a monetisation the hedge waits until implied volatility is back below 0.18 before buying again, and reopens after 126 unhedged days regardless.

### Window selection and performance evaluation

Each combination is started from nothing on the first day of every window, as an investor beginning on that day would. A hedge already running can enter a window holding a put that has gained, which flatters its drawdown. Performance is judged by a [score relative to SPY](#the-relative-score-measures-performance-against-spy-on-a-common-scale), which combines the return and the maximum drawdown.

#### One-year windows are grouped by the type of market

A new window begins at the start of each month and lasts one year, which gives {{grid_n}} windows. They overlap, and amount to about {{grid_effective}} separate years. I choose the strike and the trigger on the **median** score over these windows, and report it for each type of window as well:

- **Drawdown** windows, {{n_drawdown}} in all, in which SPY fell at least 10% from a previous high.
- **Calm** windows, of which there are {{n_calm}}, in which SPY fell less than 5% and ended higher.
- **Mixed** windows, the remaining {{n_mixed}}.

#### Six named windows illustrate crises and calm markets

Six further windows, chosen by hand, show how the hedge behaves in particular markets. They illustrate the strategy and play no part in choosing its parameters:

| window | period | kind | SPY return | SPY max drawdown | peak implied vol |
|---|---|---|---|---|---|
| GFC | 2007-10 → 2009-03 | drawdown | −48.5% | 56.5% | 0.76 |
| COVID | 2020-02 → 2020-03 | drawdown | −20.5% | 34.1% | 0.79 |
| Rate shock | 2022-01 → 2022-10 | drawdown | −19.2% | 25.4% | 0.31 |
| | 2013-01 → 2015-06 | calm | +40.8% | 7.7% | 0.26 |
| | 2017-01 → 2017-12 | calm | +18.5% | 3.0% | 0.13 |
| | 2023-01 → 2024-12 | calm | +53.9% | 10.3% | 0.29 |

No window starts before 2006, because that is where measured implied volatility begins.

# Motivating different strike and monetisation configurations over a single window

Before searching the full grid, this section examines how a handful of configurations behave through a single window, the 2007-09 crisis, in order to motivate the choices the grid then compares. It sets out why a monetisation rule forms part of every configuration, why the proceeds buy SPY, why the strike axis extends deep out of the money, and why every strike is given the same premium budget.

## Motivation for monetisation

Before any grid, I examine the paths. Every path figure below shares four stacked panels on one time axis. The first shows **equity against SPY**, with every fill marked (▲ opened, ◆ rolled, ▼ monetised); hovering over a marker gives the reason for the trade, the puts bought and sold with their prices, and what was held afterwards. The second shows **the long leg's value as a multiple of the premium paid**. The third shows **implied vol and the reentry gate**, with a band wherever a strike sat unhedged. The fourth shows **the units of SPY held**. Where a figure compares more than two strikes, it opens on 0.80× and 0.95×, and the others can be added from the legend.

### Monetising early realises profits on puts that would otherwise be lost to time decay

A put gains as SPY falls, yet it loses that gain if it is held while its remaining life runs out. In the figure below, both strategies hold the 0.90× strike. The blind roll keeps each put to expiry through the 2007 to 2009 crisis, and the alternative sells every put after an 8% fall. The blind roll had the smoother path. It nevertheless lost {{m_blind_crisis_loss}}, against {{m_spy8_crisis_loss}} when the puts were sold early and the proceeds bought SPY, and {{m_spy_crisis_loss}} for SPY. Kept in cash, the same proceeds limited the loss to {{m_cash_crisis_loss}}.

The last panel shows the units of SPY held. Under the blind roll they only fall, as each premium is paid by selling SPY, whereas each early sale adds to them when the proceeds buy SPY. The version that keeps the proceeds in cash, and the other selling rules, can be added from the legend.

### A blind roll of deep out-of-the-money puts loses more than it protects

Below, I show four strikes, all sized to the same budget, held to expiry and re-struck every 63 days, starting without a position on the first day of the GFC window.

<!--FIGURE:levels-blind-->

Held blindly, the 0.80× and 0.85× strikes lost more than holding no hedge at all, and only the strikes nearer the market reduced the loss. The second panel shows why: the 0.80× position's value rises to many times its premium into each leg of the fall and then decays back towards zero before expiry, because nothing in the rule ever takes the gain. The nearest strike keeps more of its value to expiry, and gave the best result of the four.

### Monetisation exhibits the significant hedging potential of deeper out-of-the-money puts

In the figure below, a single rule changes: the puts are sold when SPY falls {{c_trigger}} from its price at purchase, and the proceeds buy SPY. The [next section](#motivation-for-reinvesting-the-proceeds-in-spy) explains that use of the proceeds.

<!--FIGURE:levels-armed-->

For this start date and trigger, the differences between strikes almost disappear. The 0.80× hedge now returns {{armed80_ret}} rather than {{blind80_ret}}, and every strike beats SPY on both return and drawdown. The deep strike's gain is realised rather than decayed, and it buys SPY. Each strike then sits unhedged from September 2008, holding slightly more SPY than it started with, through the steepest part of the fall.

### Monetising helps deeper strikes, which would otherwise decay, but not strikes close to the market

Below, I compare the 0.85× and 0.95× strikes when rolled blindly with the same strikes when sold after a fall of {{c_trigger}} and bought again once implied vol falls below 0.18.

<!--FIGURE:levels-compare-->

For the 0.85× strike, selling early recovers about {{gain85_ret}} percentage points of return at a similar drawdown. For the 0.95× strike it loses about {{gain95_ret}} points of return and deepens the drawdown by {{gain95_dd}}: a near-the-money put holds its value through expiry, so cashing it early gains little, and the unhedged wait that follows costs protection. The two decisions are therefore **not separable**. The value of the monetisation rule depends on the strike, so the surface below has a genuine interaction between its two axes, and reading either axis alone would mislead.

In this crisis, the 0.95× put held to expiry gave the best result of any shown here. A put held to expiry also gives up its whole premium in a year without a fall, which a single crisis does not show.

### Puts are only monetised if they are worth at least what they cost

The full-history runs of the first version revealed a defect in its monetisation rule. The drawdown trigger then compared SPY with its running peak, and that peak was carried across rolls. It could therefore fire at a point in the roll cycle where the *current* puts had gained nothing.

In the standing 0.80× programme, the put was struck at the October 2007 peak (strike 125). The trigger fired on 8 January 2008, with SPY at 138.91 and four trading days before that put expired, and sold it for **0.009 times** its premium. The rule then sat unhedged until implied vol fell back below 0.18 in May. A run that happened to roll on 2 January sold the same exposure that day for 1.65 times its premium. The difference was entirely where the fall arrived in the roll cycle, and it is the time decay of deep puts, described [below](#deeper-out-of-the-money-puts-carry-more-convexity-and-decay-faster), at its most extreme.

Every result on this page therefore applies two safeguards. The fall is measured from the price of SPY when the current put was bought, so a new put starts with a new reference. Furthermore, **the trigger does not sell a hedge worth less than its premium** after costs. If it fires while the multiple is below 1.0, the rule keeps the position and lets the ordinary roll replace it on schedule. A hedge that is not allowed to sell at a loss is held, and decays, for longer, so the second safeguard is not free in calm markets.

## Motivation for reinvesting the proceeds in SPY

Having established why the puts are sold early, this section considers what to do with the proceeds. It holds the strike at 0.90× and compares ways of selling the same puts. [Appendix D](../../docs/put-hedging-v2/index.html) examines each of them in full.

### Reinvesting the proceeds buys more units of SPY at a lower effective cost basis

The effective cost basis is the starting capital, less any cash in hand, divided by the units of SPY held. It is the price at which SPY returns the portfolio to its starting value, with open puts counted as worthless. For an investor who buys SPY and holds it, the basis stays at the price first paid. Premiums raise it, and the proceeds of the puts lower it.

<!--FIGURE:levels-basis-->

By the low of SPY on {{m_low_day}}, selling at 8% and reinvesting had lowered the basis from ${{m_spy_start}} to ${{m_spy8_basis_low}} and raised the holding to {{m_spy8_units_low}} units. Kept in cash, the same proceeds lowered the basis to ${{m_cash_basis_low}}, with no more SPY to benefit from a recovery. The blind roll raised its basis to ${{m_blind_basis_low}}.

The purchases also came at a cost. Sales on the way down bought SPY before the steepest part of the fall, so the maximum drawdown was {{m_spy8_crisis_dd}} with the proceeds in SPY and {{m_cash_crisis_dd}} with them in cash.

### The benefit of holding more SPY shows up in the recovery

Below, I first compare the strategies over the recovery, from the low of SPY to the end of 2010, with each portfolio holding what it held by then. The panels show the units held at the low, the return earned by SPY and by the puts, the total return beside the share of the loss since October 2007 recovered, and the number of trading days until half of that loss was recovered.

<!--FIGURE:levels-recovery-->

SPY gained {{m_spy_low_gain}}. The portfolio that had reinvested gained {{m_spy8_low_gain}} and the one holding cash {{m_cash_low_gain}}. The blind roll gained only {{m_blind_low_gain}}, as its puts cost {{m_blind_low_puts}} points while SPY rose. The recovery had not fully repaid the deeper fall by the end of 2010, when reinvesting had returned {{m_spy8_long_ret}} since October 2007 and cash {{m_cash_long_ret}}. Over the full history, reinvesting returned {{d_all8_full_ret}} against {{d_v1_full_ret}}.

The next figure follows the same portfolios day by day and opens on the recovery. The buttons above it show the decline and the whole period instead, each counted from its own first day.

The rest of this page therefore tests a strategy that sells all its puts on a fall and buys SPY with the proceeds. It asks which strike to buy, and how large the fall should be.

## Motivation for the range of strikes

### Deeper out-of-the-money puts carry more convexity and decay faster

The second panel of the figures above is where moneyness shows, and two properties of deep out-of-the-money puts govern everything that follows.

**Convexity.** A deep out-of-the-money put is almost entirely time value: it does little until the market falls a long way *and* implied vol jumps, and then its value multiplies far faster than a near-the-money put's. Under equal-budget sizing those multiples apply to many more contracts, so they reach the portfolio.

**Time decay.** The same property makes deep puts decay faster. A deep put has value only because there is still time for the price path to travel down to its strike. As expiry approaches, the remaining room for that path shrinks, the distance to the strike grows relative to the volatility left in the option's life, and the value collapses towards zero. A near-the-money put keeps some intrinsic or near-intrinsic value as expiry nears; a deep one keeps almost none. In proportional terms, therefore, theta is much more punishing for deep strikes, and a fall that arrives late in a roll cycle finds the deep put nearly worthless.

Whether a deep strike wins therefore depends on the *shape* and the *timing* of the fall: how deep, how fast, how far implied vol spikes, and where in the 63-day roll cycle it arrives.

## Motivation for a uniform premium budget

### An equal premium budget compares strikes for the same money

The first version of this study bought one put per unit of SPY at every strike. The hedges that protected most were then simply the ones that spent most, and they paid for that spending in every quiet year. An equal budget removes the difference in spending, so that a comparison between strikes is a comparison of what the same premium buys.

With equal spending, protection in a falling market no longer comes at the expense of the other windows. To test this, I rank every configuration twice by its median score, once over the {{n_drawdown}} drawdown windows and once over the rest, using the relative score defined under the approach to optimisation below. The rank correlation between the two is {{rank_rho}}, so a configuration that ranks well when SPY falls also tends to rank well otherwise.

The very best configurations nevertheless differ, as none is in the top ten of both. I therefore sort by the *worse* of the two ranks, because averaging would let a configuration that tops one set and bottoms the other look like a compromise. The three best are all strikes near the market, held to expiry or sold late:

{{rank_table}}

These rank well on the score alone. They also cost the most in a typical year, which is why the [comparison of triggers](#an-8-trigger-remains-a-reasonable-choice-when-the-proceeds-buy-spy) below considers cost as well.

# Performance across multiple windows

Having motivated the configurations, this section examines how they perform across several market environments, first over the six named windows and then through 2026, a year with two drawdowns: the sell-off that followed the Iran war and the AI sell-off of the autumn.

## Foundational analysis over three crisis and three calm windows

Below, I follow the same strategy through each named window, starting the hedge on its first day. Every put is sold after a fall of {{c_trigger}}, and the proceeds buy SPY. The first figure gives the maximum drawdown and the score of four strikes beside SPY, and what the puts of the deepest and the nearest strike were worth when they were sold. Hovering over a sale gives its date. The GFC is the window already shown [above](#monetisation-exhibits-the-significant-hedging-potential-of-deeper-out-of-the-money-puts), so the paths that follow begin with COVID.

<!--FIGURE:levels-windows-->

I read the panels against the hypothesis that a sharp, vol-spiking crash favours deep strikes and a slower decline favours nearer ones.

- **COVID supports the first half of the hypothesis.** Every strike was sold on 27 February 2020, when the 0.80× puts were worth 10.3 times their premium and the 0.95× puts 4.6 times. The difference between strikes is almost entirely what was realised on that one day, and the score follows the strikes. A result that rests on one day of modelled prices should be read with caution.
- **The GFC and the 2022 rate shock do not support the second half.** Both declines came in stages, and every strike was sold four times on the same dates. Of the four strikes, 0.85× scored best in both. The deeper puts gained more on the largest fall in each, and the nearer puts more on the smaller ones.
- **In calm windows every strike gives up return to premium**, which is unavoidable at a fixed budget, and no put was sold in any of them. All four strikes gave up almost the same return. In 2013-2015 and 2017 they still scored above SPY, as the hedge also trimmed small drawdowns. In 2023-2024 none did.

Of all the strikes tested, the best in each crisis lies between 0.75× and 0.875×, although the differences are small. Over many starting dates, deeper strikes also [save more at the low of each crisis](#for-a-given-premium-deeper-strikes-tend-to-protect-more-at-the-low-of-a-crisis).

## Deconstruction of approaches to protection in 2026, from the Iran war to the AI sell-off

This part examines the current market environment in more detail. It sets the put hedge against the timing of its legs, compares puts on different underlyings and two monetisation triggers, and sets the hedge against a diversifying holding in energy.

### How each hedge performed over the two drawdowns of 2026

The six named windows all lie in the past. To see how the strategy behaves in the current market environment, I run the same rule over 2026 to date, from 2 January to {{window_end}}, the last day of available data. This window contains the sell-off around the outbreak of the Iran war on 28 February. SPY fell {{spy_fall}} from its peak on {{spy_peak}} to a trough on {{spy_trough}} and had recovered that peak by {{spy_recovered}}. QQQ, standing in for a technology-weighted portfolio, fell further over the same period, by {{qqq_fall}}. From October the window also contains a second and deeper fall, as the companies enabling AI sold off through the midterm elections, Jensen Huang's resignation as Nvidia's chief executive and Anthropic's IPO. From its peak on {{spy_ai_peak}}, SPY fell {{spy_ai_fall}}. It nearly reached that low on 20 November, recovered about half of the fall by the start of December, and then fell to a slightly lower low on {{spy_ai_trough}}. QQQ fell {{qqq_ai_fall}} and SMH, the semiconductor ETF added here to represent the AI enablers, {{smh_ai_fall}}, both to their low on {{qqq_ai_trough}}.

As in the named windows, the hedge starts without a position, so it is opened in January as a new holder would open it. Four strikes are shown, 0.95×, 0.90×, 0.80× and 0.70×, each sized to the same premium budget and monetised after a fall of {{trigger}} from the price at purchase. The first figure compares the result at every strike and for each underlying, and the second shows the path of SPY at all four strikes. The [section after it](#hedging-with-different-underlyings) compares puts on SPY, QQQ and SMH at the 0.90× strike. The vertical lines mark key events of the conflict, grouped into war and diplomacy, energy infrastructure, shipping and freight, and fuel prices, and of the autumn, grouped into AI and markets and monetary policy. Each group can be shown or hidden from the legend, and hovering over an event's marker gives its detail and date. SMH's implied volatility has stayed above 0.27 since September, well above the 0.18 at which the hedge reopens after a monetisation, so under that rule an SMH hedge sold in July would never have been bought again. For SMH the reopening level is therefore scaled to its own volatility: the hedge reopens when implied volatility is at or below the 70th percentile of its previous 252 trading days, which is where 0.18 sits in SPY's implied volatility since 2006. The dotted line in the volatility panel shows this level.

<!--FIGURE:levels-2026-->

#### Altering the strike of the SPY hedge

For SPY, the March fall of {{spy_fall}} reached the {{trigger}} trigger. The 0.95× and 0.90× puts were sold, whereas the 0.80× and 0.70× puts were then worth less than they had cost, so the rule held them to expiry. In November every strike was sold within a day of the first low, with the proceeds buying SPY. The 0.95× hedge {{spy_095_mon}}, and returned {{spy_095_ret}}. The 0.80× hedge {{spy_080_mon}}, and returned {{spy_080_ret}}, against {{spy_ret}} for SPY alone. The puts bought after that were not sold in December, as SPY did not fall {{trigger}} from its price at purchase. Over the whole year, the programme spent {{spy_premium_pct}} of its starting value on premium. Part of the drawdown measured for the deeper strikes comes from three days of implied volatility data that appear to be in error, as explained [below](#deeper-puts-had-decayed-by-the-march-trough-because-they-were-close-to-expiry), and the last panel of the comparison above measures the drawdown without them.

### Hedging with different underlyings

#### Summary comparison

The choice of underlying for the puts may matter as much as the strike or the trigger. To isolate it, I hold a long SPY position and hedge it in turn with 0.90× puts on SPY, QQQ and SMH, each monetised after a fall of {{trigger}} in the underlying of the put, so SMH puts are sold on a fall in SMH and not in SPY. SPY is sold to pay for every put, and bought with the proceeds of every sale, whichever put is used. Each programme is scaled so that it spends the same total premium over the year as the SPY programme, so the comparison is of one hedge budget spent on different puts. The QQQ programme is scaled by {{cross_qqq_scale}} and the SMH programme by {{cross_smh_scale}}, as SMH puts cost far more. The first figure compares the results. In the second, the middle panel shows each put's value as a multiple of its premium, and the last the implied volatility of each underlying.

<!--FIGURE:levels-cross-->

The SMH puts were sold more often, {{cross_smh_n_mon}} times against {{cross_spy_n_mon}} for SPY's own puts, yet they rose to at most {{cross_smh_peak_mult}} times their premium, against {{cross_spy_peak_mult}} times for the SPY put sold on 20 November. SMH's implied volatility already stood well above SPY's before the sell-off, so its puts were expensive when bought and gained less relative to their cost as the market fell. At an equal budget, SPY's own puts returned {{cross_spy_ret}} with a drawdown of {{cross_spy_dd}}, and the SMH puts {{cross_smh_ret}} with {{cross_smh_dd}}. The QQQ puts were sold in early November, before most of the fall, and returned {{cross_qqq_ret}} with a drawdown of {{cross_qqq_dd}}. These results rest on synthetic option prices, so the multiples could differ in practice.

#### Individual comparisons of each underlying

Below, each underlying is held on its own and hedged with 0.90× puts on itself, monetised on the same {{trigger}} fall. The two drawdowns illustrate how closely the strategy depends on the depth of each fall relative to the trigger, measured from the price at which each put was bought. Both SPY and QQQ fell far enough from that price in March and again in November. SPY's own result at 0.90× is in the [figure above](#altering-the-strike-of-the-spy-hedge), where that strike can be added from the legend: the hedge {{spy_090_mon}}, and returned {{spy_090_ret}} with a drawdown of {{spy_090_dd_all}}, against {{spy_ret}} and {{spy_dd}} for SPY alone.

##### QQQ hedged with QQQ puts

The 0.90× hedge {{qqq_090_mon}}, and the 0.95× hedge {{qqq_095_mon}}. After the sale in November, QQQ fell for two more weeks, and the rule had already bought more of it. The two nearer strikes still finished ahead of QQQ, at {{qqq_090_ret}} and {{qqq_095_ret}} against {{qqq_ret}}, whereas the two deeper strikes finished behind it. Every strike trimmed the drawdown, once the erroneous volatility print described [below](#deeper-puts-had-decayed-by-the-march-trough-because-they-were-close-to-expiry) is excluded.

##### SMH hedged with SMH puts

For SMH, the hedge was sold in July, during a summer fall of {{smh_fall}}, and three times in November. Both its sales and its reopening follow SMH alone, never SPY. The 0.90× hedge {{smh_090_mon}}. It returned {{smh_090_ret}} with a drawdown of {{smh_090_dd_all}}, against {{smh_ret}} and {{smh_dd}} for SMH alone. The three nearer strikes finished well ahead, whereas 0.70× did not, and the protection came at a high price, as the programme spent {{smh_premium_pct}} of its starting value on premium over the year.

The size of this lead should be read with care. It comes from a handful of sales in one of the most volatile years for semiconductors, at modelled prices, and from buying SMH with the proceeds shortly before partial recoveries.

### Deeper puts had decayed by the March trough because they were close to expiry

The deeper strikes decayed to almost nothing through a fall that should have raised their value, since both a falling SPY and a rise in implied volatility increase the price of a put. To identify what offset them, I split the change in value of each January put between the four inputs its price depends on:

- **SPY price.** The effect of SPY moving towards the strike or away from it since the put was bought. It is positive once SPY is below its price at purchase, and negative while SPY is above it.
- **Implied volatility level.** The effect of the at-the-money volatility of the whole market rising or falling.
- **Skew slide.** Puts further below the market carry a higher implied volatility. As SPY falls towards the strike, the put is no longer as far out of the money and slides down that curve to a lower volatility, which takes back a little of the gain.
- **Time decay.** The effect of having less time left for SPY to reach the strike.

**The four contributions add up exactly to the change in the put's value.** The price of an option is not a sum of separate parts, so changing one input at a time and holding the others constant would leave a gap. I instead change the inputs one after another in all 24 possible orders and take the average effect of each. [Appendix A](../../docs/probing/index.html#what-changes-the-price-of-a-put-after-it-is-bought) sets out each input in the pricing formula and compares the two methods on a simple example.

All values are multiples of the premium paid. The thick orange line in the figure is **the overall value of the put divided by what it cost**. It starts at 1, a value of 2 means that the put has doubled, and 0 means that it is worthless. A contribution of +0.5 therefore added half of the original premium. The value on any day is 1 plus the four contributions.

Each leg was bought on {{att_opened}} and expired on {{att_expiry}}. The March trough on {{spy_trough}} came {{att_bars_left}} trading days before expiry, by which point implied volatility had risen from {{att_iv_open}} to {{att_iv_trough}}. The first figure below gives each leg's value at the trough as a multiple of its premium, the contribution of each input in the same units, and the value the same leg would have had at the same spot and volatility with its full 63 trading days still to run. The figure after it traces the same decomposition through the life of each leg, and its dashed line shows the value with the full tenor left on every day. That line is a second valuation of the whole put and not a fifth contribution.

The contribution of SPY is negative for much of January and February. SPY stood at {{att_open_px}} when the puts were bought and stood above that price on {{att_above}} trading days that followed, which moved it away from the strikes. On 9 February it was at {{att_feb_px}}, and this took {{att_070_feb}} times the premium off the 0.70× put. By {{spy_trough}} SPY had fallen to {{att_trough_px}}, and the contribution had become strongly positive for every strike.

<!--FIGURE:levels-attribution-->

For the 0.80× put, the fall in SPY contributed {{att_080_spot}} times the premium and the rise in implied volatility {{att_080_vol}}, while time contributed {{att_080_time}}. The time contribution is not a steady decay. A deep out-of-the-money put is worth only its time value, and the gains from a fall and a volatility spike exist only while there is time left for SPY to reach the strike. With {{att_bars_left}} trading days remaining those gains largely disappear, and the decomposition attributes their loss to time. Had the trough arrived with the full tenor left, the 0.80× put would have been worth {{att_080_full}} times its premium and the 0.70× put {{att_070_full}} times, against {{att_095_full}} times for the 0.95× put. The result in March therefore depends to a significant degree on when the fall occurred relative to the roll calendar, rather than on the pricing of deep strikes. A longer tenor, or a roll made with several weeks still to run, would reduce this exposure, and both are candidates for the out-of-sample stage.

A further observation concerns the data. IBKR's implied volatility for SPY prints 0.26 on 9 and 10 February, while the VIX closed at 17.4 and 17.8 on those days, and 0.24 on 17 August against a VIX of 15.2. On other days in 2026 the IBKR series runs about three points below the VIX, so these three prints are around twelve points out of line and are most likely errors in the data rather than market moves. They briefly inflate the value of every put, and 9 February becomes the running peak of each hedged portfolio, so the drawdown measured afterwards starts from an inflated level. Excluding the three days, the drawdown of the 0.80× programme is {{spy_080_dd_excl}} rather than {{spy_080_dd_all}}, and that of the 0.95× programme {{spy_095_dd_excl}} rather than {{spy_095_dd_all}}. The same applies to QQQ on 30 November, when IBKR's implied volatility prints 1.26 against around 0.25 on the days either side. The prints can be marked on the figures by selecting data notes in the legend. They are not removed, so every other result on this page includes them.

### An 8% trigger would have monetised the SPY hedge in March as well as November

Every hedge above is sold after an 8% fall. A later sale scores about the same over many periods, so I test here what it would have changed. Below, I compare the two triggers over 2026 on the 0.95× and 0.90× strikes, first by result and then as paths. In the paths, each strike keeps its colour and the 8% trigger is drawn dashed.

<!--FIGURE:levels-triggers-->

For SPY, the 8% trigger fired in March, where the 10% trigger did not, and both fired in November. The 8% trigger sold the 0.95× hedge on {{spy_095_t08_fired}} and returned {{spy_095_t08_ret}}, against {{spy_095_t10_ret}} under the 10% trigger, which sold it only on {{spy_095_t10_fired}}. The 0.90× hedge also did better under the 8% trigger, at {{spy_090_t08_ret}} against {{spy_090_t10_ret}}. QQQ returned more under the 8% trigger as well, with a deeper drawdown, as its puts were sold earlier in the November fall. For SMH, the 10% trigger finished ahead on both strikes with the smaller drawdown, because its last sale came at the low in November.

A shallower trigger gives up part of each sale in exchange for a higher chance of selling at all. Over the one-year windows, the two triggers gave the same score in {{t_same}} of the {{t_cells}} combinations of window and strike. The 8% trigger scored higher in {{t_lo}} and the 10% trigger in {{t_hi}}, so neither is consistently ahead. The out-of-sample stage will test the choice on windows it was not made from.

### Using an energy diversifier

#### An energy diversifier funded by the same budget reduced drawdown by less than the put hedge

A put hedge is one way to spend a risk budget. Another is to hold an asset that tends to rise when the portfolio falls. Below, I compare the two over the same 2026 window. Each time the 0.95× put programme opens a hedge, the diversified portfolio instead spends exactly the same premium on XLE, the S&P 500 energy sector ETF, and holds it to the end of the window. Both sell the index to pay for it, so the only difference is what the money buys. Triangles on the diversifier's line mark each purchase of XLE, and the deeper strikes are available in each figure's legend.

<!--FIGURE:levels-energy-->

XLE rose {{xle_to_trough}} between the start of the year and the SPY trough on {{spy_trough}}. Over the whole window, the diversifier returned {{spy_div_ret}} for SPY against {{spy_ret}} for SPY alone, with a drawdown of {{spy_div_dd}}, whereas the put hedge returned {{spy_095_ret}} with a drawdown of {{spy_095_dd_all}}. For QQQ, the put hedge returned {{qqq_095_ret}} with a drawdown of {{qqq_095_dd_all}}, and the diversifier {{qqq_div_ret}} with {{qqq_div_dd}}. For SMH, the put hedge returned {{smh_095_ret}} with {{smh_095_dd_all}}, and the diversifier {{smh_div_ret}} with {{smh_div_dd}}.

Two qualifications apply. First, the effect is small in absolute terms because the budget is small. The trade blotter below records each purchase of XLE, the premium it replaces as a share of the index's price, and the weight of XLE in the portfolio after the purchase. Each purchase costs between {{premium_pct_lo}} and {{premium_pct_hi}} of the price of SPY, so the same cash buys a position in XLE of a similar size. At the March trough on {{spy_trough}}, XLE made up {{xle_weight_at_trough}} of the portfolio, and its weight never exceeded {{xle_weight_max}}. That is too little for a rise of {{xle_peak_to_trough}} in XLE, from SPY's peak to its trough, to offset a fall of {{spy_fall}} in the index.

{{blotter_table}}

A deliberate allocation shows what the diversifier can do at a meaningful size. A portfolio of {{mix_core}} SPY and {{mix_weight}} XLE, bought on 2 January and held, returned {{spy_mix_ret}} with a maximum drawdown of {{spy_mix_dd}}, against {{spy_ret}} and {{spy_dd}} for SPY alone. The equivalent QQQ portfolio returned {{qqq_mix_ret}} with a drawdown of {{qqq_mix_dd}}, and the SMH portfolio {{smh_mix_ret}} with {{smh_mix_dd}}, against {{smh_dd}} for SMH alone. A diversifier can justify a larger weight than a hedge because it is not a pure cost, as it can earn a return of its own when markets are calm. Second, the result depends on the nature of the shock. A conflict that drives energy prices higher is the case in which an energy position is most likely to rise as equities fall, and the same position may offer little protection in a crash with a different cause. The comparison therefore needs the full set of windows before it can support a conclusion, and a refiners ETF is the intended diversifier for that test.

#### A fixed allocation to energy reduced drawdown only where energy drove the fall

The first half of the 2026 window is an oil shock, the one kind of fall in which an energy position is most likely to rise. To test whether the result carries over to other conditions, I hold the same {{mix_core}} SPY and {{mix_weight}} XLE portfolio over each of the six named windows, bought on the first day of each window and held to its end. Below, I compare its maximum drawdown and return with SPY and XLE held alone, with 2026 shown last for reference.

The allocation clearly reduced drawdown only in the 2022 rates sell-off, when energy itself drove the market. In 2026 it raised the return, as energy gained from the oil shock in the spring, yet the maximum drawdown was slightly deeper, because energy fell alongside SPY in the autumn. In the GFC, XLE fell alongside the index and the allocation changed the drawdown very little, and in the COVID crash XLE fell further than the index, so the allocation deepened the drawdown. In the three calm windows it cost return, as energy lagged a rising index. An energy allocation therefore offers protection against a particular kind of shock rather than against drawdowns in general, and the two crashes the put hedge is designed for are the two in which it offered least.

# Key takeaways from performance across windows

Across the six named windows, the performance of the hedge separates into two patterns, one for crises and one for calm markets.

## In crises, every strike reduces maximum drawdown relative to SPY

The optimisation metric introduced in the following section is built from two ingredients, return and maximum drawdown, and I first examine each on its own. Every grid below shows strike against window at the {{c_trigger}} trigger, with SPY as its own row and the 5%-a-year portfolio-budget hedge (see the section on alternative strategies) beneath it. Colour is normalised within each column, so it ranks configurations inside a window; the printed number is the raw value.

The grid below shows maximum drawdown, where lower is better. SPY's 56.5% in the GFC came down to between 49% and 54%, the 34.1% of COVID to between 29% and 32%, and the 25.4% of the rate shock to between 17% and 21%. Strikes between 0.80× and 0.90× were at or near the best in all three. In calm windows there is little to cut, and every strike finished within about one point of SPY.

## In calm markets, hedging costs become more pertinent, whichever strike is chosen

The grid below shows total return, where higher is better. In calm windows every hedge earned less than SPY, and with an equal budget the strikes gave up almost the same amount. The return is shown here because it is the more familiar figure. The metric below uses ending equity, 1 + R, which is what a dollar invested at the start is worth at the end and is never negative.

<!--FIGURE:levels-window-returns-->

No put was sold early in any of the three calm windows, so each strike paid the same premiums and received almost nothing at expiry. The strike matters when the market falls, and the budget when it does not.

# Approach to optimisation

The windows above show how each configuration performs, but not which configuration is best. Answering that requires a single metric that ranks configurations consistently across windows, and a procedure that finds the parameters which maximise it.

## Choosing an appropriate optimisation metric

### Adjusting the metric for comparability

A useful metric must reward return and penalise drawdown together, and must remain comparable across windows whose returns and drawdowns differ by an order of magnitude.

#### Combining return and drawdown into a single ratio

The grid below combines the two as (1 + R) / MDD: the ending equity of a dollar per unit of drawdown suffered.

<div class="math">
(1 + R<sub>w</sub>) / max( MDD<sub>w</sub> , 0.02 )
<span class="where">R<sub>w</sub> total return over the window · MDD<sub>w</sub> maximum peak-to-trough drawdown within it, floored at 2%</span>
</div>

Unlike a plain Calmar ratio, this cannot invert. 1 + R is a wealth multiple, positive for any loss short of total ruin, so a deeper drawdown can only lower it. It is still not comparable *across* windows: 2017's small drawdowns put every configuration far above the GFC's. It therefore ranks configurations within a column but cannot be pooled.

#### The relative score measures performance against SPY on a common scale

Dividing through by SPY's own value on the same window gives the optimisation metric:

<div class="math">
score = [ (1 + R<sub>w</sub>) / (1 + R<sub>w</sub><sup>SPY</sup>) ] / [ max(MDD<sub>w</sub>, f) / max(MDD<sub>w</sub><sup>SPY</sup>, f) ]
<span class="where">relative wealth over relative drawdown, both measured on the same slice · f = 2% · SPY scores exactly 1.0 on every window</span>
</div>

A score above 1.0 means the configuration ended richer than SPY, fell less, or both. Because both factors are positive, the score always rises with return and falls with drawdown, on winning and losing windows alike. Because SPY is 1.0 everywhere, every window shares one scale, so the grid below uses a single colour scale centred on 1.0 rather than one per column.

**This replaces the floored Calmar ratio used in the first version of this study**, which had a material defect. When the window return is negative, dividing by a *larger* drawdown moves the ratio *towards* zero, so a deeper drawdown scored better. On the GFC, under that version's sizing, a 0.80× hedge that lost 54.0% with a 59.5% drawdown outranked a 0.95× hedge that lost 42.4% with a 44.5% drawdown. All three crisis windows have negative returns, so every crisis ranking inherited the inversion. The floored Calmar is still computed on every row for comparison; nothing ranks on it. The drawdown floor never binds: every window here, calm ones included, has a drawdown of at least 2.5%.

## Choosing an appropriate mechanism to optimise the metric

With the metric fixed, the optimal parameters can be read in two ways: as the best cell of the discrete grid of simulated configurations, or as the maximum of a smooth curve or surface fitted through the grid, which allows the optimum to fall between grid points.

### Optimal parameters from a discrete grid of choices

#### The median score of every strike and trigger

I rank configurations by their median score, so that a few exceptional windows cannot decide the ranking. At 0.90× with an 8% trigger, for instance, the best window scored {{max_90}}, against a median of {{grid_median}}.

- **Strikes nearer the market score best.** With the 8% trigger, the medians from 0.85× to 1.00× lie between {{plateau_lo}} and {{plateau_hi}}, against {{grid_median80}} at 0.80× and {{grid_median70}} at 0.70×.
- **The best trigger depends on the strike.** An 8% trigger has the highest median at every strike from 0.70× to 0.90×. From 0.925× upwards, a deeper trigger or no early sale at all scores slightly higher.
- **Selling matters less close to the money.** Held to expiry, the 0.90× put scores above SPY in {{roll_grid_wins}} windows, against {{grid_wins}} when it is sold at 8%. At 0.95×, the medians are {{roll95_grid_median}} rolled and {{sell95_grid_median}} sold.
- **No single configuration stands out.** The highest median among the early sales is {{best_median}}, at {{best_strike}}× with a trigger of {{best_trigger}}, and a {{roll_best}}× put held to expiry matches it. Both cost more, at {{best_cost}} and {{roll_best_cost}} points of return in the median year against {{sell8_spy_cost}} for the hedge followed in the main report, which is 0.90× with an 8% trigger and a median score of {{grid_median}}.

<!--FIGURE:levels-best-trigger-->

Several choices here were made after seeing earlier results, so this evidence is in-sample. These include the length of the windows, their monthly starts, the size of the hedge, the funding rule and the reinvestment of proceeds. The figure at the end of this section gives the median score of every configuration that sells early. Nothing here is smoothed.

#### The choice of strike and trigger matters most during drawdowns

The figure below gives the range of median scores across strikes and triggers, for all windows and for each type.

<!--FIGURE:levels-spread-->

The choice matters most in drawdown windows, where a put can gain enough to be sold. In calm windows no trigger of 8% or more is reached, so only the strike makes a difference.

### Optimal parameters over a continuous range of choices

#### Evaluating fitting procedures to find the optimal choice of a single parameter

##### Overview of performance across strikes, holding the drawdown trigger fixed

A smooth curve fitted through the grid allows the optimum to be read between tested strikes as well as on them. Before any surface, I apply the same idea in one dimension. Below, I fix the trigger at {{c_trigger}} and plot the median score at each strike, first over all {{grid_n}} windows and then for drawdown and calm windows. The horizontal lines show the 10th and 90th percentiles over all windows. The medians of mixed windows and the best and worst window at each strike can be added from the legend.

Two features are visible before any fitting. The spread *between* windows at a given strike is far larger than the change *along* the strike axis: at 0.90×, the score lies between {{p10_90}} and {{p90_90}} in the middle 80% of windows. The medians also follow a pattern. In drawdown windows they are highest at {{drawdown_strike}}×, whereas in mixed windows they keep rising to {{mixed_strike}}×.

##### Comparison of fitting procedures

Below, I compare three ways of fitting a smooth curve through the medians over all windows, in increasing order of flexibility. The points stay the same in each figure and only the curve changes. The same procedure fitted to each type of window can be added from the legend.

###### A global polynomial cannot bend locally

The simplest smooth fits one polynomial to the whole axis by least squares:

<div class="math">
f(m) = β<sub>0</sub> + β<sub>1</sub> m + β<sub>2</sub> m<sup>2</sup> &nbsp;&nbsp;&nbsp; minimising &nbsp; Σ<sub>i</sub> ( y<sub>i</sub> − f(m<sub>i</sub>) )<sup>2</sup>
<span class="where">m moneyness (strike / spot) · y<sub>i</sub> the median score at strike i · three coefficients, so three degrees of freedom</span>
</div>

Its weakness is that it is *global*: one set of coefficients must fit both ends at once, so a bend at the deep out-of-the-money end drags the fit at the at-the-money end with it. Here it captures the rise from 0.70× (in-sample R² {{quad_r2}}), but it must be symmetric around its peak, which it places at {{quad_peak}}×. The medians instead rise steadily and then level off.

###### A regression spline bends locally but its knots are arbitrary

A spline divides the axis at **knots** and fits a separate cubic on each piece, joined so that the curve, its slope and its curvature are all continuous at every knot. In B-spline form:

<div class="math">
f(m) = Σ<sub>j=1</sub><sup>K+4</sup> α<sub>j</sub> B<sub>j</sub>(m) &nbsp;&nbsp;&nbsp; minimising &nbsp; Σ<sub>i</sub> ( y<sub>i</sub> − f(m<sub>i</sub>) )<sup>2</sup>
<span class="where">B<sub>j</sub> cubic B-spline basis functions, each non-zero over at most four adjacent pieces · K interior knots, here three, at 0.775, 0.85 and 0.925 (dotted verticals) · K + 4 = 7 coefficients</span>
</div>

Each piece bends independently, which resolves the polynomial's weakness but introduces another: nothing in the data determines how many knots to use or where to place them. Too few, and the curve cannot bend where it needs to; too many, and it follows every point. With three hand-placed knots it follows the levelling off (R² {{regr_r2}}) and moves the peak to {{regr_peak}}×, but it uses seven coefficients for thirteen points.

###### A penalised spline lets the data choose its smoothness

The fit actually used is a **P-spline** (Eilers and Marx): many knots on an evenly spaced grid, and a penalty on how sharply neighbouring coefficients change, so that the *penalty*, rather than the knot count, controls how much the curve can bend.

<div class="math">
minimise &nbsp; ‖ y − Bα ‖<sup>2</sup> + λ ‖ D<sub>2</sub> α ‖<sup>2</sup> &nbsp;&nbsp;&nbsp; so &nbsp; α̂ = ( BᵀB + λ D<sub>2</sub>ᵀD<sub>2</sub> )<sup>−1</sup> Bᵀy
<span class="where">B the n × 8 cubic B-spline basis on six evenly spaced knots from 0.70 to 1.00 (dotted verticals) · D<sub>2</sub> second differences, (D<sub>2</sub>α)<sub>j</sub> = α<sub>j</sub> − 2α<sub>j+1</sub> + α<sub>j+2</sub> · λ ≥ 0 the smoothing parameter</span>
</div>

At λ = 0 this is an unpenalised regression spline on more knots. As λ grows, the penalty flattens the second differences, and the limit is a **straight line**, because a straight line has zero second differences. A straight line is therefore the honest null hypothesis: the curve bends only where the data justify the bend.

λ is chosen by **generalised cross-validation**, an approximation to leaving each point out in turn:

<div class="math">
GCV(λ) = n · RSS(λ) / ( n − edf(λ) )<sup>2</sup> &nbsp;&nbsp;&nbsp; edf(λ) = trace[ B ( BᵀB + λ D<sub>2</sub>ᵀD<sub>2</sub> )<sup>−1</sup> Bᵀ ]
<span class="where">RSS residual sum of squares · edf effective degrees of freedom: about 2 for a straight line, up to the coefficient count for an unpenalised fit</span>
</div>

This differs from a classical **smoothing spline**, which places a knot at *every* distinct data value and penalises the integrated squared second derivative ∫ f″(m)² dm. The two are close relatives, since a second-difference penalty on evenly spaced B-spline coefficients is a discrete version of that integral, and with thirteen distinct strikes they would give nearly the same curve. The P-spline is used because it needs eight coefficients rather than one per point, and gives λ, edf and GCV in closed form.

**Here GCV keeps most of the flexibility**, with {{pspl_edf}} effective degrees of freedom out of 8. A median over {{grid_n}} windows carries little noise, so the penalty has little to remove. The curve peaks at {{pspl_peak}}× and is nearly flat from 0.85× to 1.00×. The high R² ({{pspl_r2}}) describes the fit to the medians only. It says nothing about how far a single year can be from its median, which the horizontal lines show.

#### Extending the fitting procedure to find the optimal choice of multiple parameters

##### Extending the fit to both parameters with a tensor-product surface

The same construction extends to both axes at once. The basis is the product of a moneyness basis and a trigger basis, with one penalty along each axis:

<div class="math">
f(m, d) = Σ<sub>j</sub> Σ<sub>k</sub> α<sub>jk</sub> B<sub>j</sub>(m) C<sub>k</sub>(d)
<br>
minimise &nbsp; ‖ y − (B ⊙ C) α ‖<sup>2</sup> + λ<sub>m</sub> ‖ (D<sub>2</sub> ⊗ I) α ‖<sup>2</sup> + λ<sub>d</sub> ‖ (I ⊗ D<sub>2</sub>) α ‖<sup>2</sup>
<span class="where">m moneyness, d monetisation drawdown · B<sub>j</sub>, C<sub>k</sub> cubic B-spline bases, six per axis, so 36 coefficients · ⊙ the row-wise product of the two bases · two smoothing parameters, because the axes are different quantities in different units, both chosen by GCV</span>
</div>

**One caution applies to reading these surfaces.** They are fitted to medians on a fixed grid, which carry little noise, so the fit stays close to the tested values ({{surf_edf}} effective degrees of freedom out of 36). The position of its highest point is only as reliable as the tested medians around it. Where several of those are almost equal, the position carries little information, and the tested medians should be read instead.

# Evaluation of optimal parameter choices

This section assesses what the fitted optima imply, first taking the optimisation at face value and then adjusting it for robustness across market environments.

## Assessment of pure optimisation

### The fitted optimum differs between types of window

The first figure below gives the best combination tested for each type of window, beside the highest point of the surface fitted to the same medians. Where several triggers reach the same score to two decimal places, all of them are shown.

<!--FIGURE:levels-optima-->

- **Over all windows, the optimum is close to the market with a late sale.** The strike followed in the main report, 0.90× with an 8% trigger, scores {{grid_median}} against {{best_median}} at the best combination tested, and costs less in a typical year.
- **In drawdown windows, the optimum is 0.90× with a sale at about 12%.** This is the only type in which the trigger makes a clear difference.
- **In mixed and calm windows, the strike decides the score.** Strikes at or close to the market score best, and almost any trigger gives the same result.

The figure below shows the score of every strike and trigger. It opens on the median of all windows, and the buttons switch to the worst 10% and 20% of windows, and to the median of the drawdown and calm windows. The numbers are the tested levels and the colour is the surface fitted to them, so a peak in the colour can be checked against the numbers beneath it. White is the score of SPY, and all five views share one colour scale.

#### Maximum drawdown by strike and trigger

Below, the same views show maximum drawdown alone. White is the drawdown of SPY over the same windows, and blue is a smaller one.

- **Every combination has a smaller median drawdown than SPY.** The medians lie between {{sf_dd_lo}} and {{sf_dd_hi}}, against {{sf_dd_spy}} for SPY, so the choice of strike and trigger makes little difference in a typical window.
- **The choice matters more in the worst 10% of windows, where a later sale protects more.** At 0.90×, that drawdown falls from {{sf_dd10_90_4}} with a 4% trigger to {{sf_dd10_90_15}} with a 15% trigger, against {{sf_dd10_spy}} for SPY.

#### Ending equity by strike and trigger

Below, the views show the value of $100 at the end of each window. White is the value of SPY over the same windows, and blue is a higher one.

- **The cost of the hedge is visible in the median, where every combination ends below SPY.** The highest median is {{sf_eq_hi}}, against {{sf_eq_spy}} for SPY.
- **In the worst 10% of windows, most combinations end above SPY.** This holds for {{sf_eq10_ahead}} of the {{sf_cells}} tested. At 0.90× the level is {{sf_eq10_90_5}} with a 5% trigger and {{sf_eq10_90_15}} with a 15% trigger, against {{sf_eq10_spy}} for SPY, so an earlier sale is better here, whereas a later one is better for drawdown.
- **In calm windows, no choice changes the ending value.** Every strike spends the same premium and every put expires worthless, so each combination ends at a median of {{sf_eq_calm}}, against {{sf_eq_calm_spy}} for SPY.

### Snapping the optimum to a tradeable strike

A fitted optimum is a real number, and no exchange lists most of them. The surface over all windows peaks at a strike of {{snap_from}} times the price of SPY. With SPY at {{snap_spot}}, the nearest listed strike is **{{snap_strike}}**, or {{snap_to}} times the price, and the fitted score changes by {{snap_cost}}. For the strike followed in the main report, the nearest listed strike to 0.90× is {{snap_followed}}, or {{snap_followed_to}} times the price.

Rounding to a listed strike therefore costs nothing that matters, because the surface is nearly level around its optimum. The figure below shows the same slice of the surface in full and close to the optimum.

## Accommodating the optimisation for robustness across environments

### The trigger matters mainly in windows with a deep fall

The choice of trigger can only affect a window in which SPY falls far enough to reach one. I therefore compare the triggers within each type of window.

- **In calm and mixed windows, triggers from 8% upwards are almost interchangeable.** No trigger of 8% or more was reached in any calm window, so they all give the same score there. In mixed windows the median never moves by more than {{move_mixed}}. The strike alone decides the score in both.
- **In drawdown windows, a later sale scores higher at 0.90×.** The best trigger there is {{deep_best}}, at {{deep_best_score}}, against {{deep_8}} at 8%. This advantage does not carry over to the median of all windows, where 8% scores {{sell8_spy_score}} and 13% scores {{sell13_spy_score}}.
- **The 8% and 13% triggers win equally often.** At 0.90× they give the same score in {{late_same}} windows, 8% scores higher in {{late_worse}} and 13% in {{late_better}}.

The drawdown windows also overlap, and their sales at 8% began in only {{fall_n}} separate falls. The figure below groups the windows by the fall in which the 8% trigger first sold, and gives the median score at 0.90× for every fall that appears in at least eight windows. The bars show how many windows each median rests on. The later triggers scored better around 2011, 2018 and 2020, when SPY kept falling after the sale at 8%, and worse around 2007, 2010 and 2015. Around 2025, 13% scored above 8% and 11% below it.

<!--FIGURE:levels-falls-->

When I leave out the windows of one fall at a time, 8% keeps the highest median at 0.90× in {{fall_keep}} of the {{fall_n}} cases, and otherwise gives way to {{fall_other}}. A preference for any trigger between 8% and 13% is therefore a statement about a handful of falls.

### For a given premium, deeper strikes tend to protect more at the low of a crisis

The median score mixes crises with ordinary years. Here I consider only protection, using the {{saved_n}} one-year windows in which SPY fell at least 20% below its starting price. Below, I give the loss avoided at the low of SPY, in percentage points of the starting value and as a median over the windows of each crisis. Every hedge is sold at 8% and spends the same premium at each purchase.

<!--FIGURE:levels-saved-->

- **Strikes between 0.80× and 0.85× save the most.** At the low, the 0.80× hedge was ahead of the 0.95× hedge in {{saved_ahead}} of the {{saved_n}} windows. The same premium buys many more puts further from the market, and those puts gain a larger multiple of their cost.
- **The advantage has a limit.** At 0.70× the puts have often decayed by the time SPY falls 8%, and the median saving is {{saved70}} points, against {{saved80}} at 0.80×.
- **The pricing of volatility spikes affects the size of the advantage and not its direction.** The model limits how far a spike raises the price of a three-month put. Without that limit, the median saving is {{saved80_plain}} points at 0.80× and {{saved95_plain}} at 0.95×.
- **This protection costs more in an ordinary year.** Across all {{grid_n}} windows, the median cost is {{deep_cost}} points a year at 0.80× and {{deep_cost_90}} at 0.90×, which is why the median score favours the nearer strike. This also holds without the limit on spikes, where the median scores are {{plain80}} at 0.80×, {{plain85}} at 0.85×, {{plain90}} at 0.90× and {{plain95}} at 0.95×.

The windows overlap and come from only three crises, so they show a consistent direction rather than {{saved_n}} independent results.

### An 8% trigger remains a reasonable choice when the proceeds buy SPY

Buying SPY with the proceeds could have changed the best time to sell, as an earlier sale also buys SPY earlier in a fall. Below, I hold the strike at 0.90× and compare every trigger with a matched version that keeps the proceeds in cash. Cost is the median shortfall in return against SPY, in points a year. Bad drawdown is the maximum drawdown exceeded in one window in ten, which for SPY alone was {{sell_spy_bad}}. The number of sales and the days without a put are the same for both, as the use of the proceeds does not affect when a put is bought or sold.

<!--FIGURE:levels-sell-->

- **8% has the highest median score under both uses of the proceeds, by a margin too small to rely on.** With the proceeds in SPY, triggers from 9% to 11% are within about 0.01 of it, and 13% scores {{sell13_spy_score}}.
- **The cost favours 8% more clearly.** It is {{sell8_spy_cost}} points a year at 8%, {{sell10_spy_cost}} at 10% and {{sell13_spy_cost}} at 13%, because a deeper trigger is reached in fewer windows and more puts expire worthless. In windows without any sale the median cost was {{sell8_spy_quiet}} points, whichever trigger was set.
- **Selling at 5% is cheaper and protects less.** The bad drawdown rises from {{sell8_spy_bad}} to {{sell5_spy_bad}}, as SPY is bought earlier in the fall and the portfolio is then unhedged.
- **Reinvesting lowers the cost and deepens the worst drawdowns.** At 8%, buying SPY reduced the median cost from {{sell8_cash_cost}} to {{sell8_spy_cost}} points and raised the bad drawdown from {{sell8_cash_bad}} to {{sell8_spy_bad}}. The median score is slightly lower than with cash at every trigger up to 11%.

The number of windows with a sale overstates the evidence. The {{sell8_spy_sold}} windows with a sale at 8% first sold in only {{sell8_spy_episodes}} separate falls, and those at 15% in {{sell15_spy_episodes}}. In the median window with a sale, the portfolio spent {{sell8_spy_flat}} trading days of the year without a put.

### Re-hedging at a lower strike could improve on selling every put

The main weakness of selling every put is the time spent without one. An alternative is to step down: sell the puts, buy the same number at the same distance below the new SPY price with the same expiry, and invest only the difference in SPY. Below, I compare the two at every strike, using the premium budget and pricing applied throughout.

<!--FIGURE:levels-step-->

With the same 8% trigger, stepping down has the higher median score at {{step_n_better}} of the {{step_n}} strikes, and the smaller bad drawdown at all of them. Its best strike is {{step8_best}}×, at {{step8_best_score}}. The cost of remaining hedged is modest there, at {{step8_cost}} points a year against {{sell8_spy_cost}} for selling every put. Stepping down at 5% scores higher at only {{step5_n_better}} strikes, although it also reduces the bad drawdown at every strike.

Far below the market the advantage disappears, as a replacement put at a still lower strike is worth little. This comparison was made after the rule followed in the main report had been chosen, and is therefore a candidate for the next stage rather than a change to it. [Appendix D](../../docs/put-hedging-v2/index.html) follows both rules trade by trade.

### The chosen hedge reduces drawdown in most years, yet its long-run lead rests on a few days

The [main report](../../docs/put-hedging/index.html) follows the 0.90× strike with an 8% trigger through four periods, starting the hedge on the first day of each. The crisis and calm periods are two of the six named windows, and the mixed period runs from June 2020 to June 2021. The latest period runs to {{last_day}}, beyond the last day used in scoring.

**The score is earned through drawdown rather than return.** Across the {{grid_n}} one-year windows, the hedge scored above SPY in {{grid_wins}} and had the smaller drawdown in {{grid_dd_smaller}}, yet returned more in only {{grid_ret_higher}}.

**The long-run lead depends on a few days.** The figure below takes one hedge held from 2006 to {{last_day}}, and removes the days on which it gained most relative to SPY. Without the best three ({{best_days}}), the hedge finishes behind SPY. Each fell in a volatility spike, when the modelled price of an out-of-the-money put is least reliable ([Appendix A](../../docs/probing/index.html#modelled-puts-gain-more-than-listed-puts-in-a-volatility-spike)).

<!--FIGURE:levels-days-->

**The outcome is sensitive to the strike and to the trigger.** Below, I start the hedge on 2 January 2026 and vary the trigger, then the strike. Neighbouring choices returned between {{y26_90_12_ret}} and {{y26_90_10_ret}}, against {{latest_spy_ret}} for SPY, depending on whether and on which day the put was sold.

<!--FIGURE:levels-2026-triggers-->

**A put bought at high volatility gains less.** I follow every 0.90× put in the blind roll that was held through a fall in SPY of more than 5%, and compare the highest value each reached with its implied volatility at purchase. This isolates the effect of the purchase date from the rule for selling. Across the {{entry_n}} puts, the rank correlation between the two is {{entry_corr}}.

{{entry_table}}

**The unseen period is short.** From 18 September to {{last_day}}, SPY returned {{unseen_spy}} and the hedge started in January {{unseen_ret}}. This is one sell-off, and is too little evidence to confirm the choice.

### Additional analysis is needed to validate the strategy's out-of-sample performance and the robustness of its optimal parameters

**Established.** A put hedge that pays for itself by selling SPY reduced the maximum drawdown in {{grid_dd_smaller}} of {{grid_n}} one-year windows, at a median cost of {{sell8_spy_cost}} points of return. Selling early is not optional for strikes far below the market, as held blindly they are worse than no hedge. Near the market it mainly lowers the annual cost. For the same premium, strikes between 0.80× and 0.85× save the most at the low of a crisis, and cost more in ordinary years. Configurations that rank well in drawdown windows also tend to rank well in the others. Triggers between 8% and 13% have similar scores at the strike followed, and 8% has the lowest annual cost among them.

**Not established.** Nothing here is out-of-sample. Every threshold was read on the same windows it was scored on, across {{rank_n}} combinations and 38 matched comparisons, which is more than enough freedom to fit noise. The grid's best cell is not a recommendation and is not described as one.

Four specific limitations, stated plainly:

1. **The windows overlap.** The {{grid_n}} one-year windows amount to about {{grid_effective}} separate years and contain only three crises. History before 2006 is still to be added.
2. **Results depend on where a fall arrives in the roll cycle.** The comparisons in the GFC and in 2026 both turned on roll timing. Laddered expiries would average that timing risk away and are noted for a later plan.
3. **The budget is one choice.** Three quarters of the 0.95× premium spends {{spend_lo}} to {{spend_hi}} of equity a year. [Appendix D](../../docs/put-hedging-v2/index.html#choosing-the-size-of-the-hedge) compares three sizes.
4. **Transaction costs are assumed.** Every put pays 2% on each side of the modelled price. Deep out-of-the-money options trade with wider spreads relative to their price, so a single percentage still flatters them. SPY trades are free, and dividends are excluded.

The outstanding question is whether any of this survives contact with data it was not fitted on. Answering it requires a procedure that re-selects parameters on each training split and scores them on held-out blocks, measuring the *procedure* rather than any fixed parameter set. The next piece of work is to settle whether the puts should be sold outright or [replaced at a lower strike](#re-hedging-at-a-lower-strike-could-improve-on-selling-every-put), so that a single rule can then be tested in this way. Until that is done, nothing on this page should be deployed.

## Alternative strategies may yield contrasting outcomes

### A fixed share of portfolio value as an alternative budget

The main analysis fixes spend *per unit of SPY*, matched to one 0.95× put at each roll or reopen. A holder is more likely to state the allocation as a share of the portfolio: "I will spend 5% a year on insurance". I therefore run that rule at 0.90× with the same {{c_trigger}} trigger and guard, outside the grid.

The 5% is a **hard annual allowance, not a forecast**. At the first purchase of each 252-day budget year, the allowance is set to 5% of portfolio value on that day. Every purchase in that year, whether a scheduled roll or a reopen after a monetisation, spends the allowance remaining divided by the number of scheduled rolls still expected before the year ends, the current one included. A year with four quarterly rolls therefore spends a quarter at each. A reopen in the middle of a quarter spends a share of what is *left*, never fresh money, so the year's total cannot exceed 5%. Monetisation proceeds return to the portfolio, not to the allowance.

Run once over the full history, across {{ref_n}} calendar years, the median spend was {{ref_median}} a year. Single calendar years range from {{ref_lo}} to {{ref_hi}} only because they straddle two budget years.

Below, I start it afresh in each named window. It performs much like the budget-matched 0.90× hedge in most of them, as the two spend similar amounts.

<!--FIGURE:levels-reference-->

The figure below compares the two through the GFC.

# Reproducing this analysis

```bash
python -m pipelines.option_grid_sweep                 # the standing runs, then the page
python -m pipelines.option_grid_extension             # the 2026 runs
python -m pipelines.option_grid_sweep --publish-only  # the page only, from the saved runs
```

The first run fills the one-year windows, which takes about half an hour on four cores. They are saved, so a later build of the page takes about two minutes.
