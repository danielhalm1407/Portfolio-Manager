# Making the put hedge affordable: size, gradual selling and reinvestment

## Abstract

Can the put hedge on SPY be made cheap enough to hold, without losing the protection it is bought for? I find that a hedge at three quarters of the original size stays within both cost limits, and that how it is sold decides what protection remains. Stepping down to cheaper puts as SPY falls gives the smallest drawdowns in the worst periods, yet it ends behind SPY over twenty years. Selling only after an 8% fall and buying SPY with the proceeds gives the highest long-run return, yet a deeper fall in a long crisis.

The results cover 237 one-year periods between 2006 and 2026, one starting each month, alongside the 2007 to 2009 crisis, 2026 to date and the full history. They extend the [main report](../../docs/put-hedging/index.html), whose strategy is referred to here as V1.

<div class="callout">

**In-sample.** Put prices are modelled, with a 2% spread on every purchase and early sale, and SPY is sold whenever cash cannot cover a premium. These costs make V1 look worse here than in the main report. No result has been tested out of sample.

</div>

## A hedge at three quarters of the size stays within both cost limits

V1 spends the price of one 0.95× put at each purchase, with no yearly limit. I set two limits on what the hedge may cost: 2 percentage points of return a year in the median period, and 5 points in a period where no put is sold early. The table below changes only the size of V1. Bad drawdown is the level exceeded in one period in ten, against {{spy_bad}} for SPY.

{{size_table}}

At three quarters of the size the hedge meets both limits. A cap of 5% of the portfolio a year costs a similar amount in the median period, yet exceeds the limit when no put is sold, as it always spends its allowance.

The size also interacts with how the hedge is sold, so I compare five selling rules:

- **V1, proceeds in cash.** Sell every put once SPY closes 8% below its peak, and keep the money in cash.
- **Sell all at 8%, into SPY.** The same sale, with all proceeds buying SPY that day.
- **Sell all at 5%, into SPY.** The same, after a 5% fall.
- **Sell in thirds, into SPY.** Sell a third of the puts at each further 5% fall.
- **Step down, into SPY.** At each further 5% fall, sell the puts and buy the same number at a lower strike with the same expiry. The new puts are always cheaper, and the difference buys SPY. For instance, with SPY at 100 the hedge holds puts with a strike of 90. Once SPY closes at 95, it sells them and buys puts with a strike of 85.5, so the portfolio stays hedged at a lower level and holds more SPY.

Every rule is checked on each trading day, and sells only if the put is worth at least what it cost.

Below, each rule is shown at three sizes, and a larger marker is a larger hedge.

## Stepping down to cheaper puts protects best against the worst falls

The remaining sections hold the size at three quarters and compare the five selling rules.

{{rule_table}}

Stepping down has the lowest bad drawdown because it still holds puts as a fall continues, where the other rules have sold some or all of theirs. The advantage is concentrated, however. Against V1, it reduced the drawdown by more than one point in {{down_better}} of the 237 periods and increased it by more than one point in {{down_worse}}. The periods where it saved more than five points began in {{down_big_years}}, with the number of periods in brackets, so they contain chiefly the crashes of 2008 and 2020.

In the figure below, each point is one hedge held for a year, placed at the month it began.

## Buying SPY on the way down gave back protection through the 2007 to 2009 crisis

Below, I follow three of the rules through the crisis, and the other two can be added from the legend. The panels show the value of each portfolio, the value of its puts relative to their cost, implied volatility, and the units of SPY held. Every trade is marked in each panel, with the fall in SPY that triggered it and the position left afterwards.

Selling at 8% and buying SPY ended the crisis with {{all8_units}} units of SPY for each one held at the start, against {{v1_units}} for V1. As SPY continued to fall, so did the units it had just bought, and the maximum drawdown reached {{all8_crisis_dd}} against {{v1_crisis_dd}} for V1. Stepping down bought most of its additional SPY from October 2008, nearer the low, and its drawdown was {{down_crisis_dd}}. SPY itself fell {{spy_crisis_dd}}.

## SPY bought near the low closed the gap with V1 by the end of 2010

### Stepping down trailed V1 to March 2009 and drew level by December 2010

A comparison that stops in March 2009 records the cost of buying SPY in a falling market and none of the benefit. I therefore follow the same hedges to the end of 2010, and split each return into the part earned by SPY and the part earned by the puts, after premiums and trading costs.

{{attribution_table}}

The table is in points of starting value. The SPY held from the first day is left out, as it is the same for every rule: a loss of {{held_attr}} points to March 2009 and of {{held_rec}} to December 2010.

To March 2009, stepping down trailed V1 because its puts earned less, at {{down_attr_options}} points against {{v1_attr_options}}. By December 2010 the two had finished level, at {{down_rec_total}} and {{v1_rec_total}}. The puts of both rules had lost value as the market recovered, yet the SPY that stepping down had bought near the low had added {{down_rec_traded_units}} points, against {{v1_rec_traded_units}} for V1. Selling in thirds followed the same path.

Selling everything at 8% and buying SPY did not benefit in the same way. It bought most of its SPY by September 2008, before the steepest part of the fall, and those purchases were still {{all8_rec_traded_units}} points at the end of 2010. In this crisis, the timing of the purchases therefore mattered more than their size.

### Value and return attribution of each rule, October 2007 to December 2010

Below, I compare V1 with stepping down, and the other three rules can be added from the legend. The upper panel shows the value of each portfolio, and the lower panel where its return came from. Each rule keeps one colour. The stronger shade is the return from SPY, and the lighter shade the return from the puts. Solid areas have been realised by a sale or an expiry, whereas hatched areas remain unrealised on positions still held. The solid line is the realised total, and the dashed line adds the unrealised part. Stepping down is shown with its areas, and V1 with its two lines, as overlapping areas are difficult to compare.

Each rule shown has its own section in the legend, where any of these parts can be switched on or off. [Appendix D.1](../../docs/put-hedging-v2-appendix/index.html) shows each rule in its own panel, with every trade it made.

### Effective cost basis of each rule, October 2007 to December 2010

Selling the puts should also lower what each unit of SPY has effectively cost. I define the effective cost basis as the starting capital, less any cash in hand, divided by the units of SPY held. It is the price at which SPY returns the portfolio to its starting value, with any open puts counted as worthless. Premiums raise it, and the proceeds of the puts lower it, whether they buy SPY or stay in cash.

The two rules lower it in different ways. V1 holds {{v1_units07}} units of SPY throughout, so it never buys at a lower price. Each sale of its puts instead returns cash, which leaves less of the starting capital at risk in the same number of units. Its realised profits therefore reduce the effective cost of SPY, although the average price paid for the units does not change. Stepping down keeps no cash, and lowers its basis by spreading the same capital over more units.

{{basis_table}}

Stepping down lowered its effective cost basis from {{v1_basis07_start}} to {{down_basis07_min}} at its lowest, by holding up to {{down_units07_max}} units of SPY. V1 reached a similar level by keeping the cash. Both had risen again by December 2010, as each new put was paid for by selling SPY or from that cash.

Below, V1 is compared with stepping down, and the other rules can be added from the legend. The Quant Guild rule is explained [below](#in-2022-a-classroom-version-of-the-hedge-did-better-because-its-puts-were-almost-free).

## From the low, every rule gained less than SPY, and buying SPY recovered faster than holding cash

The period above mixes the fall with the recovery. Here, I follow the same hedges from the low of SPY on {{low_day}}, without restarting them, and count every return from that day. The last two columns measure the loss since October 2007.

{{recovery_table}}

SPY gained {{spy_low_gain}} from its low to the end of 2010, more than any of the five rules, as each kept paying for new puts that a rising market made worthless. The rules had fallen less, however, so by mid-September 2009 four of the five had recovered half of their loss, two months before SPY.

V1 gained the least, at {{v1_low_gain}}, as its cash earned nothing while SPY rose. Stepping down gained {{down_low_gain}}. It held the most SPY of the five at the low, yet it was also the only one still holding puts, and lost most on them in the recovery. Selling in thirds gained the most, at {{thirds_low_gain}}, after a deeper fall. These differences largely offset the size of each loss, which is why V1, stepping down and selling in thirds finished level.

The Quant Guild rule holds the most SPY and never pays for another put, so from the low it follows SPY closely, less a small amount of cash.

### Value and return attribution from the low, March 2009 to December 2010

Below, V1 is compared with stepping down from the low onwards, with the shading and lines used above.

### Effective cost basis from the low, March 2009 to December 2010

The figure below follows the effective cost basis, the units of SPY and the value of each portfolio over the same months.

## In 2022, a classroom version of the hedge did better because its puts were almost free

A lecture from [Quant Guild](https://youtu.be/sgbEkAYAdwk) buys one put on SPY in January 2022, at the peak before a fall of {{spy_fall_2022}}. Each time the put reaches a new high, the increase is taken as cash and buys more SPY. I reproduce its trades exactly and start V1 and the stepped rule on the same day.

The loss on the put is limited to its premium of 2.5%, however far SPY rises, whereas its gains are not capped. The first 2.5% of gains repays the premium, and only the gains beyond it buy SPY. The lecture leaves that first 2.5% out of the value of its portfolio, although the premium had already been paid. I keep it as cash, which raises the return from {{guild_own_ret}} to {{guild_y2022_ret}} and lowers the effective cost basis from {{guild_own_basis}} to {{guild_basis22_end}}. The units of SPY are the same.

{{basis_table_2022}}

The classroom rule returned {{guild_y2022_ret}} to {{last_day}}, against {{v1_y2022_ret}} for V1, {{down_y2022_ret}} for stepping down and {{spy_y2022_ret}} for SPY. Its cost basis fell to {{guild_basis22_low}} by {{low_day_2022}} and stayed there. Three differences explain the gap:

- **The put is too cheap.** The lecture pays 2.5% of the capital to protect every unit of SPY at the current price, with no expiry. At the prices used here, one year of the same protection costs {{guild_put_price}}.
- **The protection renews itself for nothing.** Taking each gain as cash while keeping the protection amounts to swapping the put for one at a lower strike, free of charge. Stepping down makes the same swap, yet pays for the lower strike.
- **It never buys another put.** The lecture's rule stops after 2022, whereas the other rules keep paying to stay hedged. From 2023, the puts cost stepping down a net {{down_putcash_since_abs}} points of starting value, and earned V1 {{v1_putcash_since_abs}}.

With the same rule at modelled prices, using a put of one year, the return falls to {{guildp_y2022_ret}} and the cost basis only to {{guildp_basis22_low}}. Most of its advantage therefore comes from the price of the put rather than from the selling rule.

Stepping down was the weakest rule in this period. Its cost basis fell to {{down_basis22_min}} during 2022, yet had risen to {{down_basis22_end}} by {{last_day}}, above the price first paid. It sold more SPY to fund new puts than the proceeds of the puts bought back, and ended with {{down_units22_end}} units. A steady decline in the cost basis therefore requires puts that earn more than they cost, and not only regular sales.

Selling everything at 8% and buying SPY came closest to the classroom rule, at {{all8_y2022_ret}}, with the full cost of its puts included. It finished with {{all8_units22_end}} units at a cost basis of {{all8_basis22_end}}. V1 reached {{v1_basis22_end}} without adding a unit, as its gains stayed in cash and left less capital at risk.

### Value and return attribution from January 2022

The realised return on the classroom put starts at a loss of 2.5 points, because the put is valued as if it were exercised that day and its premium is therefore lost at once. Each new low in SPY then adds to it, and it turned positive on 13 January 2022, when the premium had been repaid. At modelled prices the realised return is positive from the first swap. That put can be sold for more than its cost, as it still has time left and implied volatility had risen, although the put bought in its place is also expensive.

The modelled version trades on the same signal. When SPY closes at a new low, it sells its put and buys the same number at that day's price, with the same expiry in January 2023. The new put has a lower strike and costs less, and the difference buys SPY. A swap is skipped where a 2% spread on each side would cost more than it releases. The signal is therefore a new low in SPY and not a new high in the price of the put. For this reason a swap can release cash and still realise a small loss, as on 13 January 2022, when the put had gained about 3% in value and the two spreads took more than that.

Below, V1 and stepping down are compared with the classroom rule. The lower panel shows how much of each return came from SPY and from the puts, with the shading used above.

### Effective cost basis from January 2022

Below, I show the effective cost basis of the same three rules against the price of SPY, followed by the units held and the value of each portfolio. The classroom rule at modelled prices, and the other selling rules, can be added from the legend. Every trade is listed in [Appendix D.1](../../docs/put-hedging-v2-appendix/index.html).

## Selling on a 5% fall ends behind SPY over twenty years

The figure below divides the value of each hedged portfolio by that of SPY. A rising line gains on SPY, and a falling line is the cost of premiums in a calm market.

The gap between the rules comes largely from how much of the premium each sale wins back. The table covers the full history, and includes puts settled at expiry.

{{why_table}}

Waiting for 8% allows a put to reach a median of {{all8_mult}} times its cost before it is sold. The rules that sell after a 5% fall do so at a median of {{down_mult}} to {{thirds_mult}} times cost, and recover less than they spend. The 8% rules recover more than they spend, and reinvesting that gain in SPY raises the return from {{v1_full_ret}} to {{all8_full_ret}}, against {{spy_full_ret}} for SPY.

This is one path with a small number of large sales, so the ranking could change with a different start date.

## In 2026, selling everything at once did better than selling in steps

Below, the same three rules are followed through 2026 to {{last_day}}. SPY returned {{spy_latest_ret}}. Selling at 8% and buying SPY returned {{all8_latest_ret}}, and V1 {{v1_latest_ret}}, whereas stepping down returned {{down_latest_ret}}. All three had a smaller drawdown than SPY, at between {{all8_latest_dd}} and {{down_latest_dd}} against {{spy_latest_dd}}.

## The comparison rests on few crises and leaves two questions open

- **Few independent periods.** The one-year periods overlap, and the worst drawdowns come from two or three crashes.
- **The no-sale cost covers different periods.** The 8% rules went a full year without a sale in {{v1_n_no_sale}} periods, and the 5% rules in {{down_n_no_sale}}, so those two costs are not directly comparable.
- **Two changes are mixed together.** The step rules buy a full hedge again at each quarterly replacement, whatever its price, whereas V1 waits after a sale for volatility to fall. Part of the difference could come from that, rather than from selling in steps.
- **The 2022 comparison starts at a peak.** The lecture's start date favours any hedge, and the result covers one fall and one recovery.
- **The trigger and the method of selling are not separated.** The step rules were only tested at 5%. Whether stepping down from an 8% fall could keep the protection and win back more premium remains to be tested, as does holding a cash reserve of 3% before buying SPY.
