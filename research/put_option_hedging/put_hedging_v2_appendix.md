# Return attribution and trades of each selling rule

This page gives the detail behind the [comparison of selling rules and holding each put to expiry](../../docs/put-hedging-v2/index.html), from October 2007 to December 2010 and from January 2022. The results are in-sample. The selling rules use three quarters of the original premium budget. The two Quant Guild examples instead cover every initial unit of SPY. Modelled prices include a cost of 2% on each purchase and early sale.

## Return attribution rule by rule

Below, each rule has its own panel on one shared scale, in points of starting value. The stronger shade is the return from SPY, and the lighter shade the return from the puts. Solid areas have been realised by a sale or an expiry, whereas hatched areas remain unrealised.

The SPY held from the first day is the largest part of every panel and the same under each rule. Switching off the two SPY rows of a rule in the legend leaves its puts, where the rules differ most.

## Every trade made from October 2007 to December 2010

The fall in SPY which triggered a sale is measured from the last purchase or partial sale. The next column measures the fall from the highest close since the start of the period. The put columns give the number of puts, the strike and the price per put.

Realised profit compares the proceeds with the original cost of the puts sold. Net put cash deducts the premium on any replacement instead. Both amounts are in dollars per unit of SPY held at the outset.

### Blind roll

<details>
<summary>Show every trade</summary>

{{blind_blotter}}

</details>

### Sell all at 8%, into cash

<details>
<summary>Show every trade</summary>

{{v1_blotter}}

</details>

### Sell all at 5%, into SPY

<details>
<summary>Show every trade</summary>

{{all5_blotter}}

</details>

### Sell all at 8%, into SPY

<details>
<summary>Show every trade</summary>

{{all8_blotter}}

</details>

### Sell in thirds, into SPY

<details>
<summary>Show every trade</summary>

{{thirds_blotter}}

</details>

### Step down at 5%, into SPY

<details>
<summary>Show every trade</summary>

{{down_blotter}}

</details>

### Step down at 8%, into SPY

<details>
<summary>Show every trade</summary>

{{down8_blotter}}

</details>

## Every trade made from January 2022

Both Quant Guild examples sell all the puts and immediately buy the same number at a lower strike. They keep the SPY already held. Cash held is the balance after the trade. Reinvested is the amount spent on additional SPY that day.

### Blind roll, from January 2022

<details>
<summary>Show every trade</summary>

{{blind_blotter22}}

</details>

### Sell all at 8%, into cash, from January 2022

<details>
<summary>Show every trade</summary>

{{v1_blotter22}}

</details>

### Sell all at 5%, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{all5_blotter22}}

</details>

### Sell all at 8%, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{all8_blotter22}}

</details>

### Sell in thirds, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{thirds_blotter22}}

</details>

### Step down at 5%, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{down_blotter22}}

</details>

### Step down at 8%, into SPY, from January 2022

<details>
<summary>Show every trade</summary>

{{down8_blotter22}}

</details>

### Quant Guild rule, from January 2022

Each new closing low since 3 January triggers a sale. On 4 January SPY closed at $477.55, down $0.16 from the initial strike of $477.71. The classroom formula paid $0.16 per put and reset the strike to $477.55 for free. The next sale required a close below $477.55. These puts have no expiry.

The first $11.94 of proceeds stays in cash to cover the initial premium of 2.5% of capital. On 13 January the sale brought in $0.96. The remaining $0.05 needed to cover the premium stayed in cash and $0.91 bought SPY. All subsequent proceeds bought SPY.

<details>
<summary>Show every trade</summary>

{{guild_blotter22}}

</details>

### Quant Guild rule, puts at modelled prices, from January 2022

A close below the last strike prompts a price check. On 4 January the bid for the old put fell short of the ask for its replacement, so the strike stayed at $477.71. The first exchange took place on 5 January. Each exchange keeps the original expiry and invests the full difference between bid and ask in SPY.

On 13 January the old put sold for $34.66 per put, less than the $34.97 paid for it. The replacement cost $34.46. Across the 0.940 puts held, the trade realised a loss of $0.29 but released $0.19 to buy SPY. The last put expired worthless on 4 January 2023 and was never renewed.

<details>
<summary>Show every trade</summary>

{{guildp_blotter22}}

</details>
