# Handoff 2026-12-07: orders, fills and book-ledger docs for the console

Written for: an agent (Codex) taking over mid-task in the Portfolio-Manager repo. Read this file,
then the repo's `CLAUDE.md` (conventions: keep every existing comment, British spelling, relative
links in Markdown, leave all work uncommitted).

---

## 1. The user's last request (verbatim intent)

> In `app/app.md`, put **embedded links** to the files where my personal portfolio's **raw data**
> is and where its **processed data** is, and in particular around the **realised / unrealised
> mode**, where I can see the **book ledger** and the **JSON of orders**. There should be a JSON of
> orders; if not, explain why, because the design was meant to track an order, then the fills
> that made the trades, which ultimately gave the P&L.
>
> What does a book ledger record? Each row is a point in time, with several columns per position
> (units, entry price, current market price, mark-to-market value, realised, unrealised)?
>
> Add a **high-level summary in app.md of what the real book ledger contains**, and **link to a
> Markdown file with more detail** on how orders and fills are stored, how fills become trades, and
> how the accounting is tracked, including where else it is referenced. If no such dedicated file
> exists, create one, and link it from `app/app.md`.

## 2. Facts established (verified against the files)

- **`orders.json` exists:** `data/processed/saved_portfolios/personal/orders.json` (gitignored).
  Shape: `Order.to_dict()` (same as `orders/dummy_orders.json`) in an envelope
  (`schema_version`, `account`, `base_currency: GBP`, `source`, `record_format`, `unknown_fields`,
  `orders`). One order per broker execution, numbered 1.. in time order. Each order has a
  single `EXECUTION` event in `history`. Submission time, limit price, tif, rationale are null,
  because the broker exports record executions only. The export's execution ID, file and row are
  kept under `source`. Built by `build_orders` in `src/portutils/console/broker_ledger.py`.
- **`fills.csv`** (same folder): `order_id, ts, symbol, side, qty, price, price_currency,
  price_gbp, realised_gbp, execution_id, source`. It joins to `orders.json` on `order_id`, and
  `realised_gbp` is the P&L each fill booked.
- **`book_ledger.csv` is TOTALS ONLY, not per position:** columns `Date, Realised P&L (GBP),
  Unrealised P&L (GBP), Cost basis (GBP), Market value (GBP), Holdings, Unmarked holdings`, one row
  per day.
- **Per-position data is in separate day x ticker matrices** (161 tickers, so one wide file would
  be impractical): `quantities.csv` (units), `avg_cost_gbp.csv`, `prices_gbp.csv` (the mark),
  `values_gbp.csv`, `realised_gbp.csv` (cumulative), `unrealised_gbp.csv`. All come from
  `replay_book` in `broker_ledger.py`, which runs every fill through `Book` at GBP average cost.
- **The generic `StateLedger`** (`src/portutils/portfolio/ledger.py`, used by the simulator and
  `orders/kts.py`) IS one wide row per bar with several columns per symbol: `<SYM>_position,
  _avg_entry_price, _entry_cost, _last_price, _mark_value, _unrealised_pnl, _realised_pnl,
  _total_pnl, _closed_units`, plus `TOTAL_*`. On the single-asset kts path the prefix is dropped
  (see `orders/replay_state.json`).
- Raw data: `data/raw/portfolio history/*.csv` (5 yearly broker exports, never edited; the folder
  name has a space, so link it as `<../data/raw/portfolio history/>` from `app/`).
- Live rebalance orders: `outputs/live/orders_<stamp>.csv` (`_dryrun` suffix when nothing sent).
- Accounting rules: `Position.apply_fill` in `src/portutils/portfolio/book.py` is the only place
  units, average cost and realised P&L change.

## 3. Done in this step

- **Created** `src/portutils/portfolio/orders_fills_and_book.md`: the four records (Order, Fill,
  Position/Book, StateLedger), the order -> fill -> book -> mark -> ledger chain, both ledger
  shapes, where orders and fills are stored per source, the personal `orders.json` / `fills.csv`
  explanation, and where the records are used.

## 4. Still to do (in order)

**Completed 7 December 2026:** all four documentation tasks below are now implemented. Start at [the personal portfolio overview](../app/app.md#start-here-your-personal-portfolio). It separates the working portfolio overview and stored accounting from unfinished chart integration and optional research/execution tools. The accounting guide is linked from both READMEs. Local data checks confirmed 1,149 orders/fills, 161 ticker columns and the seven-column daily totals file. Relative file links and heading anchors were checked from each document's folder.

**Correction to the earlier context:** chart trade markers already exist in `app/pages/portfolio.py::_add_trade_markers`. The documentation now reflects that. The personal realised/unrealised chart still uses the weight-path split; connecting it to the actual ledger remains unfinished. This completion covers documentation, not that runtime change. All work remains uncommitted. The original task list is retained below for reference.

1. **Two small fixes in the new doc** (an edit was interrupted and did NOT apply):
   - replace "The personal book has around 150 tickers" with "The personal book has 161 tickers";
   - after "So yes: each row is a point in time, and each position has several columns." add: "On
     the single-asset path (`kts.py`, one instrument) the prefix is dropped, so the columns are
     plain `position`, `avg_entry_price` and so on, as in `replay_state.json`."
2. **Edit `app/app.md`:**
   - §4 "The personal portfolio": make the raw-export folder and the processed folder clickable
     links (`<../data/raw/portfolio history/>`, `../data/processed/saved_portfolios/personal/`),
     and link each file in the files table to its path in that folder.
   - §3 step 4 "Realised / unrealised mode" and §5: add a short, high-level summary of what the
     real book ledger contains (totals file plus the per-ticker matrices, as in §2 above), state
     that `orders.json` exists and why its orders are thin (executions only), and link
     `orders.json`, `fills.csv`, `book_ledger.csv` and the new doc
     `../src/portutils/portfolio/orders_fills_and_book.md`.
   - Fix stale text at §3 step 2: "`hedge_sleeves` is about 1.8× gross" should be **1.6×** (KMLM
     was set to 0.30 earlier today).
3. **Link the new doc from** `src/portutils/portfolio/README.md` (modules table or the ledger
   section) and from `orders/README.md`, so it is discoverable.
4. **Verify links** resolve from each file's own folder (adapt the check in `CLAUDE.md` > Plans;
   gitignored files exist locally, so they should resolve).

**Follow-up, 7 December 2026 (Claude):** answered the questions on book versus ledger and on order files over time. `orders_fills_and_book.md` gained two subsections, "Position, Book and the ledger are different kinds of thing" and "No orders file is updated as time passes" (a source-by-source table and the reasons), and `app/app.md` §5 gained a short summary that links to both. Codex's `~/.codex/hooks.json` gained a `PermissionRequest` hook that plays the Claude "needs you" sound (`play-notify.ps1 -Event PermissionRequest`).

## 5. Earlier work today (all uncommitted, already verified; context only)

- `research/rebalance_realisation.{py,md}` moved to `research/rebalancing/` (git mv); all
  README links and path strings updated; `research/README.md` table fixed and a
  "hedge_sleeves.py vs rebalance_realisation.py" comparison added.
- New `research/themes/hedge_sleeves.md`. Repo-root lookup (walk up to `pyproject.toml`) in both
  cell scripts, fixing a stale-`__file__` path bug in the shared interactive kernel.
- `hedge_sleeves` book: KMLM 0.30 everywhere (script, legend, `config/asset_universe.yaml`,
  docs); CPER and DBB legends 5% each. The `spy_kmlm` book (SPY 60 / KMLM 40) is separate and
  unchanged.
- Order gates removed at the user's direction: `ARM_LIVE`, `ARM_SMOKE`, `--i-know-this-is-real`,
  `--allow-sending`. Replaced by `check_account_allowed` in `src/pipelines/rebalance_live.py`:
  paper accounts (`DU` prefix, checked on the account TWS reports via `app.managed_accounts`)
  always trade; a real account only from files listed in `live_trading.real_account_files` in
  `config/settings.yaml` (empty). Tests updated; full suite 395 passed.
- Open question for the user: root `README.md` says "283 tests" (now 395); left as is because
  that prose is in the user's voice.

## 6. User preferences to respect

- Fix every README (root included) whenever files move.
- Prose in `README.md`, `research/site/*.md` and `research/put_option_hedging/*.md` is in the
  user's own voice (see `.claude/skills/publish-writing-style/STYLE.md`); change only what is
  needed. `app/app.md` and the new doc are internal docs, normal plain style.
- Do not commit or push.
