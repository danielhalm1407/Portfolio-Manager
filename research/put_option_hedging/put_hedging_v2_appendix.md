# Return attribution and trades of each selling rule

This appendix gives the detail behind the [comparison of the five selling rules](../../docs/put-hedging-v2/index.html), from October 2007 to December 2010 and from January 2022. Every hedge is three quarters of V1's size. The results are in-sample, with modelled put prices and a 2% spread on every purchase and early sale.

## Return attribution rule by rule

Below, each rule has its own panel on one shared scale, in points of starting value. The stronger shade is the return from SPY, and the lighter shade the return from the puts. Solid areas have been realised by a sale or an expiry, whereas hatched areas remain unrealised.

The SPY held from the first day is the largest part of every panel and the same under each rule. Switching SPY off in the legend leaves the puts, where the rules differ most.

## Every trade made from October 2007 to December 2010

Each table lists the fall in SPY and the value of the put on the day of a trade, followed by the puts and SPY held afterwards.

### V1, proceeds in cash

<details>
<summary>Show every trade</summary>

{{v1_blotter}}

</details>

### Step down, into SPY

<details>
<summary>Show every trade</summary>

{{down_blotter}}

</details>

### Sell in thirds, into SPY

<details>
<summary>Show every trade</summary>

{{thirds_blotter}}

</details>

### Sell all at 8%, into SPY

<details>
<summary>Show every trade</summary>

{{all8_blotter}}

</details>

### Sell all at 5%, into SPY

<details>
<summary>Show every trade</summary>

{{all5_blotter}}

</details>

## Every trade made from January 2022

The Quant Guild rule takes a gain by swapping its put for one at that day's price. In the lecture's version the new put costs nothing, so its price is shown as zero. The first 2.5% of gains is also shown as zero, as the lecture sets it aside to repay the premium and never invests it.

### V1, proceeds in cash, from January 2022

<details>
<summary>Show every trade</summary>

{{v1_blotter22}}

</details>

### Step down, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{down_blotter22}}

</details>

### Sell in thirds, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{thirds_blotter22}}

</details>

### Sell all at 8%, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{all8_blotter22}}

</details>

### Sell all at 5%, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{all5_blotter22}}

</details>

### Quant Guild rule, from January 2022

<details>
<summary>Show every trade</summary>

{{guild_blotter22}}

</details>

### Quant Guild rule, puts at modelled prices, from January 2022

<details>
<summary>Show every trade</summary>

{{guildp_blotter22}}

</details>
