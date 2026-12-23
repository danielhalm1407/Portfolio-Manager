# Handoff: put-hedge return attribution on the portfolio console

*Written 2026-12-06 by the research session (plan 13-04) for the session building the console
(`app/`, Phase 10). Everything below is uncommitted in the working tree at the time of writing.*

## What to build

On the console's return-attribution view, let the user switch between three versions of the same
diversified book:

| Variant | What it is |
|---|---|
| Diversified | The book exactly as the console shows it today |
| Diversified + SPY puts | The same book, plus rolling 0.90x puts on SPY bought with 5% of book value a year |
| Diversified + SMH puts | The same book, plus rolling 0.90x puts on SMH bought with 5% of book value a year |

In the stacked attribution chart, the hedge appears as **its own band** ("Put hedge (SPY)" or
"Put hedge (SMH)"): negative while premium bleeds away, positive when a fall makes the puts pay.
The book's total line includes it. Default: Diversified (hedge off), so today's view is unchanged.

## The library call (do not reimplement any option maths)

All pricing, rolling, budgeting and monetisation is done by one tested function:

```python
from portutils.strategies.hedge_overlay import put_hedge_overlay, hedged_book

ov = put_hedge_overlay(spot, iv, "SMH")      # spot, iv: daily pd.Series for the hedge underlying
hedged = hedged_book(book_value, ov["overlay"])   # book_value: the unhedged book in currency
hedge_band = hedged - book_value                   # the hedge's cumulative contribution, currency
```

- `put_hedge_overlay(spot, iv, underlying, **params)` runs the library's
  `PortfolioBudgetPutRule` (`portutils/strategies/rules/options.py`) through `PortfolioSimulator`
  (`portutils/portfolio/simulator.py`); nothing outside `src/portutils/` is imported (identical to the published "5%-a-year
  portfolio-budget hedge"; parity with the research runner checked to 0.0). Under a second per
  year of daily bars. Returns a frame indexed like `spot`:
  - `overlay`: cumulative hedge P&L per unit of starting notional (0.0 on the first bar)
  - `premium_paid`: cumulative premium paid, same units
  - `state` (HEDGED / FLAT), `multiple` (live put value over its premium), `iv`, for hover text
- `hedged_book(book_value, overlay)` returns `V_t + V_0 * (overlay_t - overlay_0)`. It re-bases
  the overlay to the chart's own start date, so the band starts at zero like every other leg.
- Defaults (`hedge_overlay.DEFAULTS`): 0.90x strike, 63-bar roll (about a quarter), 5% annual
  budget (a hard annual cap), monetise on a 10% drawdown, reopen when IV <= 0.18 or after 126 bars
  flat. SMH overrides the reopen rule (`UNDERLYING_OVERRIDES`): its IV never falls to 0.18, so it
  reopens at the 70th percentile of its own trailing year. Any default can be passed as a keyword,
  e.g. `budget_pct=0.03`.

Source: [src/portutils/strategies/hedge_overlay.py](../src/portutils/strategies/hedge_overlay.py),
tests in [tests/test_hedge_overlay.py](../tests/test_hedge_overlay.py).

## Where the inputs come from

| Input | File | Columns |
|---|---|---|
| Daily closes (`spot`) | `data/processed/prices_long_history.parquet` | `SPY`, `QQQ`, `SMH` (index `ts`) |
| Daily ATM implied vol (`iv`) | `data/processed/iv_long_history.parquet` | `SPY`, `QQQ`, `SMH` (decimals) |

Both are IBKR historical-data pulls on the ETF itself (`TRADES` and
`OPTION_IMPLIED_VOLATILITY`), currently to 2026-12-04. To bring them up to date, with TWS on
7497: `python -m pipelines.extend_long_history` from `src/` (append-only; existing rows are never
rewritten; add `--client-id` if 141 is in use). A console Refresh button could call the same
`extend()` function, but it writes to `data/processed/`, so keep it behind the existing refresh path.

Run the overlay over a window that starts a little BEFORE the chart's start (say 6 months), so a
put is already held on the chart's first day, then pass the chart window to `hedged_book`. A run
that starts on the chart's first day buys its first put that day, which is fine but less
representative of a standing hedge.

## Reference numbers to check against

2 Jan 2026 to 4 Dec 2026, run started on 2 Jan, defaults:

| Underlying | `overlay` at the end | `premium_paid` at the end |
|---|---|---|
| SPY | +0.0733 (hedge added 7.3% of notional) | 0.0503 |
| SMH | -0.0234 (hedge cost 2.3% of notional) | 0.0506 |

## What the user should see stated on the view

- The puts are priced synthetically from real implied vol, not from listed option prices. 13-04
  compared the two through November 2026: close for near-the-money puts in normal markets, but
  the synthetic price rises too far in a volatility spike (it applies 30-day vol to 3-month puts),
  so crash payoffs are likely overstated. One line under the chart is enough.
- The budget is 5% of the hedged underlying's value each year, applied to the book's starting
  value: an approximation that is second-order for a 5% budget.
- Known bad IV print: QQQ on 2026-11-30 (1.259 against ~0.25 either side). SPY and SMH, the two
  hedge choices here, are not affected after 17 August.

## Constraints from the repo (CLAUDE.md and the 10-02 plan)

- Option pricing, the IV surface and the rules stay in `portutils.strategies`; the app only calls
  `put_hedge_overlay` and `hedged_book`. Add any new pure helper to `portutils`, with a test.
- `data/raw/` is append-only. The console stays on `127.0.0.1` with `debug=False`. This view
  places no orders.
- Comments: kts-style headers and a rationale above each step; never delete existing comments.
- The full suite should pass apart from the known `test_debug_cell_script_is_disarmed_and_gated`.

## Relation to the PAUL plans

`.paul/phases/10-deployment-web-app/10-05-PLAN.md` (created 2026-12-06, not yet applied) scoped a
richer version: a hedge book in `config/hedge_book.yaml`, real listed-put marks where cached, and a
per-leg spot / skew / vol / time breakdown. This handoff is the simpler first step the user asked
for: synthetic pricing only, two fixed hedge choices. If this view is built from this handoff,
record it in 10-05 as its first task done (or narrow 10-05 to the remaining real-marks and
breakdown parts) so the two do not diverge.
