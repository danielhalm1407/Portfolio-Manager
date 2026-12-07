# Returns and return attribution

How the console and the studies turn prices, weights and trades into a return, and how that return is split across legs. It names the ways a return can be measured when money moves in and out, works one example through all of them, and shows how each is split across legs. The console's return basis selector came in [10-07](../../../.paul/phases/10-deployment-web-app/10-07-PLAN.md) and was reworked on 7 December 2026: the default is now the return on start value, with the money put in shown as its own band.

---

## 1. What is plotted

A chart never plots prices and fills directly, except as trade markers. Prices and fills are inputs: they are replayed through a `Book` (see [the accounting guide](../portfolio/orders_fills_and_book.md)) to get, per leg and per bar, the units held, the value, the realised and the unrealised P&L. The series on the chart are built from those:

- **£ or $**: P&L per leg, or the value of each leg;
- **%**: P&L divided by a denominator, which is where the return basis below comes in;
- **Index**: 100 x (1 + the % return);
- **contributions**: each leg's share of the portfolio's %, which sum to the portfolio's %.

So the order is: prices and fills, then the book replay (the ledger), then returns and contributions, then the figure.

---

## 2. What is built today

| Piece | File | What it does |
|---|---|---|
| `pct_returns`, `daily_returns`, `normalise` | [returns.py](returns.py) | price returns and rebased indices for single series |
| `ReturnAttribution` | [performance.py](performance.py) | splits a portfolio return into leg contributions from a **weight path** and leg returns: contribution of leg k on bar t is `w(k, t) x r(k, t)`, chained over time |
| `realised_unrealised` | [../console/pnl_split.py](../console/pnl_split.py) | splits each leg's contribution into realised and unrealised by treating every change in the weight path as a trade at average cost |
| `replay_book` | [../console/broker_ledger.py](../console/broker_ledger.py) | the personal portfolio's actual fills through a `Book`, giving realised and unrealised per ticker per day in GBP, and the daily net flow |
| `modified_dietz_path`, `gross_path`, `twr_path`, `irr`, `return_paths` | [money_weighted.py](money_weighted.py) | the three bases below from a value path, its flows and each leg's P&L, with leg contributions that add up |
| `load_book_records` | [../../../app/console_data.py](../../../app/console_data.py) | reads a recorded book's value, flows, realised and unrealised from its ledger files |
| `_book_returns` | [../../../app/pages/portfolio.py](../../../app/pages/portfolio.py) | turns those into the chart's contributions, total and realised / unrealised for the chosen basis and window |

**Model books** have no money coming in or out after the start, so every basis gives the same number for them. The selector still shows for them, so that equivalence can be seen. Their weight changes are their trades (a constant mix sells exactly what the weights say), so `pnl_split` books them correctly.

**The personal and paper portfolios** (any book with its own fills ledger) draw from the ledger, not the weight path:

- **Orders are orders.** The realised / unrealised chart reads `realised_gbp.csv` and `unrealised_gbp.csv`, built from actual fills. A ticker whose weight fell because money went into another holding realises nothing.
- **Money put in counts.** The basis selector decides how it is treated (section 3).

---

## 3. Four ways to measure "how did it do"

### One worked example

You hold $100 of a copper ETF at the start of the year. In the first half copper rises 10%, so the position is worth $110. At mid-year you buy another $40, so it is worth $150. In the second half copper rises 20%, so it ends the year at $180.

- The first $100 earned $10 and then 20% on $110, i.e. $22 more: $32 in all.
- The added $40 earned 20%: $8.
- The position grew by $80, from $100 to $180. Of that, $40 is money you put in and $40 is return ($32 + $8).

Notation: `V0` = value at the start ($100), `VT` = value at the end ($180), `F_t` = money put in on day `t` (purchases +, sale proceeds −; here $40 at mid-year), and

    P&L = VT − V0 − sum(F_t) = 180 − 100 − 40 = $40,

the gain that is not just money moved in.

| Name | Formula | Copper example | What it answers |
|---|---|---|---|
| **Change in value** (not a return) | `(VT − V0) / V0` | 80 / 100 = **80%** | "how much bigger is the position", money put in included |
| **Return on start value** (console default) | `P&L / V0` | 40 / 100 = **40%** | "how much did I make, measured against what I had at the start" |
| **Money-weighted return (MWRR)** | the rate `r` with `V0 (1+r) + F (1+r)^(time left) = VT` | **33.7%** exact; 33.3% Modified Dietz | "what rate did my money earn, given when and how much I put in" (Trading 212's "rate of return") |
| **Time-weighted return (TWR)** | chain of each period's return, flows removed | 1.10 x 1.20 − 1 = **32%** | "how did the holdings themselves perform", whatever I did with money |

**Is the "gross" return the $40 or the $80?** The $40. The $80 includes the $40 you paid in, which is not a gain, so dividing it by the start value (80%) is the change in value, not a return. The return on start value counts only the $40 gained, which is why the console names it that rather than "gross". Its weakness is the denominator: the $40 added mid-year earned $8, but the denominator is still only the $100 you started with, so a large buy-in pushes it up (40% here, above every other measure) and a large withdrawal pushes it down. When the window starts with very little held, it becomes meaningless. From 2 January 2025 the personal book started with £548 and later held about £18,000, so its return on start value reads about 500%.

### How the money-weighted return weighs time and size

The MWRR is the one constant rate which, earned by every pound for exactly as long as that pound was invested, turns what you put in into what you ended with. In the example:

    100 (1 + r) + 40 (1 + r)^0.5 = 180

The $100 compounds for the whole year, the $40 for half of it. Solving (with `x = (1 + r)^0.5`, `100 x² + 40 x − 180 = 0`) gives `x = 1.1565`, so `r = 33.7%`.

**Size** enters because each amount is multiplied by its own growth factor: the more money in a period, the more that period's return moves `r`. **Time** enters through the exponent: the $40 only counts for the half year it was invested. Here the better half (+20%) had $150 in it and the weaker half (+10%) only $100, so the MWRR (33.7%) comes out above the TWR (32%), which gives each half equal weight. The 1.7-point gap is the effect of when the money went in.

**Modified Dietz** is the standard closed-form approximation used for the chart's path:

    R = P&L / (V0 + sum(w_t x F_t)),   w_t = fraction of the window left after flow t
      = 40 / (100 + 0.5 x 40) = 40 / 120 = 33.3%

Its denominator is the capital that was actually at work on average: the starting $100 plus half the $40. That is exactly what the return on start value is missing.

### Which one to use

- **Return on start value, with the money put in drawn beside it** (the console default): the most direct account of a year. "The book is £5k larger: £3k is money I put in, £2k is returns, and the £2k came from these themes", with the £2k shown as a % of what the book was worth at the start. Section 4 shows how that splits by leg.
- **Money-weighted**: the fairer single number when money moved a lot during the window, because it measures returns against the money that was actually invested, for as long as it was invested. It is what Trading 212 reports, and it does not blow up when the window starts small (about 37% for the same window from January 2025).
- **Time-weighted**: the holdings' own performance, independent of your deposit timing. It is the right number to compare against a benchmark or a model book, which have no deposits.

For a book with no money in or out after the start (every model book), all four are the same apart from the change in value, which then equals the return too.

Two scope notes for the personal and paper portfolios. Their books hold **securities only** (no cash, dividends or interest), so "money put in" is purchases minus sale proceeds, not account deposits; an account-level figure matching Trading 212's exactly also needs the cash balance and income. And under time-weighting, a day after the book was worth less than £10 (or 1% of its largest value in the window, if more) carries no return: on 6 June 2025 the personal book's last £0.93 of VWESQ was written off at zero and the book sat empty until 8 August, and chaining that day's −100% had held the whole path at −100% from then on.

---

## 4. Splitting each measure across legs

| Basis | Leg k's contribution | Adds up to the book's figure? |
|---|---|---|
| £ (any basis) | `P&L_k`: realised + change in unrealised, from the book | yes, exactly |
| Return on start value | `P&L_k / V0` | yes, exactly |
| Money put in (start value basis) | `sum(F_t) / V0`, one grey band | with the returns, gives the change in value |
| Money-weighted (Modified Dietz) | `P&L_k / D`, `D = V0 + sum(w_t x F_t)`, the **book's** denominator | yes, exactly, because every leg shares one denominator |
| Time-weighted | `ReturnAttribution`: `w(k, t) x r(k, t)`, chained | yes, with its compounding treatment |

In the copper example with a second leg, say gold returning $10 on a $50 start, the book's start value is $150 and the return on start value is (40 + 10) / 150 = 33.3%: copper contributes 40 / 150 = 26.7 points and gold 10 / 150 = 6.7 points, and the $40 put into copper is a further 26.7 points of change in value, drawn as its own band.

A leg's **own** money-weighted return (`P&L_k / D_k`, with its own flows) is its performance, not its contribution. The two answer different questions, and only the contribution adds up to the total.

How it is built:

- **Time-weighted:** unchanged, `ReturnAttribution`; for a ledger book, with no return on days after the book was below the empty-book floor.
- **Return on start value and money-weighted:** [money_weighted.py](money_weighted.py) and the console's `_book_returns` take the book's P&L per leg, its value and its daily flows. No weights are involved, so the weight-versus-trade problem does not arise. Tests ([test_money_weighted.py](../../../tests/test_money_weighted.py)) include a hand-worked two-flow case and a self-financing simulator book on which all bases agree to 1e-9.
- **The realised / unrealised chart in %** divides each part's change since the window's start by the same denominator (the start value, or the Dietz denominator under money-weighted), so the parts add up to the total line.

---

## 5. On the console

The basis selector sits beside the units buttons, for every book: **Start value** (default), **Money-wtd**, **Time-wtd**; its tooltip gives the definitions. Under Start value, a ledger book's chart adds a grey **"Money put in (buys − sales)"** band beneath the returns and a dotted **"Change in value"** line, so the stack explains the whole change and the returns are split by theme or ticker above it. The units:

- **%** and **Index**: on the chosen basis;
- **P&L £** (ledger books): the same attribution in pounds, exact under Start value and Money-weighted (the bands are the P&L itself and the money put in); under Time-weighted it is the time-weighted % applied to the start value;
- **Value £ / Value $**: the holdings' market value.

The chart title names the basis and, under Money-weighted, the exact rate for the window. Compare mode's book line uses the same basis. Personal portfolio, 2 January to 4 December 2026: value up £4,133, of which £2,423 money put in and £1,710 returns; return on start value 12.5%, money-weighted 15.05% (exact 15.18%), time-weighted 15.21%.

Not built: remembering the basis in a saved view (each view opens on Start value), and an account-level figure including cash, dividends and interest.
