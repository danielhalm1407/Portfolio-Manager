# Orders, fills and the book: how a trade becomes P&L

How the project records an order, the fills that execute it, and the accounting that turns those fills into units, average cost and realised and unrealised P&L. The same four records serve every source: a simulated rebalance, the `kts.py` replay, a live IBKR rebalance and your own broker history. This page explains the records, the order they are used in, and where each one is stored.

All links are relative to this folder (`src/portutils/portfolio/`).

---

## 1. The four records

| Record | Defined in | One of these is | Holds |
|---|---|---|---|
| `Order` | [fills.py](fills.py) | the life of one order | `metadata` (id, contract, action, type, quantity, limit price, rationale), `state` (status, filled quantity, average fill price) and `history` (an append-only list of events) |
| `Fill` | [fills.py](fills.py) | one execution | order id, time, side (+1 buy, -1 sell), quantity, price, symbol, source |
| `Position` / `Book` | [book.py](book.py) | one holding / all holdings | per symbol: signed units (`qty`), average entry price (`avg_entry`), cumulative `realised` P&L |
| `StateLedger` | [ledger.py](ledger.py) | the book over time | one row per bar: the book's accounting at that bar's mark, plus any context the caller adds |

There is no extra accounting step that turns fills into a separate round-trip trade record: a fill **is** an executed trade. A sale can close some or all of a position, and the book computes its realised P&L against average cost rather than pairing it with a particular purchase.

An **order** is the intention and its outcome. A **fill** is what actually traded. The **book** is what you hold as a result. The **ledger** is the book photographed at every bar.

### Position, Book and the ledger are different kinds of thing

`Position` and `Book` are Python objects that live in memory while code runs. They are not DataFrames and not JSON, and neither is ever saved to disk as it is.

- A **`Position`** is one symbol: its units, average entry price and realised P&L so far.
- A **`Book`** is the whole account: a dictionary of `Position`s, one per symbol, plus the starting equity. `book.position("SPY")` returns the SPY `Position`.
- The book is **the current state, updated in place.** Each fill changes it, and it holds no history: after a sale, the units before the sale are gone from the book. In that sense the book is always a snapshot of *now*.
- **`Book.snapshot(prices)`** reads the book at a given set of marks and returns a dictionary: one entry per symbol, plus a `TOTAL`. This is the point-in-time view, with unrealised P&L computed at those marks.
- The **ledger** is a table of those snapshots, one row per bar. It is the only record of how the book looked *in the past*, which is why it is the thing written to disk (`replay_state.json`, `book_ledger.csv` and the per-ticker files).

---

## 2. From order to P&L, step by step

1. **An order is created.** `Order(...)` with its contract, side and quantity. In the replay lifecycle its `history` starts with a submit event; status changes, partial fills and marks are appended, never overwritten. The full JSON shape, with every event kind, is documented in [../../../orders/dummy_orders.md](../../../orders/dummy_orders.md).
2. **Each execution becomes a `Fill`.** A partial fill is one `Fill`; an order filled in three pieces produces three. The fill also goes into the order's `history` as an event.
3. **The fill is applied to the book.** `Book.apply_fill(fill)` routes it to the symbol's `Position`, and `Position.apply_fill` is the **only** place units, average cost and realised P&L change in response to a trade (corporate splits separately rescale units and cost):
   - **Buying more of a long** (or opening from flat): units rise and the average entry becomes the volume-weighted average of the old units and the new fill. Nothing is realised.
   - **Selling part of a long**: realised P&L grows by `(fill price - average entry) x units sold`. The average entry of the units still held is unchanged.
   - **Selling more than is held** flips the position: the old units are closed as above, and the rest opens a short at the fill price. (The personal replay never does this: a sale larger than the holding is recorded as an exception instead.)
   - `apply_fill` returns the realised P&L that one fill booked, so each fill can carry it.
4. **The book is marked.** Unrealised P&L is never stored as a fact. It is computed whenever the book is valued: `(mark - average entry) x units`. The mark is the bar's close, not a fill price.
5. **The ledger records the result.** At each bar close (and again straight after a trade), `StateLedger.record_book(ts, book, prices)` writes one row. Re-marking the same bar overwrites its row, so the ledger stays one row per bar.

**Identity that always holds:** for each position, `market value - cost basis = unrealised P&L`, and `realised + unrealised` is the total trading P&L accumulated by that position record, including earlier closes if the symbol is reopened. The tests in [../../../tests/test_book.py](../../../tests/test_book.py) pin these rules.

---

## 3. What a ledger row contains

There are two shapes, because the two uses differ.

### The generic `StateLedger` (simulator, `kts.py`): one wide row, several columns per position

`record_book` flattens `Book.snapshot(prices)` into one row per bar, with a block of columns per symbol and a `TOTAL` block:

| Column | Meaning |
|---|---|
| `<SYM>_position` | units held at the bar |
| `<SYM>_avg_entry_price` | average entry price of those units |
| `<SYM>_entry_cost` | units x average entry (the cost basis) |
| `<SYM>_last_price` | the mark used for this bar |
| `<SYM>_mark_value` | units x mark (market value) |
| `<SYM>_unrealised_pnl` | mark value - entry cost |
| `<SYM>_realised_pnl` | realised P&L to date |
| `<SYM>_total_pnl` | realised + unrealised |
| `<SYM>_closed_units` | units closed during this bar |
| `TOTAL_*` | the same sums across symbols, plus `portfolio_value` (no average price or last price, which mean nothing across instruments) |

So yes: each row is a point in time, and each position has several columns. On the single-asset path (`kts.py`, one instrument) the prefix is dropped, so the columns are plain `position`, `avg_entry_price` and so on, as in [replay_state.json](../../../orders/replay_state.json). Callers add their own context columns too: the simulator adds `equity`, `gross_exposure` and turnover; `kts.py` adds its signal and sizing fields. Details: [README.md, the ledger section](README.md#ledgerpy--the-per-bar-state-row).

### The personal portfolio: one totals file plus one file per measure

The personal book has 161 tickers (as rebuilt on 7 December 2026) over four years of days, so a single wide file would have well over a thousand columns. [broker_ledger.py](../console/broker_ledger.py) (`replay_book`) splits the same information into a totals file and one **day x ticker** matrix per measure. All are in [data/processed/saved_portfolios/personal/](../../../data/processed/saved_portfolios/personal/) (gitignored):

| File | Rows x columns | What each cell is |
|---|---|---|
| [book_ledger.csv](../../../data/processed/saved_portfolios/personal/book_ledger.csv) | day x 6 totals | Realised P&L, Unrealised P&L, Cost basis and Market value (all GBP), number of holdings, holdings without a price that day |
| [quantities.csv](../../../data/processed/saved_portfolios/personal/quantities.csv) | day x ticker | units held |
| [avg_cost_gbp.csv](../../../data/processed/saved_portfolios/personal/avg_cost_gbp.csv) | day x ticker | average GBP cost of those units |
| [prices_gbp.csv](../../../data/processed/saved_portfolios/personal/prices_gbp.csv) | day x ticker | the mark (as-traded GBP close) |
| [values_gbp.csv](../../../data/processed/saved_portfolios/personal/values_gbp.csv) | day x ticker | units x mark |
| [realised_gbp.csv](../../../data/processed/saved_portfolios/personal/realised_gbp.csv) | day x ticker | cumulative realised P&L |
| [unrealised_gbp.csv](../../../data/processed/saved_portfolios/personal/unrealised_gbp.csv) | day x ticker | (mark - average cost) x units; empty where held but unpriced |

Reading the same cell (day, ticker) across these files gives the core per-position accounting measures. This is not a full `StateLedger` export: per-bar closed units and strategy context are not included. Realised P&L is cumulative; unrealised P&L is the amount at that day's mark. The watch list displays the change in each over its selected window, not just the closing balance.

For example, buying 10 units at £10 then selling 4 at £12 realises £8. If the remaining 6 are marked at £11, cost basis is £60, market value £66 and unrealised P&L £6. The sale's fill records £8; the daily ledger records the resulting totals. These illustrative prices are already in GBP.

---

## 4. Where orders and fills are stored

| Source | Orders | Fills | Ledger |
|---|---|---|---|
| Schema example | [../../../orders/dummy_orders.json](../../../orders/dummy_orders.json) | inside each order's `history` | none |
| `kts.py` replay | [../../../orders/replay_orders.json](../../../orders/replay_orders.json) | inside each order's `history` | [../../../orders/replay_state.json](../../../orders/replay_state.json) |
| Live rebalance ([rebalance_live.py](../../pipelines/rebalance_live.py)) | `data/outputs/live/orders_<stamp>.csv`, one row per submitted order | at IBKR; read back with `fills_from_executions` in [ibkr_sync.py](ibkr_sync.py) | the live book is rebuilt from the account, not stored |
| Your broker history | [orders.json](../../../data/processed/saved_portfolios/personal/orders.json) | [fills.csv](../../../data/processed/saved_portfolios/personal/fills.csv) | [book_ledger.csv](../../../data/processed/saved_portfolios/personal/book_ledger.csv) plus the matrices above |

### No orders file is updated as time passes

`dummy_orders.json` shows the target design: each order carries an **append-only `history`**, with an event for submission, every partial fill, every status change and, optionally, a mark. Because events are only ever added, **one final file already contains the whole timeline**. A separate file for each point in time is not needed: the orders as they stood on any date are the same file with every event after that date ignored.

What each source actually does today:

| Source | Orders kept? | Written when | Events per order |
|---|---|---|---|
| [`dummy_orders.json`](../../../orders/dummy_orders.json) | yes, by hand | never; it is the schema example | the full life: updates and a `MARK` |
| `kts.py` replay ([`replay_orders.json`](../../../orders/replay_orders.json)) | yes, `Order` objects in memory during the run | once, at the end of each replay build, or with the Export button; each run overwrites the file | two: `Submitted` then `Filled`, at the same timestamp, because a simulated fill is instant and complete |
| Your broker history (`orders.json`) | yes | rebuilt from scratch on every `rebuild_personal_portfolio` run | one `EXECUTION`, because the export records executions only |
| [`PortfolioSimulator`](simulator.py) (studies and probes) | **no** `Order`s: fills go straight into the `Book`; the study pipelines save the fills as a blotter CSV (see [section 6](#6-what-is-saved-and-what-a-chart-needs)) | never as orders | none |
| Live rebalance ([`rebalance_live.py`](../../pipelines/rebalance_live.py)) | **no**: the order's life is held by IBKR | one CSV row per submitted order, at submission | none locally |
| Paper account ([`order_log.py`](order_log.py), plan 10-08) | **yes**: every order the daily rebalance sends, and every order IBKR lists for the account | appended on every run of the daily rebalance or [`paper_order_log.py`](../../pipelines/paper_order_log.py); never overwritten | the full life: `SENT`, every status change, every `FILL`; an order that leaves IBKR's list unfilled is marked `Gone` |

Why the fuller lifecycle is missing where it is:

- **Personal portfolio.** The broker export lists completed executions. Submission time, limit price, partial fills, amendments and cancellations are not in it, so there is nothing to append. Inventing them would make the record look complete when it is not.
- **Simulator.** It only needs fills to do the accounting, and a simulated order fills instantly, so an `Order` would add a record with no extra information.
- **Live trading.** Built for the paper account (plan 10-08): [`order_log.py`](order_log.py) keys each order by IBKR's `permId`, appends a status change only when the status or filled quantity changes, adds each execution once, and never moves an order backwards. Its `orders.json` in `data/processed/saved_portfolios/paper/` is the one orders file that is updated as time passes. `rebalance_live.py`'s own runs still write only their CSV.
- **Marks.** No source writes `MARK` events. Unrealised P&L is recomputed from a price whenever it is needed (the design chosen in [dummy_orders.md](../../../orders/dummy_orders.md)), and the ledger already records it once per bar.

### Your broker history: `orders.json` and `fills.csv`

`orders.json` exists, in the same `Order.to_dict()` shape as `dummy_orders.json`, wrapped in an envelope (`schema_version`, `account`, `base_currency: GBP`, `orders`). Orders are numbered 1, 2, 3 in execution order, and each keeps the export's own execution ID, file and row under `source`.

The exports record **executions only**, so each order is thinner than a live one:

- one `EXECUTION` event in its `history`, with the fill, its GBP price, FX rate and fees;
- submission time, limit price, time in force and rationale are `null` (listed under `unknown_fields`), never invented.

`fills.csv` has one row per execution, with the same `order_id`, so an order and its fill join on that id. Its `realised_gbp` column is the realised P&L that fill booked, which is how you trace any realised figure in `realised_gbp.csv` back to the trades that produced it.

---

## 5. Where this is used

| Place | Uses |
|---|---|
| [simulator.py](simulator.py), [execution.py](execution.py) | rules produce trades, `SimExecutionBackend` turns them into `Fill`s, the `Book` applies them, the `StateLedger` records each bar |
| [../../../orders/kts.py](../../../orders/kts.py) | the replay GUI's simulated book is a set of property shims over `Book`; it exports `replay_orders.json` |
| [ibkr_sync.py](ibkr_sync.py) | rebuilds a `Book` from the IBKR account, and IBKR executions into `Fill`s |
| [../../pipelines/rebalance_live.py](../../pipelines/rebalance_live.py) | sizes the live rebalance off a `Book` built from the account |
| [../console/broker_ledger.py](../console/broker_ledger.py), [../../pipelines/rebuild_personal_portfolio.py](../../pipelines/rebuild_personal_portfolio.py) | your broker history into `orders.json`, `fills.csv` and the book files |
| [../console/pnl_split.py](../console/pnl_split.py) | the console's Realised / unrealised chart, including the personal weight path: each change in the weight path is treated as a trade and booked at average cost |
| [../../../app/app.md](../../../app/app.md) | how the console shows all of this |

---

## 6. What is saved, and what a chart needs

### `Book.snapshot(prices)` is a method that returns a dictionary

`snapshot` is a method of the `Book` class in [book.py](book.py). Call it with a set of marks (`{"SPY": 512.3, "KMLM": 28.1}`) and it returns a plain Python dictionary: one entry per symbol (position, average entry, entry cost, last price, mark value, unrealised, realised, total, closed units) plus a `TOTAL` entry for the whole book. `Position.snapshot(price)` does the same for one symbol.

Nothing stores that dictionary by itself. It is a return value: in the interactive window it exists only if you assign it to a variable, and it disappears when the kernel restarts. What keeps it is the ledger: on every bar, `StateLedger.record_book` calls `book.snapshot(prices)`, flattens the dictionary into one row and appends it to `ledger.df`, a pandas DataFrame in memory. That DataFrame reaches disk only when a pipeline writes it out.

### Three things are called a ledger

| Name | What it is | Per symbol? | Saved? |
|---|---|---|---|
| `StateLedger` ([ledger.py](ledger.py)) | the class, one wide row per bar: a block of columns per symbol plus `TOTAL_*` (section 3) | **yes** | only if the caller writes `ledger.df` |
| `NarrowLedger` ([narrow_ledger.py](narrow_ledger.py)) | a subclass that keeps only `TOTAL_*` and the caller's extra columns, for option runs whose number of legs grows without limit | no | only if the caller writes it |
| Personal `book_ledger.csv` | a file, not a class: daily totals only (realised, unrealised, cost basis, market value, holdings) | no, but the per-ticker matrices beside it hold the per-symbol part | yes, on every rebuild |

How to read `book_ledger.csv`, using its last row (4 December 2026):

| Column | Value | Meaning |
|---|---|---|
| `Realised P&L (GBP)` | 3,494 | profit booked by every sale since 2022, all tickers together, cumulative |
| `Unrealised P&L (GBP)` | -536 | market value minus cost basis of what is held that day |
| `Cost basis (GBP)` | 18,348 | what the holdings cost: units x average GBP cost, summed |
| `Market value (GBP)` | 17,812 | what the holdings are worth: units x that day's GBP close, summed |
| `Holdings` | 87 | **a count**: how many tickers are held that day, not an amount |
| `Unmarked holdings` | 0 | how many of those had no price that day (their value is missing, not zero) |

Market value minus cost basis equals unrealised P&L (17,812 - 18,348 = -536). The per-ticker split of each column is in the matrix files beside it: `realised_gbp.csv`, `unrealised_gbp.csv`, `values_gbp.csv`, `avg_cost_gbp.csv` with `quantities.csv`.

So both readings are right. The personal `book_ledger.csv` is the portfolio total only, with no symbol breakdown. The `StateLedger` class records every symbol. The personal files hold the same information as a `StateLedger`, split into a totals file and one matrix per measure, because 161 tickers would make one wide file unreadable.

### What each source saves today

| Source | Trades saved | Ledger saved | Folder |
|---|---|---|---|
| Personal portfolio | `orders.json` and `fills.csv` | `book_ledger.csv` plus the per-ticker matrices | [data/processed/saved_portfolios/personal/](../../../data/processed/saved_portfolios/personal/) |
| Paper account (daily rebalance, plan 10-08) | `orders.json` (updated as orders live) and `fills.csv` | `book_ledger.csv` plus the per-instrument matrices, one row a day | [data/processed/saved_portfolios/paper/](../../../data/processed/saved_portfolios/paper/) |
| `kts.py` replay | `replay_orders.json` | `replay_state.json` (single-asset `StateLedger`) | [orders/](../../../orders/) |
| [rebalance_study.py](../../pipelines/rebalance_study.py), [drawdown_rotation_sim.py](../../pipelines/drawdown_rotation_sim.py) | `<tag>_<book>_blotter.csv`, one row per fill | `<tag>_<book>_state.csv`, the full wide `StateLedger` | [data/outputs/scenarios/](../../../data/outputs/scenarios/) |
| [option_grid_sweep.py](../../pipelines/option_grid_sweep.py), [option_monetisation_batch.py](../../pipelines/option_monetisation_batch.py) | `blotter/<run>.csv` | `series/<run>.parquet` (`NarrowLedger` totals) and the rule's per-bar history | [data/outputs/option_grid_budget_guarded/](../../../data/outputs/option_grid_budget_guarded/), [data/outputs/option_monetisation/](../../../data/outputs/option_monetisation/) |
| Other simulator callers (probes, [hedge_overlay.py](../strategies/hedge_overlay.py), the option probe figures) | nothing | nothing | memory only |
| Console model books ([pnl_split.py](../console/pnl_split.py)) | nothing: there are no fills; each change in the weight path is treated as a trade | nothing: recomputed from weights and prices on every render | none |

So the simulator studies already cache their trades and ledgers, but as CSV blotters, not as an orders JSON, and each pipeline names and places its files its own way.

### What a chart needs

It depends on what the chart shows.

- **Prices with trade markers.** The prices parquet plus the fills (time, symbol, side, units, price). Nothing else: no ledger and no rerun of the strategy.
- **Realised and unrealised P&L, equity, cost basis, per position or in total.** Either a saved ledger, or the fills replayed through a `Book` against the prices parquet. The replay is accounting only, with no strategy logic: it applies each fill and marks the book each bar, which takes seconds. Fills plus prices fully determine the ledger.
- **Anything the fills and prices cannot reproduce.** Here the saved ledger is required, not optional:
  - option legs, which are priced by a model (synthetic marks), not by a column in the prices parquet;
  - the caller's extra columns: signals, target weights, binding caps, the option rule's state and implied volatility;
  - slippage, which is already inside the fill price, so this one is safe.

The fills are the source of truth and the ledger is a cache of what they imply, in the same way the prices parquet caches the IBKR pulls. Saving both is the right default: the fills are small and explain every trade; the ledger saves the replay and holds what the fills cannot reproduce.

### One saved format for every run

Since [10-07](../../../.paul/phases/10-deployment-web-app/10-07-PLAN.md) (7 December 2026), a finished simulator run is saved in the same layout as the personal portfolio. [run_records.py](run_records.py) builds the records (pure), and [save_run_records.py](../../pipelines/save_run_records.py) writes them:

| File | Shape | Contents |
|---|---|---|
| `orders.json` | one entry per order | `Order.to_dict()`; each simulated order has `Submitted` then `Filled`, with its fill inside |
| `fills.csv` | one row per fill | time, symbol, side, units, price, notional, and the realised P&L the fill booked |
| `totals.csv` | one row per bar | the ledger's `TOTAL_*` columns, equity, gross exposure, drawdown, holdings (a count) and net flow |
| `units.csv`, `avg_cost.csv`, `price.csv`, `value.csv`, `realised.csv`, `unrealised.csv` | day x symbol | one measure each, the ledger's `<SYM>_<field>` columns pivoted |
| `run.json` | one object | what produced the run, its parameters, price source and window |

`fills.csv` repeats what is inside `orders.json`, as a flat table that is quick to load and plot. `orders.json` is the record; `fills.csv` is the convenient view. `StateLedger` stays the in-memory recorder, and the matrices are built from it when the run is saved. Tests ([test_run_records.py](../../../tests/test_run_records.py)) pin the matrices to the ledger cell for cell, and prove the fills rebuild them through a fresh `Book` with no strategy logic.

Where it is used:

- [rebalance_study.py](../../pipelines/rebalance_study.py) saves each book to `data/outputs/runs/<portfolio>/<book>/` (its older `*_state.csv` and `*_blotter.csv` are still written, for one release).
- The personal rebuild keeps its own file names and gains `run.json`, which maps each record to its file, and a `Net flow (GBP)` column in `book_ledger.csv`.

Not yet moved to it: the option sweeps, whose option legs need the narrow ledger, the probes, and live paper trading, which has its own log in the same folder layout (`orders.json`, `fills.csv`, `book_ledger.csv` and the day x instrument files) under `data/processed/saved_portfolios/paper/`, built from one snapshot a day rather than a simulated ledger.

### Worked example: the paper portfolio folder

The convention in one place: **one JSON for the orders, one flat CSV of fills, one totals CSV, and one day x instrument CSV per measure**, plus a `run.json` manifest naming each file. The paper account's folder, [data/processed/saved_portfolios/paper/](../../../data/processed/saved_portfolios/paper/) (gitignored), was created for the daily paper rebalance of the "T212 pie + puts" book on IBKR paper account DUP102412. [suggest_orders.py](../../pipelines/suggest_orders.py) records each order it sends, and [paper_order_log.py](../../pipelines/paper_order_log.py) refreshes the log from IBKR and writes today's row of every file. After 7 December 2026 it held:

| File | Shape | What it holds, with a value from 7 December 2026 |
|---|---|---|
| [orders.json](../../../data/processed/saved_portfolios/paper/orders.json) | one entry per order, keyed by IBKR `permId` | metadata (client id, order id, book, contract, size, rationale) and an append-only `history` of `SENT`, status changes and `FILL` events; the fills list at the end. SPY put order 1000: sent 19:23:30 UTC, filled 5 at $6.53 |
| [fills.csv](../../../data/processed/saved_portfolios/paper/fills.csv) | one row per execution | the fills from `orders.json` as a flat table: time, symbol, contract, side, qty, price in USD and GBP, realised GBP |
| [book_ledger.csv](../../../data/processed/saved_portfolios/paper/book_ledger.csv) | day x totals | realised, unrealised, cost basis, market value, holdings, unmarked holdings, net flow (GBP) |
| [quantities.csv](../../../data/processed/saved_portfolios/paper/quantities.csv) | day x instrument | units held: `SPY 20270319 P610` = 5 contracts |
| [avg_cost_gbp.csv](../../../data/processed/saved_portfolios/paper/avg_cost_gbp.csv) | day x instrument | average GBP cost per unit: 502.79 per SPY put contract |
| [prices_gbp.csv](../../../data/processed/saved_portfolios/paper/prices_gbp.csv) | day x instrument | IBKR's as-traded mark in GBP per unit: 480.47 per SPY put contract. Values the units; never split-adjusted |
| [values_gbp.csv](../../../data/processed/saved_portfolios/paper/values_gbp.csv) | day x instrument | units x mark: 2,402 |
| [realised_gbp.csv](../../../data/processed/saved_portfolios/paper/realised_gbp.csv) | day x instrument | cumulative realised P&L: 0 (nothing sold yet) |
| [unrealised_gbp.csv](../../../data/processed/saved_portfolios/paper/unrealised_gbp.csv) | day x instrument | (mark - average cost) x units: -112 |
| [weights.csv](../../../data/processed/saved_portfolios/paper/weights.csv), [return_prices_gbp.csv](../../../data/processed/saved_portfolios/paper/return_prices_gbp.csv) | day x instrument | what the console's return chart reads: each holding's share of holdings value, and the SPLIT-ADJUSTED marks whose returns it weights. Returns, attribution and price comparisons use these; values use `prices_gbp.csv` |
| [corporate_splits.csv](../../../data/processed/saved_portfolios/paper/corporate_splits.csv) | one row per split | splits read from the daily snapshots (units x ratio while the mark / ratio, value unchanged), as in the personal book: ticker, first day at the new units, ratio |
| [portfolio_summary.csv](../../../data/processed/saved_portfolios/paper/portfolio_summary.csv) | day x 1 | holdings value (GBP) |
| [run.json](../../../data/processed/saved_portfolios/paper/run.json) | one object | name ("Paper portfolio"), source account, order and fill counts, last update, and which file holds each record |

Options are kept per CONTRACT, not per share. An equity option's price is quoted per share and one contract covers 100 shares, so the SPY put bought at $6.53 cost 5 x 6.53 x 100 = $3,265 plus commission, about £2,514 at IBKR's rate. That is why the GBP price and average cost of a put in these files are 100 times the quoted price (502.79 = $6.53 x 100 + commission, in GBP), and why `units x price` still gives the value.

The difference from the other folders is where the numbers come from. The personal book is rebuilt from a broker export and a simulator run from its `StateLedger`. The paper book is one IBKR snapshot a day, so its realised P&L is IBKR's own, and its `orders.json` is the one orders file that is updated in place as orders live, rather than rewritten at the end.
