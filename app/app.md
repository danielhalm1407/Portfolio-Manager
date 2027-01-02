# The portfolio console: how it runs, where everything lives

The console is a local Dash app (`127.0.0.1:8050`, debug off) for one user. It shows any portfolio's return attribution by theme or ticker, a watch list, the suggested-orders panel, and a separate chart window that stays linked to the dashboard. This file explains how it runs, where each kind of portfolio is stored, what is a stored matrix and what is computed on the fly, and where orders live.

All links are relative to this folder (`app/`).

The research pages (Themes, Calls, Call: commentators' views on each theme, with sources) have their own specification: [research_pages.md](research_pages.md).

---

## Start here: your personal portfolio

For the everyday overview, start the console, select **Personal portfolio**, and choose a date window. Use the watch list for holdings and the change in actual trading P&L over that window; use the Trades tab to inspect the executions behind it.

| What you need | Where to go | Current position |
|---|---|---|
| What do I own, and what is it worth? | Watch list; [holdings](../data/processed/saved_portfolios/personal/quantities.csv), [GBP values](../data/processed/saved_portfolios/personal/values_gbp.csv) | Built from imported history and available marks; not a live broker balance |
| What profit did the trades make? | [Daily book totals](../data/processed/saved_portfolios/personal/book_ledger.csv), watch-list Realised / Unrealised columns | Execution-based GBP average-cost accounting; watch list shows changes over the selected window |
| Which trades explain it? | Trades tab; [fills](../data/processed/saved_portfolios/personal/fills.csv) → [orders](../data/processed/saved_portfolios/personal/orders.json) → [raw exports](<../data/raw/portfolio history/>) | Traceable by order id and export provenance; original order intentions are unavailable |
| Why does the chart differ? | [Chart calculation](#3-weights--return-contributions--the-chart) | Return attribution and its realised/unrealised split use weights; the personal chart is not yet driven by the actual book ledger |
| What assumptions affect the numbers? | [Rebuild report](../data/processed/saved_portfolios/personal/rebuild_report.json), [price sources](../data/processed/saved_portfolios/personal/price_sources.csv), [remaining gaps](#6-what-is-not-modelled-yet) | Cash, dividends and interest are excluded from returns; some marks use fills or carried prices |

**Essential next accounting work:** connect the personal realised/unrealised chart to the actual ledger, with explicit date-window semantics. The stored ledger and the watch-list connection already exist. Chart trade markers are implemented: they show actual fills, but their vertical position follows the chart's reference line, so they do not turn that line into actual book P&L.

**Available to revisit, but optional for this overview:** [model portfolios](#2-the-three-kinds-of-portfolio), [synthetic put hedges](#which-portfolios-skip-the-weights), [rebalancing research](../research/rebalancing/rebalance_realisation.md), and the [live execution tools](../orders/README.md). The console's suggested-orders panel shows the daily paper rebalance to your Trading 212 pie ([section 7](#7-the-daily-paper-rebalance-and-the-suggested-orders-panel)). The older [kts GUI](../orders/README.md#ktspy-and-the-library) is where much of the shared accounting came from; you do not need to run it to inspect your personal portfolio.

For the accounting explanation, read [orders, fills and the book](../src/portutils/portfolio/orders_fills_and_book.md). The rest of this page is a reference to dip into as needed.

---

## 1. Running it

| What | How |
|---|---|
| Start (or restart) | Start menu → **Portfolio console**, or `python app/start_console.py` |
| Stop | Start menu → **Stop portfolio console**, or `python app/stop_console.py` |
| Re-make the shortcuts | `python app/install_shortcuts.py` (after moving the repo) |

- **View only:** with the environment variable `CONSOLE_READ_ONLY=1`, nothing can be saved, no job can start and no order can be sent. Each such button answers "View only on the website". It is for the hosted copy ([plan 20-01](../.paul/phases/20-remote-architecture/20-01-PLAN.md)) and is off unless set.
- [start_console.py](start_console.py) stops whatever console is on port 8050, starts [main.py](main.py) in its own window, and opens the browser once the page answers.
- [stop_console.py](stop_console.py) stops only a console process (checked by its command line), never another program on the port.
- [main.py](main.py) builds the Dash app with `use_pages=True`. The pages are in [pages/](pages/): [pages/portfolio.py](pages/portfolio.py) is the console at `/` **and** the pop-out chart window at `/chart` (the same layout with every panel but the chart hidden).
- The pop-out and the dashboard stay linked through a `localStorage` store; see [assets/console_sync.js](assets/console_sync.js).

**One rule for the code:** every file read or write goes through [console_data.py](console_data.py). The maths lives in `src/portutils/console/` and is pure (no file access), which is why it can be tested offline.

---

## 2. The three kinds of portfolio

A portfolio is a `Portfolio` record ([../src/portutils/console/portfolios.py](../src/portutils/console/portfolios.py)). Its `kind` decides where its weights come from:

| `kind` | Stored as | Weight matrix | Examples |
|---|---|---|---|
| `constant_mix` | target weights and a rebalance rule in YAML | **not stored**: computed on every redraw | `hedge_sleeves`, `spy_kmlm`, your equal-weight portfolios |
| `weight_path` | a CSV of weights by date (`weights_file`) | **stored** | Personal portfolio |
| `transaction_history` | a transactions CSV only | none (it draws cash invested, not returns) | the personal portfolio before it was rebuilt |

**Where the definitions live:**

- **Built-in** portfolios: the `portfolios:` block of [../config/asset_universe.yaml](../config/asset_universe.yaml). The console only reads these.
- **Your own** portfolios: [../config/console_portfolios.yaml](../config/console_portfolios.yaml), written by ⚙ → *Save as portfolio* and by the personal-history pipelines.
- **Views** (what the chart shows, under a name): [../config/console_views.yaml](../config/console_views.yaml) for yours. The built-in views (the default view and the three put-hedge views) are defined in code in [../src/portutils/console/views.py](../src/portutils/console/views.py) and are never written to disk.
- **Themes and colours:** [../config/themes.yaml](../config/themes.yaml) (yours to edit), with page edits saved to `../config/theme_overrides.yaml`.

---

## 3. Weights → return contributions → the chart

This is the chain behind every stacked chart.

1. **Prices.** For the model portfolios and the watch list: the shared price store's [combined_close.parquet](../data/processed/price_store/combined_close.parquet), read for the console's tickers only (every watch-list ticker, every portfolio's holdings, SPY / QQQ / SMH / XLE) over its whole history. The newest `data/raw/market/console_prices_<stamp>.csv` (the console's *Refresh data* pull) only fills what the store lacks: tickers it does not carry, and days after its last full day. Each ticker carries its last close over the other market's trading days (US and London), within its own trading life. Without the store, the newest pull alone, falling back to `data/raw/market/portfolio_prices.csv`. For the personal portfolio: its own GBP price file (see §4). The **All** range starts on the first day the book on show can be priced: a model book's last-listed holding, or a recorded book's first recorded day.
2. **Weight matrix** (dates × tickers, beginning-of-day weights).
   - `constant_mix`: `drift_weights(rets, targets, rebalance)` in [../src/portutils/analysis/performance.py](../src/portutils/analysis/performance.py). It is recomputed for the window on every redraw and never saved. Leverage is kept: `hedge_sleeves` is about 1.6× gross.
   - `weight_path`: read from the stored CSV. These are **post-trade** weights, so they are shifted one day (`shift_weights=True`) before use.
3. **Return contributions.** `ReturnAttribution(weights, returns).run()` in the same file gives `cum_col` (per ticker) and `cum_grouped` (per theme), as cumulative percentage points of the window's starting value. Each contribution is weight × return × the previous day's wealth, so the legs add up exactly to the book total. **These are not stored either.** They are recomputed by `sleeve_figure` in [../src/portutils/console/chart.py](../src/portutils/console/chart.py) for the chosen window, which is what lets every date range start at 0. This is what the stacked bands are.
4. **Realised / unrealised mode.** [../src/portutils/console/pnl_split.py](../src/portutils/console/pnl_split.py) treats each change in the weight path as a trade at that day's close and books it at average cost. Realised plus unrealised equals each leg's contribution exactly (tested). It is also computed on the fly. For a model portfolio the trades are the ones its rebalancing implies; for the personal portfolio the watch list instead uses the real book ledger (§5). **The personal chart still uses the weight-path calculation, not actual execution-based P&L.**

   The real [book ledger](../data/processed/saved_portfolios/personal/book_ledger.csv) has one row per day of portfolio totals: realised/unrealised P&L, cost basis, market value and holding counts. The separate [day × ticker files live in the personal portfolio folder](../data/processed/saved_portfolios/personal/), with one row per day and one column per ticker. For example, [quantities.csv](../data/processed/saved_portfolios/personal/quantities.csv) holds units and [realised_gbp.csv](../data/processed/saved_portfolios/personal/realised_gbp.csv) holds cumulative realised P&L; the other files hold average cost, marks, values and unrealised P&L (§4). [orders.json](../data/processed/saved_portfolios/personal/orders.json) exists, with one reconstructed order per execution; [fills.csv](../data/processed/saved_portfolios/personal/fills.csv) joins on `order_id`. These orders are thin because the export contains executions, not the original submission history. See [the accounting guide](../src/portutils/portfolio/orders_fills_and_book.md).

### Which portfolios skip the weights

- **The put hedges** (⚙ → Put hedge, and the three built-in "with … put hedge" views) have **no weight matrix**. `put_hedge_overlay` in [../src/portutils/strategies/hedge_overlay.py](../src/portutils/strategies/hedge_overlay.py) runs the put rule (`PortfolioBudgetPutRule`) through the simulator on the underlying alone and returns the programme's P&L per unit of notional (`overlay`). The console turns that into a band in [../src/portutils/console/hedge.py](../src/portutils/console/hedge.py) and adds it on top of the book's legs. It runs from 2 Jan 2024 so every window opens with the hedge already in place. The result is held in memory only (`_HEDGE_RUNS` in `pages/portfolio.py`). The put prices are synthetic, from IBKR's ATM implied vol (`data/processed/iv_long_history.parquet`).
- **Compare mode and symbols added with ⊕** draw each instrument's own return line. No weights are involved: an instrument the book doesn't hold contributes nothing to it.
- **`transaction_history`** draws cash invested, not returns.

---

## 4. The personal portfolio

**Source:** your broker exports in [data/raw/portfolio history/](<../data/raw/portfolio history/>) (`*.csv`), one file per year from the account's opening (August 2022). They are never edited. Every derived file is in [data/processed/saved_portfolios/personal/](../data/processed/saved_portfolios/personal/), which is **gitignored**, like the exports.

**Rebuild** (run in this order when you add an export):

```
python -m pipelines.import_personal_history          # exports  -> transactions.csv
python -m pipelines.cache_personal_prices --alternate  # Yahoo closes (when new tickers appear)
python -m pipelines.rebuild_personal_portfolio       # holdings, weights, prices, ledger
```

| Step | Code |
|---|---|
| Import and audit | [../src/pipelines/import_personal_history.py](../src/pipelines/import_personal_history.py) → [../src/portutils/console/history.py](../src/portutils/console/history.py) |
| Yahoo price cache | [../src/pipelines/cache_personal_prices.py](../src/pipelines/cache_personal_prices.py) → `data/raw/market/personal_<stamp>/` |
| Rebuild | [../src/pipelines/rebuild_personal_portfolio.py](../src/pipelines/rebuild_personal_portfolio.py) → [../src/portutils/console/replay.py](../src/portutils/console/replay.py), [../src/portutils/console/broker_ledger.py](../src/portutils/console/broker_ledger.py) |

**Files in `data/processed/saved_portfolios/personal/`** (on your own computer only, not in this public repo):

| File | What it is |
|---|---|
| [transactions.csv](../data/processed/saved_portfolios/personal/transactions.csv) | every broker event, de-duplicated, with source file and row |
| [quantities.csv](../data/processed/saved_portfolios/personal/quantities.csv) | **units held**, day × ticker (replayed fills and splits) |
| [weights.csv](../data/processed/saved_portfolios/personal/weights.csv) | **the weight matrix**: each holding's share of the invested value, day × ticker (cash excluded) |
| [prices_gbp.csv](../data/processed/saved_portfolios/personal/prices_gbp.csv) | as-traded GBP closes (used to value the actual units) |
| [return_prices_gbp.csv](../data/processed/saved_portfolios/personal/return_prices_gbp.csv) | split-adjusted GBP closes (used for returns), plus SPY in GBP |
| [price_sources.csv](../data/processed/saved_portfolios/personal/price_sources.csv) | **where every price came from**, same shape as the prices |
| [values_gbp.csv](../data/processed/saved_portfolios/personal/values_gbp.csv), [portfolio_summary.csv](../data/processed/saved_portfolios/personal/portfolio_summary.csv) | GBP value per holding and in total |
| [corporate_splits.csv](../data/processed/saved_portfolios/personal/corporate_splits.csv) | splits the export lacks, added from the price source (DECK, PGY, SMCI) |
| [orders.json](../data/processed/saved_portfolios/personal/orders.json), [fills.csv](../data/processed/saved_portfolios/personal/fills.csv), [book_ledger.csv](../data/processed/saved_portfolios/personal/book_ledger.csv), [realised_gbp.csv](../data/processed/saved_portfolios/personal/realised_gbp.csv), [unrealised_gbp.csv](../data/processed/saved_portfolios/personal/unrealised_gbp.csv), [avg_cost_gbp.csv](../data/processed/saved_portfolios/personal/avg_cost_gbp.csv) | the order and book ledger (§5) |
| [import_report.json](../data/processed/saved_portfolios/personal/import_report.json), [rebuild_report.json](../data/processed/saved_portfolios/personal/rebuild_report.json) | what was found, what was assumed, every check |

### Price packets: one stored history per instrument

Every instrument the account has traded has a **price packet** at `data/processed/price_packets/<TICKER>.csv` (gitignored, because the list shows your holdings). It has one row per day and these columns:

| Column | What |
|---|---|
| `ibkr_close` | the IBKR part: daily closes from TWS, for the same listing (found by ISIN and currency) |
| `yahoo_close` | the Yahoo part, from the listing-checked Yahoo cache |
| `combined_close` | IBKR where IBKR has a close and passed the check, Yahoo for every other day |
| `source` | `ibkr` or `yahoo`, per day |

- [../src/pipelines/cache_ibkr_personal.py](../src/pipelines/cache_ibkr_personal.py) builds the packets. Run `python -m pipelines.cache_ibkr_personal` with TWS running, or add `--packets` to rebuild them from the stored pulls without TWS.
- `data/processed/price_packets/manifest.json` records, for each ticker:
  - the IBKR listing (conId, exchange, currency) and the Yahoo listing;
  - the unit factor (some London listings are in pence at IBKR, pounds at Yahoo);
  - the median and maximum gap between the two sources;
  - the days taken from each source, or why IBKR was rejected.
- The raw IBKR bars stay as pulled in `data/raw/market/ibkr_personal_<stamp>/`, and the raw Yahoo bars in `data/raw/market/personal_<stamp>/`. Raw data is append-only: each pull is a new folder.
- Both sources are split-adjusted closes in the broker's quote units.

**Price sources, in order** (recorded per price in `price_sources.csv`):

1. **ibkr**: the packet's IBKR part, used where it agrees with Yahoo within 1% (median). Without a packet: the TWS closes already in the repo (`console_prices_*.csv`, and `data/processed/prices_long_history.parquet` for SPY/QQQ/SMH), for the same plain US listing only. Either way, a ticker clash such as `L` (Loews at IBKR, Loblaw in your account) can never swap instruments.
2. **yahoo**: the listing-checked cache: right exchange and currency, and the close must match your own fill prices in scale.
3. **execution**: AIRC, ATVI and VWESQ (delisted) and ATKR (Yahoo returns one bar) are marked at your own latest fill price while held.
4. **stale**: ALAG's last close is carried over its November gap.

---

## 5. Orders and the book: the project's standard records

An order records intent, a fill records what traded, and the book records the resulting holdings and P&L. For the full chain, both ledger layouts and where the code is reused, see [Orders, fills and the book](../src/portutils/portfolio/orders_fills_and_book.md).

**Book, position and ledger.** `Position` (one symbol) and `Book` (all positions) are Python objects in memory, not files. The book is the current state, changed in place by each fill, so it is always a snapshot of now. The ledger is the saved record: one row per bar (one per day for the personal portfolio) of what the book looked like then. [More detail](../src/portutils/portfolio/orders_fills_and_book.md#position-book-and-the-ledger-are-different-kinds-of-thing).

**No orders file is updated over time.** Each order's `history` is append-only, so a single final file already holds the full timeline, and the orders as of any date are that file with later events ignored. Today the personal [orders.json](../data/processed/saved_portfolios/personal/orders.json) is rebuilt in full on each rebuild, with one `EXECUTION` event per order, because the broker export has no submissions, partial fills or cancellations to record. The `kts.py` replay writes `Submitted` and `Filled` events at the end of each run. The simulator and the live rebalancer keep no `Order` records at all, and saving live order events as they happen is not built yet. [Why, source by source](../src/portutils/portfolio/orders_fills_and_book.md#no-orders-file-is-updated-as-time-passes).

**What is saved, and what a chart needs.** How to read each column of `book_ledger.csv`, the three things called a ledger, which runs save their fills and ledgers to disk, and which files a chart needs: [section 6 of the accounting guide](../src/portutils/portfolio/orders_fills_and_book.md#6-what-is-saved-and-what-a-chart-needs).

**Which % is shown.** By default, the return on start value: P&L over what the book was worth at the window's start. For the personal and paper portfolios a grey "Money put in" band sits beneath the returns, with a dotted "Change in value" line, so the chart explains the whole change ("£4,133 larger: £2,423 put in, £1,710 returns") and splits the returns by theme or ticker. Money-weighted (Trading 212's "rate of return"; the title also shows the exact rate) and time-weighted are on the selector beside the units buttons, and "P&L £" shows the same attribution in pounds. "Value £" and "Value $" show what each theme or ticker is worth instead, and the bands add up to the holdings value. Under "More", "Trades: all" marks every trade and "Cash movements" marks deposits and withdrawals, with total purchases and sales waiting in the legend. All markers sit on the total line. Click a theme's "buys" or "sells" to hide those alone. The "All series" box lists the series under one date, and resting on a marker shows only that day's visible trades. Model books show the selector too, and their three bases agree because no money moves in or out. The realised / unrealised chart comes from actual fills, so a ticker realises nothing unless it was sold. The copper example and the formulas are in [Returns and return attribution](../src/portutils/analysis/returns_and_attribution.md).

**The record types** (all in `src/portutils/portfolio/`):

- [fills.py](../src/portutils/portfolio/fills.py)
  - `Fill`: one execution (order id, time, side, quantity, price, symbol, source).
  - `Order`: one order's life. `Order.to_dict()` gives the standard JSON shape: `metadata` (id, contract, action, type, quantity, limit price, rationale), `state` (status, filled quantity, average fill price), and `history` (an append-only list of events).
- [book.py](../src/portutils/portfolio/book.py): `Book` / `Position`. `Position.apply_fill` is the **only** place realised P&L, units and average cost change, for simulated, replayed and live fills alike. Unrealised P&L is always recomputed from a mark, never stored as authoritative.
- [ledger.py](../src/portutils/portfolio/ledger.py): `StateLedger`, one accounting row per bar.

**Where orders are stored:**

| Orders | File | Written by |
|---|---|---|
| The schema example | [../orders/dummy_orders.json](../orders/dummy_orders.json) (explained in [../orders/dummy_orders.md](../orders/dummy_orders.md)) | by hand |
| Replay / simulation (kts) | [../orders/replay_orders.json](../orders/replay_orders.json), [../orders/replay_state.json](../orders/replay_state.json) | `export_orders_json` in [../orders/kts.py](../orders/kts.py) |
| Live rebalance submissions | `data/outputs/live/orders_<stamp>.csv` (`_dryrun` when nothing was sent) | [../src/pipelines/rebalance_live.py](../src/pipelines/rebalance_live.py) |
| **Your broker history** | [orders.json](../data/processed/saved_portfolios/personal/orders.json) (gitignored) | [../src/pipelines/rebuild_personal_portfolio.py](../src/pipelines/rebuild_personal_portfolio.py) |
| Suggested orders on the console | `data/outputs/live/suggested_<date>.json`, the daily run of [suggest_orders.py](../src/pipelines/suggest_orders.py); [demo/suggested_orders.yaml](demo/suggested_orders.yaml) only before the first run | each daily run |
| Paper account orders, fills and daily book | [data/processed/saved_portfolios/paper/](../data/processed/saved_portfolios/paper/) (`orders.json` append-only, `fills.csv`, the day x instrument files) | each run of [paper_order_log.py](../src/pipelines/paper_order_log.py) or the daily rebalance |

**Your broker history as orders and a book** ([broker_ledger.py](../src/portutils/console/broker_ledger.py)):

- **[orders.json](../data/processed/saved_portfolios/personal/orders.json).** An envelope (`schema_version`, `account`, `base_currency` GBP, `orders`) holding one `Order.to_dict()` per execution, numbered 1… in time order.
  - Each order keeps the export's own execution ID, file and row under `source`.
  - The export records executions only, so submission time, limit price, time-in-force and rationale are **null**, never invented. Each history holds a single `EXECUTION` event.
- **[fills.csv](../data/processed/saved_portfolios/personal/fills.csv).** One row per fill, joined to orders by `order_id`, with its GBP price and the realised P&L it booked.
- **[book_ledger.csv](../data/processed/saved_portfolios/personal/book_ledger.csv)** has one row per day of **portfolio totals**, not columns per position: `Date`, `Realised P&L (GBP)`, `Unrealised P&L (GBP)`, `Cost basis (GBP)`, `Market value (GBP)`, `Holdings`, `Unmarked holdings`. The six day × ticker matrices in the [personal portfolio folder](../data/processed/saved_portfolios/personal/), including [quantities.csv](../data/processed/saved_portfolios/personal/quantities.csv) and [realised_gbp.csv](../data/processed/saved_portfolios/personal/realised_gbp.csv), (`quantities`, `avg_cost_gbp`, `prices_gbp`, `values_gbp`, `realised_gbp`, `unrealised_gbp`) provide the per-position detail. Read the same date and ticker across them for units, entry price, mark, value and both kinds of P&L. These come from every fill run through `Book` at GBP **average cost**.
  - A buy's GBP price includes the FX fee and stamp duty; a sale's is net of them.
  - Splits scale units and cost and realise nothing.
  - The watch list's Realised / Unrealised columns for the personal portfolio come from here: the change over the list's date window.

**Checks the rebuild runs:**

- The book's market value equals the holdings valuation on every day.
- Market value − cost = unrealised.
- No sale exceeds the units held: the history starts at the account's opening, so nothing is assumed.

---

## 6. What is not modelled yet

- **Cash, dividends and interest are left out of returns.** The personal chart is a holdings-weighted price return, and the realised P&L is trading P&L only.
- **IBKR history covers only what has been pulled from TWS** (US listings for 2025–26, plus SPY/QQQ/SMH). Everything else uses Yahoo, labelled as such.
- **Order intentions are incomplete.** The Trades tab and chart markers use actual executions; the export cannot recover original submissions, partial-fill grouping or rationale. The [10-06 plan](../.paul/phases/10-deployment-web-app/10-06-PLAN.md) predates the implemented orders JSON, ledger and markers; it is background scope, not a current feature checklist.

## 7. The daily paper rebalance and the suggested-orders panel

**What it aims for.** The target book in [config/target_books.yaml](../config/target_books.yaml): your Trading 212 pie (35 holdings, from your screenshots of 7 December 2026), each at its pie weight x 0.95, plus a put hedge. The hedge is a premium budget of 5% a year, spent a quarter at a time at each roll and split 1 / 2 / 2 across SPY, QQQ and SMH puts at the listed strike nearest 0.85 x spot, on the first quarterly expiry more than 30 days away. The puts are held until the next roll, not rebalanced daily. Each Trading 212 ticker is mapped to one IBKR listing in [config/contract_map.yaml](../config/contract_map.yaml) (15 of them are quoted in pence, which the map records).

**When it runs and sends.** While the console is open, a daily run starts when the console starts and again every day at 18:00 London. If paper TWS is reachable, it sends each order as a market order with no wait: it executes at once while its market is open (the US puts in New York hours) and at the next open while it is closed (the London ETFs in the evening). Each run works in a rebalance session (see below). A second run on the same day works in today's daily session: rows it already sent are never sent again, and every working order counts towards the start weights, so nothing is doubled. With TWS closed, nothing is sent and the panel says "not sent: TWS not connected". Only the paper account trades. To run it by hand: `python src/pipelines/suggest_orders.py --send`.

**The panel (plan 10-10).** Each rebalance is a session, and the menu at the right of the toolbar switches between them ("7 Dec 2026 · 18:00 daily", "7 Dec 2026 · 19:20 manual", the day before, and so on). The table has a row for every instrument with a target, a holding or a working order, including those that need no order. The toolbar reads:

- **Edit** opens the editor (below);
- **Refresh** recomputes the open session against the account: start and end weights, targets and reasons. Nothing is sent, and rows already sent keep their state;
- **Send selected orders now** sends the ticked rows that have an order and have not been sent. Every row is ticked by default, with All / None in the tick-box column's header;
- **New rebalance** starts a new session from the account now. The open one is kept as it is.

Each row also has its own **Send now** button, between Target wgt and Fires. Once the row is sent, the button fades to "Sent already". A rejected order's row can be sent again from it. The Instrument column shows the symbol and its full name, with the full name in the tooltip.

**Start wgt counts the working orders.** It is the weight the instrument would have if every working order at IBKR filled at the latest price, so a second rebalance in a day trades only what is still missing. Where the two differ, a small circled "!" says what is held now, e.g. "If the open orders fill: 1.86%. Held now: 2.00%. Working: sell 120".

**End wgt explains itself.** Where it is not the target, a circled "!" says why. A change below the minimum turnover (0.10%) is not traded. One above the maximum turnover (10%) is capped to it. Whole-share rounding can also move it. Both limits are in [config/target_books.yaml](../config/target_books.yaml).

**The State pop-up.** Hovering a row's State gives IBKR's message as received, what it means and what to do. The explanations are in [ib_messages.py](../src/portutils/console/ib_messages.py).

The reason column says "'The Markets' podcast, 'Bloomberg Surveillance' podcast" for every pie holding and "Own research" for the puts. Edit opens an editor:

- each row's input is the % of the book after rebalancing; deleting a row cancels it (target 0);
- any watch-list ticker can be added; a ticker with no IBKR mapping yet is looked up when the run sends it;
- the line under the table says how much weight is left to allocate or by how much it is over, counting the 5% kept for the puts and cash; Save and Execute now work only at 100%;
- **Save** sends the edited targets in the open session;
- **Execute now** sends the rows you changed (all rows if none changed) at once, cancelling their working orders first. After today's rebalance has filled, a raised target buys only the difference.

Edits stick for the rest of that day, so the 18:00 run does not undo them; the next day starts from the pie again.

**The record.** Every order the run sends, and every status and fill IBKR reports, is added to the paper order log ([orders_fills_and_book.md](../src/portutils/portfolio/orders_fills_and_book.md#no-orders-file-is-updated-as-time-passes)), and a snapshot of the paper book is added each day. "Paper portfolio" in the portfolio picker reads those files like the personal portfolio. IBKR only serves executions since midnight, so a fill is captured only on a day the run or `paper_order_log.py` runs.

