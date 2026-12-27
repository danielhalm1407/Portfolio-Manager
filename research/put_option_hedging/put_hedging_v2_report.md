# Making the put hedge affordable: size, gradual selling and reinvestment

## Abstract

Can the proceeds of a put hedge be reinvested in SPY without giving up much of the protection against a further fall? I find that selling the put after a 5% decline and buying another at a lower strike reduced the drawdown exceeded in one period in ten from {{spy_bad}} to {{down_bad}}%. At three quarters of the original premium budget, the median cost was {{down_cost}} percentage points of return a year.

The results cover 237 one-year periods between 2006 and 2026, one starting each month, alongside the 2007 to 2009 crisis, 2026 to date and the full history. They extend the [main report](../../docs/put-hedging/index.html), which sells all the puts after an 8% fall and reinvests the proceeds in SPY.

<div class="callout">

**In-sample.** The puts are bought at 2% above their modelled value and sold before expiry at 2% below it. At expiry they settle at their intrinsic value. Cash is used first to pay for the hedge, with any shortfall met by selling SPY. SPY trades carry no cost, dividends are excluded and cash earns no interest.

</div>

## Comparing the selling rules

The cost of a hedge depends on when the put is sold and how the proceeds are used. Below, I compare six selling rules with a hedge held to expiry, each at three quarters of the original premium budget. The [following section](#choosing-the-size-of-the-hedge) explains that choice of size.

- **Blind roll.** Hold each put to expiry and replace it every 63 trading days, retaining any surplus in cash.
- **Sell all at 8%, into cash.** Sell the puts once SPY closes 8% below its price when the puts were purchased. Keep the proceeds in cash.
- **Sell all at 5%, into SPY.** Sell the puts after a 5% fall and reinvest the proceeds in SPY.
- **Sell all at 8%, into SPY.** Reinvest the proceeds of the 8% sale in SPY on the day of the sale.
- **Sell in thirds, into SPY.** Sell a third of the puts at each further 5% fall.
- **Step down at 5%, into SPY.** Sell all the puts and buy the same number at 90% of the new SPY price, retaining the expiry. For instance, a fall in SPY from 100 to 95 reduces the strike from 90 to 85.5. The difference between the sale proceeds and the replacement premium buys SPY.
- **Step down at 8%, into SPY.** Make the same exchange after an 8% fall.

Each new purchase fixes the SPY price from which the next fall is measured. When a third is sold, the next third requires a further 5% fall from the price on that sale. An early sale requires the proceeds to cover the original purchase cost after trading costs. A step down must also release cash.

Once all puts have been sold without replacement, the portfolio remains unhedged until implied volatility falls to 18% or 126 trading days have elapsed. Where puts remain, they are replaced at expiry irrespective of implied volatility. The main report and [Appendix C](../../docs/optimisation/index.html) use the same funding, pricing and size, so their results for selling all the puts at 8% match those below.

### On score, drawdown and equity, the selling rules differ most in the worst years

The aim is a balance between a smaller drawdown and a higher ending value, which the score combines in one number. Below, I place the strategies side by side and show the score first, then maximum drawdown, then ending equity. In the lower two panels, a line across the panel marks SPY's own result for each set of marks shown, so a mark above its line did better than SPY.

<!--FIGURE:measures-->

The circles are medians. The short lines show the worst 10% over all windows, the level that one window in ten falls beyond. The worst 20%, the best 10% and the single best and worst windows can be added from the legend, where each type of window has its own choice. Every level is found separately in each panel, so the worst drawdown and the lowest ending equity of a strategy can come from different years. A drawdown window includes a fall of at least 10% from a previous closing high within the year.

- **In the median period the strategies are close.** Their median drawdowns lie between {{lv_dd_lo}} and {{lv_dd_hi}}, against {{lv_spy_dd_median}} for SPY, and their median ending values between {{lv_eq_lo}} and {{lv_eq_hi}}, against {{lv_spy_equity_median}}. Stepping down at 8% has the highest median score, at {{lv_down8_score_median}}.
- **In drawdown windows, selling early also finishes ahead of SPY.** The median ending value of the six rules that sell early lies between {{lv_eq_falls_lo}} and {{lv_eq_falls_hi}}, against {{lv_spy_equity_falls}} for SPY. The blind roll finishes below it, at {{lv_blind_eq_falls}}.
- **In the worst 10% of cases, every rule has a smaller drawdown and a higher ending value than SPY.** One window in ten had a drawdown beyond {{lv_dd10_lo}} to {{lv_dd10_hi}}, depending on the rule, against {{lv_spy_dd_worst10}} for SPY. One in ten ended below {{lv_eq10_lo}} to {{lv_eq10_hi}} per $100, against {{lv_spy_equity_worst10}}. The score instead compares each window with SPY over that same window, and one in ten scored below {{lv_score10_lo}} to {{lv_score10_hi}}, as the hedge then cost more than it saved.
- **The single worst window separates them further.** The three strategies that keep a put throughout, namely the blind roll and the two that step down, had a worst drawdown of {{lv_keep_dd_lo}} to {{lv_keep_dd_hi}}. For the four that sell puts without fully replacing them it was {{lv_sell_dd_lo}} to {{lv_sell_dd_hi}}, close to the {{lv_spy_dd_worst}} of SPY.
- **The lowest ending equity follows the same order.** It was {{lv_keep_eq_lo}} to {{lv_keep_eq_hi}} per $100 for the first group, {{lv_sell_eq_lo}} to {{lv_sell_eq_hi}} for the second and {{lv_spy_equity_worst}} for SPY.

The worst periods all include the 2007 to 2009 crisis, so this difference rests on a single event.

## Choosing the size of the hedge

The original hedge allocates the premium of one 0.95× put per unit of SPY at each purchase. A 0.90× put costs less, so the same budget buys more puts. I compare the median shortfall in return relative to SPY with two limits, 2 percentage points across all one-year periods and 5 points across those without an early sale. Bad drawdown is the maximum drawdown exceeded in one period in ten.

{{size_table}}

At half the original size, the cash rule met both limits. At three quarters of the size its median cost rose to 2.04 percentage points. A yearly allowance of 5% of portfolio value limited expenditure, yet the median shortfall in periods without an early sale exceeded 5 points.

Below, each selling rule is shown at three sizes, and a larger marker is a larger hedge.

## Stepping down to a lower strike keeps the portfolio hedged and can reduce the worst drawdowns

The remaining comparisons hold the premium budget at three quarters of its original size. Of particular interest is whether buying SPY as it falls leaves the portfolio more exposed to a further decline.

<!--FIGURE:levels-rules-->

Holding each put to expiry gave the lowest bad drawdown, at {{blind_bad}}%, yet cost {{blind_cost}} points in the median period. Stepping down after an 8% fall reduced that cost to {{down8_cost}} points, still above the limit of 2 points. Stepping down at 5% met both limits. Relative to the cash rule it reduced maximum drawdown by more than one point in {{down_better}} of the 237 periods and increased it by more than one point in {{down_worse}}.

[Appendix D.2](../../docs/put-hedging-v2-steps/index.html) extends stepping down to every trigger from 4% to 15% and every strike from 0.70× to 1.00×.

In the figure below, each point is one hedge held for a year, placed at the month it began.

### Ending equity and drawdown depend on the market environment

Below, I compare the value of $100 invested at the beginning of each one-year period with the maximum drawdown over that period. A point further to the left indicates a smaller loss from peak to trough. A higher point indicates greater wealth at the end of the year. The figure opens on the medians for all windows and for drawdown windows. The worst and best years and the calm windows can be added from the legend.

The intermediate circles give the median of each measure separately. The largest and smallest circles show the worst and best years respectively, ranked by final wealth relative to SPY divided by maximum drawdown relative to SPY. Both coordinates of each extreme therefore refer to the same year. In the relative view, a point above 1 and to the left of 1 indicates that the hedge finished ahead of SPY with a smaller drawdown.

I start a fresh portfolio on the first trading day of each month and value it at the close of the 252nd trading session. A drawdown period includes a fall of at least 10% from a previous closing high within that year. The 90th percentile used for a bad drawdown elsewhere on this page plays no part in this classification.

SPY finished above its starting value in 93 of the 142 drawdown periods. Its median ending value was $106.09. The year from 2 January to 31 December 2008 was much worse. SPY finished at $62.29 and the seven hedges finished between $65.88 and $72.69 per $100 invested.

In the eight calm periods SPY ended higher and fell less than 5% from its peak. All seven hedges bought the same puts on the same dates and held them to expiry, so the cost of time decay was common to all seven. Their median ending value was $115.19 against $118.13 for SPY. The remaining 87 periods are mixed and enter the comparison across all 237 windows.

## Reinvesting in SPY during the Great Financial Crisis increased exposure at a lower cost basis as the market was falling

Below, I compare the two step sizes with holding the put to expiry. A lower strike leaves a greater part of the next fall in SPY unprotected. Furthermore, reinvesting the difference in premiums increases the number of units exposed to that fall.

The portfolio that sold all its puts at 8% and reinvested the proceeds fell {{all8_crisis_dd}}, against {{v1_crisis_dd}} where the proceeds remained in cash. Stepping down at 5% and 8% limited the drawdowns to {{down_crisis_dd}} and {{down8_crisis_dd}} respectively. SPY fell {{spy_crisis_dd}}.

The blind roll uses the same orange as the cash rule at lower opacity. Each marker gives the fall since the trade that set the current reference and the fall from the highest SPY close since the start of the period. The multiple compares the amount obtainable on sale with the premium paid. A point is 1% of the initial portfolio value.

## Holding puts to expiry reduced daily fluctuations, but much of the gain was lost once SPY recovered

Between the end of August and 20 November 2008, the standard deviation of daily portfolio returns was 1.36% for the blind roll, against 3.19% for the 5% step. Each step in this interval realised a gain, yet also lowered the strike at which the put would offset further losses.

<!--FIGURE:levels-crisis-sales-->

The figure follows the positions held at the close on 29 August. Returns are in points of the October 2007 portfolio value. Total return on the puts includes the change in unrealised gains over the period.

For instance, on 20 November the 5% rule bought a replacement put at a strike of $67.91 when implied volatility was 76%. The put expired worthless on 2 January 2009. The premium absorbed 2.88 of the 8.95 points realised since August, leaving 6.08 points after rounding. Selling all the puts at 8% and reinvesting the proceeds realised 4.93 points over the same period.

### SPY purchased at a lower price during the decline contributed to the recovery through December 2010

A comparison that stops in March 2009 records the cost of buying SPY in a falling market and none of the benefit. I therefore follow the same hedges to the end of 2010, and split each return into the part earned by SPY and the part earned by the puts, after premiums and trading costs.

<!--FIGURE:levels-attribution-->

The figure is in points of starting value. The SPY held from the first day is left out, as it is the same for every rule: a loss of {{held_attr}} points to March 2009 and of {{held_rec}} to December 2010.

To March 2009 the puts contributed {{down_attr_options}} points under the 5% step and {{v1_attr_options}} under the cash rule. By December 2010 the SPY bought and sold under the 5% step had contributed {{down_rec_traded_units}} points, against {{v1_rec_traded_units}} under the cash rule.

The timing of the purchases also mattered. Selling everything at 8% and buying SPY increased exposure ahead of the steepest part of the decline. By the end of 2010 those trades had contributed {{all8_rec_traded_units}} points.

### Value and return attribution of each rule, October 2007 to December 2010

Below, I compare the cash rule with stepping down at 5%, and the other rules can be added from the legend. The upper panel shows the value of each portfolio, and the lower panel where its return came from. Each rule keeps one colour. The stronger shade is the return from SPY, and the lighter shade the return from the puts. Solid areas have been realised by a sale or an expiry, whereas hatched areas remain unrealised on positions still held. The solid line is the realised total, and the dashed line adds the unrealised part. Stepping down is shown with its areas, and the cash rule with its two lines, as overlapping areas are difficult to compare.

Each rule shown has its own section in the legend, where any of these parts can be switched on or off. [Appendix D.1](../../docs/put-hedging-v2-appendix/index.html) shows each rule in its own panel, with every trade it made.

### Effective cost basis of each rule, October 2007 to December 2010

Selling the puts should also lower what each unit of SPY has effectively cost. I define the effective cost basis as the starting capital, less any cash in hand, divided by the units of SPY held. It is the price at which SPY returns the portfolio to its starting value, with any open puts counted as worthless. Premiums raise it, and the proceeds of the puts lower it, whether they buy SPY or stay in cash.

The cash rule uses cash received on earlier sales to fund subsequent purchases. Stepping down reinvests the proceeds immediately. A renewal which costs more than the expiring puts pay therefore requires a sale of SPY.

<!--FIGURE:levels-basis-->

Stepping down at 5% lowered the effective cost basis from {{v1_basis07_start}} to {{down_basis07_min}} as the number of SPY units rose to {{down_units07_max}}. During the recovery, the cost of renewing the puts exceeded the proceeds of subsequent sales. The number of units consequently fell and the effective cost basis rose.

Below, the cash rule is compared with stepping down at 5%, and the other rules can be added from the legend. The Quant Guild rule is explained [below](#in-2022-a-classroom-version-of-the-hedge-did-better-because-its-puts-were-almost-free).

## Continuing to buy puts to renew protection after March 2009 slowed the recovery

The period above mixes the fall with the recovery. Here, I follow the same hedges from the low of SPY on {{low_day}}, without restarting them, and count every return from that day. The share of the loss recovered and the number of trading days until half of it was recovered both refer to the loss since October 2007. The Quant Guild rule can be added from the legend.

<!--FIGURE:levels-recovery-->

SPY gained {{spy_low_gain}} from its low to the end of 2010. The cash rule gained {{v1_low_gain}} as the cash received on earlier sales earned no interest.

Stepping down at 5% gained {{down_low_gain}} over the same period. The additional units participated in the recovery, yet the portfolio sold some of them to pay for the next quarter’s protection.

The Quant Guild rule never pays for another put, so from the low it follows SPY closely, less a small amount of cash.

### Value and return attribution from the low, March 2009 to December 2010

Below, the cash rule is compared with stepping down at 5% from the low onwards, with the shading and lines used above.

### Effective cost basis from the low, March 2009 to December 2010

The figure below follows the effective cost basis, the units of SPY and the value of each portfolio over the same months.

## In 2022, a classroom version of the hedge did better because its puts were almost free

A lecture from [Quant Guild](https://youtu.be/sgbEkAYAdwk) buys one put on SPY in January 2022, at the peak before a fall of {{spy_fall_2022}}. Each time SPY closes below its lowest close since purchase, the classroom formula releases the difference between the previous low and the new close for each put held. I record this as a sale of all the puts at their intrinsic value and an immediate purchase of the same number at a strike equal to the new close. The replacement is assumed to cost nothing and has no expiry. The original SPY holding remains in the portfolio.

For instance, on 4 January 2022 SPY fell from $477.71 to $477.55. Even this fall of $0.16 triggered a step. The next sale required a close below $477.55. A rebound followed by a fall to the same price would release nothing. The number of puts remains fixed as further units of SPY are bought.

The loss on the put is limited to its premium of 2.5%, however far SPY rises, whereas its gains are not capped. The first 2.5% of gains repays the premium, and only the gains beyond it buy SPY. The lecture leaves that first 2.5% out of the value of its portfolio, although the premium had already been paid. I keep it as cash, which raises the return from {{guild_own_ret}} to {{guild_y2022_ret}} and lowers the effective cost basis from {{guild_own_basis}} to {{guild_basis22_end}}. The units of SPY are the same.

<!--FIGURE:levels-basis-2022-->

The classroom rule returned {{guild_y2022_ret}} to {{last_day}}, against {{v1_y2022_ret}} for the cash rule, {{down_y2022_ret}} for the 5% step and {{spy_y2022_ret}} for SPY. Its cost basis fell to {{guild_basis22_low}} by {{low_day_2022}} and stayed there. Three differences explain the gap:

- **The put is too cheap.** The lecture pays 2.5% of the capital to protect every unit of SPY at the current price, with no expiry. At the prices used here, one year of the same protection costs {{guild_put_price}}.
- **The protection renews itself for nothing.** Taking each gain as cash while keeping the protection amounts to swapping the put for one at a lower strike, free of charge. Stepping down makes the same swap, yet pays for the lower strike.
- **There is no quarterly renewal.** The last fresh closing low in this sample occurred in 2022. The formula retains protection below that strike without a further premium. From 2023, the puts cost the 5% step a net {{down_putcash_since_abs}} points of starting value, and earned the cash rule {{v1_putcash_since_abs}}.

With the same rule at modelled prices, using a put of one year, the return falls to {{guildp_y2022_ret}} and the cost basis only to {{guildp_basis22_low}}. Most of its advantage therefore comes from the price of the put rather than from the selling rule.

Under the 5% step the effective cost basis fell to {{down_basis22_min}} during 2022, yet had risen to {{down_basis22_end}} by {{last_day}}, above the price first paid. It sold more SPY to fund new puts than the proceeds of the puts bought back, and ended with {{down_units22_end}} units. A steady decline in the cost basis therefore requires puts that earn more than they cost, and not only regular sales.

Selling everything at 8% and buying SPY came closest to the classroom rule, at {{all8_y2022_ret}}, with the full cost of its puts included. It finished with {{all8_units22_end}} units at a cost basis of {{all8_basis22_end}}. The cash rule reached {{v1_basis22_end}} without adding a unit, as its gains stayed in cash and left less capital at risk.

### Value and return attribution from January 2022

The first sale on 4 January realised a loss because the proceeds were less than the premium paid. Further sales brought the cumulative realised return on the classroom puts above zero on 13 January 2022. At modelled prices the realised return is positive from the first swap. That put can be sold for more than its cost, as it still has time left and implied volatility had risen, although the put bought in its place is also expensive.

At modelled prices, a close below the current strike prompts a comparison of the bid for the existing put with the ask for a put struck at the new close. The strike changes only if the bid exceeds the ask. A skipped low therefore leaves the previous strike in place. All the cash released buys SPY immediately. The classroom formula stepped down 34 times, compared with 19 at modelled prices.

On 13 January the modelled put sold for $34.66 per put against a purchase price of $34.97. The replacement cost $34.46. The exchange therefore released cash despite realising a loss. Each replacement retained the original expiry of 4 January 2023, when the last put expired worthless and the portfolio was left unhedged.

Below, the cash rule and the 5% step are compared with the classroom rule. The lower panel shows how much of each return came from SPY and from the puts, with the shading used above.

### Effective cost basis from January 2022

Below, I show the effective cost basis of the same three rules against the price of SPY, followed by the units held and the value of each portfolio. The classroom rule at modelled prices, and the other selling rules, can be added from the legend. Every trade is listed in [Appendix D.1](../../docs/put-hedging-v2-appendix/index.html).

## Stepping down at 5% finished ahead of SPY over twenty years

Below, I divide the value of each hedged portfolio by the value of SPY. A falling line indicates that the portfolio earned less than SPY over that interval.

The figure below compares the proceeds from early sales and settlements with the premiums paid. Where a put is exchanged for one at a lower strike, only the difference in premiums is available to reinvest.

<!--FIGURE:levels-premiums-->

Stepping down at 5% returned {{down_full_ret}} between January 2006 and {{last_day}}, against {{down8_full_ret}} at 8% and {{spy_full_ret}} for SPY. Over the same period, selling all the puts at 8% returned {{all8_full_ret}} when the proceeds bought SPY and {{v1_full_ret}} when they remained in cash.

This is one path with a small number of large sales, so the ranking could change with a different start date.

## In 2026, selling everything at once did better than selling in steps

Below, the same three rules are followed through 2026 to {{last_day}}. SPY returned {{spy_latest_ret}}. Selling at 8% and buying SPY returned {{all8_latest_ret}}, and the cash rule {{v1_latest_ret}}, whereas the 5% step returned {{down_latest_ret}}. All three had a smaller drawdown than SPY, at between {{all8_latest_dd}} and {{down_latest_dd}} against {{spy_latest_dd}}.

## Six one-year periods show when the selling rules diverge

Each figure starts with a new hedge at 75% of the budget. To compare the value of the puts as a multiple of the premium paid, select the rules in the legend and switch off Trade markers beneath each name. The individual trades can also be selected separately for each rule.

### Drawdown, January 2018 to January 2019

SPY fell 20.18% from its high and finished the year down 6.92%. The seven hedges finished between $96.69 and $101.98 per $100 invested.

### Drawdown, January 2020 to December 2020

SPY fell 34.10% from its high but ended the year up 14.50%. The last panel shows how many units each rule held during the recovery.

### Calm, July 2016 to June 2017

The largest fall in SPY was 4.81%. The seven hedges followed the same path and finished at $111.56 against $115.19 for SPY.

### Calm, February 2017 to January 2018

Even the earliest and latest calm periods overlap by five months. SPY fell at most 3.03% in this second period. The hedges finished at $121.61 against $123.85 for SPY.

### Mixed, January 2014 to January 2015

SPY fell 7.70% from its high. The seven rules produced four distinct portfolio paths. A fall from the market high can be larger than the fall since the put was bought.

### Mixed, January 2021 to December 2021

SPY fell 5.42% from its high. No rule sold early and the hedges again followed the same path, ending at $122.69 against $128.79 for SPY.

## The one-year periods overlap and include few independent crises

- **Few independent periods.** The one-year periods overlap, and the worst drawdowns come from two or three crashes.
- **The no-sale cost covers different periods.** The cash rule went a full year without a sale in {{v1_n_no_sale}} periods, and the 5% step in {{down_n_no_sale}}, so those two costs are not directly comparable.
- **The timing of renewal differs.** A step down retains the existing expiry. Selling the final third starts the same wait as selling all the puts at once.
- **The 2022 comparison starts at a peak.** The lecture's start date favours any hedge, and the result covers one fall and one recovery.
- **The comparison is in-sample.** The 75% size and the 8% step were introduced after earlier results had been examined. Whether retaining 3% in cash before reinvesting would reduce the need to sell SPY at renewal remains open.
