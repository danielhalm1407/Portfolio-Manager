# PAUL Session Handoff

**Session:** 2026-12-06 evening to 2026-12-07 ~13:00
**Phase:** 10 (Deployment, web app: the local portfolio console), plus the personal-history ledger
**Everything is uncommitted** (memory: leave work uncommitted unless asked).

Run the console: Start menu → **Portfolio console**, or `python app/start_console.py`
(stop: `python app/stop_console.py`). How the app, portfolios, weights, contributions and orders fit
together is in [app/app.md](../app/app.md); the orders convention is
[app.md §5](../app/app.md#5-orders-and-the-book-the-projects-standard-records).

---

## What was built this session (all working, tests green unless noted)

**Console UI**
- **Put hedge** (10-05, partly applied): `portutils/console/hedge.py`. The gold band is in the
  stack. Three built-in views, "hedge_sleeves with SPY / QQQ / SMH put hedge". The controls are in
  the ⚙ strategy panel.
- **Chart controls:** compact, and folded by "Controls ▴/▾". The legend is switched by "Legend ▴/▾".
  Chart text is smaller and axis titles are in Title Case.
- **Realised / unrealised chart mode:** `portutils/console/pnl_split.py`, average cost on the weight
  path's implied trades. Realised and unrealised add up to each leg's contribution exactly (tested).
- **Pop-out:** Expand opens the live `/chart` page, linked both ways through `localStorage`
  (`assets/console_sync.js` with `_apply_sync`).
- **Watch list:**
  - ticker-level hide and show;
  - a ⋮ menu (On chart / Realised / Unrealised / Trades), now one floating popover, `#row-pop`;
  - Collapse all;
  - row filters inside ☰;
  - Weight column text coloured from white to blue by size.
- **Units:** for the personal portfolio, % / Value £ / Value $ / Index (the separate "Price return /
  Holdings value" switch is gone).
- **Navigation:** tabs styled as tabs, and the top bar folded into the nav line.
- **Start/stop:** `app/start_console.py`, `app/stop_console.py`, `app/install_shortcuts.py`. The
  Start-menu and desktop shortcuts are installed.

**Personal portfolio from inception (31 Aug 2022)**
- 1,149 executions, 161 tickers, no opening gaps.
- Splits the broker export lacks (DECK 6:1, SMCI 10:1, PGY 1:12) are added from Yahoo's
  corporate-action records. Each is confirmed by the units later sold.
- `portutils/console/broker_ledger.py`:
  - `orders.json`: `Order.to_dict()` per execution; unknown fields stay null;
  - `fills.csv`;
  - a Book-replayed GBP average-cost ledger: `book_ledger.csv`, `realised_gbp.csv`,
    `unrealised_gbp.csv`, `avg_cost_gbp.csv`.
  - Market value reconciles to the holdings valuation every day.
- Realised **+£3,494**, unrealised **−£536**, value **£17,811.58** (4 Dec 2026).
- The watch list's personal Realised / Unrealised columns come from the ledger (change over the
  list window).

**IBKR price packets** (`src/pipelines/cache_ibkr_personal.py`)
- Raw IBKR daily bars: `data/raw/market/ibkr_personal_20261207_122148/`. 144 of 161 instruments
  resolved by ISIN and currency on the listing you traded.
- Packets, one per instrument: `data/processed/price_packets/<TICKER>.csv`, with columns
  `ibkr_close`, `yahoo_close`, `combined_close`, `source`. Their `manifest.json` records, per
  ticker: the listing, the unit factor, the gaps and the days from each source.
- Results:
  - IBKR is used for 142 instruments.
  - It is rejected for 2: ENVX (28% gap, a different listing) and TRI (1.6% gap, Yahoo adjusts for
    a 2023 capital return).
  - 17 have no IBKR listing.
- The rebuild uses the packets. Held days: IBKR 28,866, Yahoo 2,401, own-fill marks 1,139 (AIRC,
  ATKR, ATVI, VWESQ). ALAG's gap is now filled by IBKR.
- `--resume` continues an interrupted pull; `--packets` rebuilds the packets without TWS.
- The packets are gitignored (they list your holdings).

**Rebuild order:** `pipelines.import_personal_history` → `cache_personal_prices --alternate` (new
tickers only) → `cache_ibkr_personal` (TWS on) → `rebuild_personal_portfolio`.

---

## Open items, in priority order

1. **Trade blotter / trade markers** (the user's top ask; see the bottom of this file for status).
2. **Tick responsiveness.**
   - Fixed: the root bug (the book's tickers were the window's first-day weights, so 89 of 101
     personal tickers ignored their ticks); pattern-id removal; the list no longer re-renders on a
     tick; theme and name caches; empty band halves skipped.
   - Remaining: about 3–4 s from click to chart change, measured in an automated tab. Server
     callbacks queue (about 13 per click). The next steps would be to merge the `wl-click` handlers
     into one callback, and to make the chart callback cheaper for the personal "By ticker" view
     (about 2.7 s for about 80 legs, mostly Plotly object construction; consider returning a
     dict figure).
3. **Personal Realised / unrealised chart** still uses the weight-path split; only the watch list
   uses the real ledger. Next: draw `realised_gbp.csv` / `unrealised_gbp.csv` as % of the window's
   starting value.
4. **10-05 remainder:** `config/hedge_book.yaml`, multi-leg split, real listed-put marks, per-leg
   driver breakdown. Logged in STATE as deviations.
5. Old `app/assets/chart_window.html/.js` are unused; ask before deleting.
6. Checkpoints still open: 10-02.1 / 10-02.2 human-verify, then UNIFY; 13-04 human-verify, then
   UNIFY; 10-05 checkpoint.
7. A browser tab left open on the old page version raises `KeyError` callback errors on the server.
   Reloading the tab fixes it.

---

## Key files

| Area | Files |
|---|---|
| Console page | `app/pages/portfolio.py`, `app/console_data.py`, `app/components/watchlist.py` |
| Browser JS | `app/assets/console_sync.js` (sync, legend pairs, clicks, ticks), `console_chart_layout.js`, `console_cols.js` |
| Pure maths | `src/portutils/console/{chart,pnl_split,hedge,views,portfolios,broker_ledger,replay,history}.py` |
| Pipelines | `src/pipelines/{import_personal_history,cache_personal_prices,cache_ibkr_personal,rebuild_personal_portfolio}.py` |
| Tests | `tests/test_console*.py`, `tests/test_broker_ledger.py`, `tests/test_personal_*.py` |
| Docs | `app/app.md` |

Suite at the last full run: 391 passed, 1 known failure (`ARM_LIVE`). Console tests since then:
53 passed.

*Handoff created 2026-12-07.*

---

## Trade blotter: status at session end (DONE, verified offline)

- **Trades tab** (under the chart) is now a blotter built from the ledger's `fills.csv`:
  Date, Side, Ticker, Name, Units, Price, Ccy, Value (GBP), Realised (GBP), newest first.
  - It lists the tickers whose **Trades** switch is on in the watch list's ⋮ menu (all tickers
    when none is), within the chart's date window.
  - A summary line gives fills, bought £, sold £ and realised £. Code: `_recorded_trades` in
    `app/pages/portfolio.py`.
- **Chart markers** (`_add_trade_markers`): triangles, green for buys and red for sells, sized by
  GBP value, on the realised-total line (or the book total / holdings value). Each hover shows the
  ticker, name, units, price, £ value and realised £.
- **Check** (personal portfolio, Metals, whole history): 84 fills, bought £15,878, sold £17,903,
  realised **+£3,204.80**; 48 buy and 36 sell markers. Sample hover: "20 Oct 2025 · SELL GOLD …
  8 units @ 145.00 EUR · £1,006 · realised £+48.40".
- **To use it:** pick the Personal portfolio view, open a theme's ⋮, switch on **Trades**, then
  open the **Trades** tab.
- **Not yet checked by hand in the browser** (the automated Chrome tab was being put to sleep).
