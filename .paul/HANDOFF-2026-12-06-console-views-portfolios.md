# PAUL Session Handoff

**Session:** 2026-12-06, ~15:00 to ~19:00
**Phase:** 10 — Deployment, web app (Track B, the local portfolio console)
**Context:** The console front end was planned, built and closed (10-02) after four rounds of
checkpoint feedback. Two follow-on plans (10-02.1 views/compare/markers, 10-02.2 portfolio library
and strategy settings) were planned, approved and applied in the same session; both sit at their
human-verify checkpoint.

---

## Session Accomplishments

- **10-02 planned, applied, checkpointed four times, and UNIFIED** (`10-02-SUMMARY.md`; AC-1 to AC-11).
  The console runs at `127.0.0.1:8050` with debug off: `python app/main.py`.
- **Chart (top left):** stacked return attribution by default (the hedge_sleeves.py `stack_split_sign`
  picture, rebuilt on a real date axis). Modes are Stacked / Lines / Compare. Grouping is by theme or
  by ticker (shades of the theme colour). Units are % / $ / Index. There is a series picker, range
  buttons, two single-date pickers (each opens on its own month), and a date slider. Hover values
  are pre-formatted in Python.
- **Watch list (right):** portfolio overview plus collapsible theme groups. Columns: TR, Realised,
  Unrealised, Max DD, Peak, Weight, Value, Last, Theme, Sub-theme. Each has a ⋮ menu (sort,
  Excel-style min/max or "contains" filter, per-column units %↔$, hide) and resizes by dragging the
  header edge. There is a column chooser (☰), a quick filter, and a draggable splitter. Columns drop
  from the right as the panel narrows (CSS container queries). Theme colours are editable from the
  🎨 menu. Tickers can be re-themed by clicking the theme cell or dragging the row onto a group.
  A "match chart period" switch links the list's period to the chart's.
- **Suggested orders (bottom):** dummy rows from `app/demo/suggested_orders.yaml` (including
  `ES Dec18'26 7300 P`), hover cards, and a `/reasoning/<id>` page with sources. Trades and Orders
  tabs are placeholders.
- **Refresh data ▾:** pick a date range (default 1 Jan of last year → today). Pulls US symbols from
  TWS into new stamped files `data/raw/market/console_prices_*.csv`. Live pull verified:
  2025-01-02 → 2026-12-04, 483 bars, 22 symbols.
- **10-02.1 (applied, at checkpoint):**
  - A TradingView-style header: ⊕ compare/add symbol top left; view menu "<name> ▾" and ⚙ top right.
  - Saved views in `config/console_views.yaml`. The default view lives in code and is protected:
    Save, Rename and Delete are disabled on it; "Save as" is the only way to keep edits.
  - A "modified ●" marker for unsaved edits.
  - New view from scratch, or from a portfolio, or as a new equal-weight portfolio.
  - Compare mode.
  - ✓/+ markers (a green circle with a white tick when on the chart, a "+" circle when not), drawn
    as SVG so they sit centred with straight strokes and rounded ends.
  - Added instruments are drawn as dotted LINES, never bands.
  - Clicking a symbol name focuses the chart on it, with "← back".
- **10-02.2 (applied, at checkpoint):**
  - `drift_weights` in `analysis/performance.py`: buy-and-hold / D / ME / QE / YE. Leverage is kept,
    and it matches `simulate_weights` exactly for equal QE targets.
  - `portutils/console/portfolios.py`: constant-mix and weight-path portfolios, a validating loader,
    and an equal-weight constructor.
  - The library = asset_universe `portfolios:` (built-in) + `config/console_portfolios.yaml` (user).
  - Each view names its portfolio, and the watch list values that portfolio.
  - ⚙ Strategy panel: edit weights, add or remove instruments, choose the rebalance, Run (an unsaved
    counterfactual, labelled), Reset, and Save as portfolio. A weight path is read-only.
- **Tests:** `tests/test_console.py` has 31 tests. Full suite: 345 passed, plus the 1 known
  `ARM_LIVE` failure.

---

## Decisions Made

| Decision | Rationale | Impact |
|----------|-----------|--------|
| Themes live in `config/themes.yaml`, separate from asset_universe `sleeve` | `sleeve` feeds existing attribution studies; re-theming in the console must not move a study's numbers | Page edits go to machine-written `config/theme_overrides.yaml` (tickers + colours) |
| Theme layout set by the user | Benchmarks (grey) · Global & quality (green) · Hyperscalers & broad tech (dark blue) · AI enablers (light blue, semis) · EM (pink) · Financials · Energy · Metals (orange) · Materials (bright yellow, XLB watch line) · Diversifiers (faint green) | AINF placed under AI enablers on a guess (still VERIFY) |
| Stacked attribution rebuilt natively, not via `make_level_figure` | That figure plots on an integer row axis (STATE's deferred plotting issue); a re-periodable chart needs a date axis | `chart.py` owns `stack_split_sign` |
| Units are per column, not global | User request; a P&L column and a price column cannot share one unit switch | `display_value()` serves cells AND filters, so the two cannot disagree |
| Added (unheld) instruments draw as lines, never bands | A band means "contribution to this book"; an unheld instrument contributes nothing | Overlays and Compare mode |
| The default view is defined in code and never written to disk | So it can never be overwritten or deleted; edits are "Save as" only | `views.py` `DEFAULT_VIEW` |
| Built-in portfolios default to rebalance "D" (constant mix) | It reproduces the pre-10-02.2 demo chart exactly; switching nothing changes nothing | Quarterly etc. are opt-in per portfolio |
| Counterfactuals never touch disk until "Save as portfolio" | The saved portfolio must stay the reference | `cf` Store |
| Open-view buttons keyed by position, not name | Dash dropped the n_clicks of a pattern id containing "—" (measured: arrived as None) | Avoid non-ASCII in pattern-matching ids |
| Compare-mode "$" = gain on the $1M notional (plan said "$1 at start") | Consistent with the other modes | Logged deviation for 10-02.1 UNIFY |
| Refresh pulls US symbols only | BARC, HSBA, 5MVL, AINF, CSPX need contract specs | They show "—" until the live-account feed |

---

## Gap Analysis with Decisions

### 10-02.1 / 10-02.2 human-verify checkpoint
**Status:** OPEN — the user had not yet said "approved" when the session ended
**Notes:** On approval, UNIFY both: write `10-02.1-SUMMARY.md` and `10-02.2-SUMMARY.md`, tick
ROADMAP, update the ledger. Deviations to log: the em-dash id bug, series reset on portfolio change,
the squashed dropdown, compare-$ semantics, the SVG icons.
**Reference:** `@.paul/phases/10-deployment-web-app/10-02.1-PLAN.md`, `@.../10-02.2-PLAN.md`

### Personal portfolio (weight-path file)
**Status:** CREATE (user's stated next intent: "my personal portfolio that I'm going to ask you to churn through later")
**Notes:** The entry type exists: `{weights_file: path}` in `config/console_portfolios.yaml`, a CSV
with a Date column plus one column per ticker. The weights are read as post-trade, so they are
shifted one bar. The loader and the read-only strategy display are built; no real file has been
loaded on the page yet.
**Reference:** `@src/portutils/console/portfolios.py`, `@app/console_data.py` (`load_weight_file`)

### Test artefacts left in config
**Status:** INTENTIONAL (kept as examples; user may delete)
**Notes:** Views "Tech overlay" and "Tech and gas EW"; portfolios "HS low KMLM" and "Tech and gas EW".

### hedge_sleeves.py has broken code
**Status:** DEFER (user: "I'll touch upon that later")
**Notes:** The console never imports it; it only reads its symbols and colours. 13-04 also plans to
MOVE it to `research/themes/hedge_sleeves.py` and update path strings in the 10-02 plan and `app/`
comments.

### Known small gaps
**Status:** DEFER
- "Hide column" from a ⋮ menu is not persisted (Dash persistence records user edits only)
- The slider redraws on release, not while dragging
- Non-US lines are missing from Refresh
- Trades and Orders tabs are placeholders (feeds: order CSVs + today's `reqExecutions`;
  `get_open_orders_data(all_clients=True)`)

---

## Open Questions

- Does a real mouse drag on the date slider and on the watch-list rows behave? (Automation cannot
  produce native drag events; both were verified another way.)
- What does AINF actually hold? (Placed under AI enablers.)
- Should "Hide column" from ⋮ persist? That needs the column list moved into its own local Store.

---

## Reference Files for Next Session

```
@.paul/STATE.md
@.paul/phases/10-deployment-web-app/10-02-SUMMARY.md
@.paul/phases/10-deployment-web-app/10-02.1-PLAN.md
@.paul/phases/10-deployment-web-app/10-02.2-PLAN.md
@.paul/phases/10-deployment-web-app/10-05-PLAN.md   (edits console_data.py + portfolio.py: apply AFTER 10-02.1/.2)
@.paul/phases/13-walk-forward-validation/13-04-PLAN.md  (moves hedge_sleeves.py; touches app/ comments)
@app/pages/portfolio.py
@app/console_data.py
@app/components/watchlist.py
@src/portutils/console/{chart,metrics,themes,views,portfolios,suggestions}.py
@src/portutils/analysis/performance.py   (drift_weights)
@config/themes.yaml
```

---

## Prioritized Next Actions

| Priority | Action | Effort |
|----------|--------|--------|
| 1 | User verifies 10-02.1 + 10-02.2 in the browser → "approved" → UNIFY both | Small |
| 2 | Load the personal portfolio as a weight-path file and save a view for it | Small–medium |
| 3 | 13-04 (synthetic vs listed puts; folder moves), then 10-05 (put-hedge band on the console), in that order | Medium |
| 4 | 10-03: forward rebalance/hedge view: real `build_orders` rows + 02-02 rationale replacing the demo suggestions | Medium–large |
| 5 | Trades / Orders tabs wired to real feeds | Small–medium |

---

## State Summary

**Current:** Phase 10. 10-02 loop CLOSED. 10-02.1 and 10-02.2 applied, at human-verify checkpoints.
13-04 and 10-05 planned, awaiting approval. Everything is uncommitted (memory: leave work
uncommitted unless asked).
**Next:** Approve the console checkpoint → UNIFY 10-02.1 and 10-02.2.
**Resume:** `/paul:resume`, then read this handoff. Start the console with
`~/miniconda3/envs/venv-stats/python.exe app/main.py`.

---

*Handoff created: 2026-12-06T19:05:00Z*

## Continuation: personal invested cash and chart sizing (2026-12-06)

The user requested the personal exports be imported, chart expansion and vertical resizing,
and a PLAN ONLY for the later order traceback / trade markers / realised-unrealised P&L.
When asked about opening holdings, the user clarified: "Just look at what happened to the
amount invested since jan 2025". The immediate view therefore shows CASH INVESTED, not a
fabricated performance series. No prior checkpoints were approved or unified implicitly.

Implemented:
- `Personal portfolio` registered in `config/console_portfolios.yaml`, with a saved view in
  `config/console_views.yaml` (All range). Select it from the chart's view menu.
- `python -m pipelines.import_personal_history` merges the two year exports without editing raw
  data. The local, gitignored `data/processed/saved_portfolios/personal/` contains
  `transactions.csv`, `quantity_changes.csv`, `invested_cash.csv`, `import_report.json`.
- 1,423 events / 772 executions / 113 traded tickers; stock split rows remain corporate actions.
  Quantity output is cumulative CHANGE, not confirmed holdings. Six opening quantity gaps,
  incomplete daily prices/FX and opening costs prevent true weight-path/P&L reconstruction.
- From Jan 2025 through 4 Dec 2026: deposits GBP 42,288.54, withdrawals GBP 26,160.00,
  net deposits GBP 16,128.54. Chart shows all three anchored to Jan 2025. Net purchases are
  reported by settlement currency (GBP 14,821.07; USD -341.42), not combined with guessed FX.
- Personal history is a read-only `transaction_history` portfolio kind. Return-unit/grouping
  controls are hidden for its cash chart. It is not yet a return-comparable weight-path portfolio.
- Expand/Restore keeps the existing chart/controls live; Escape restores. Horizontal handle
  above orders supports pointer dragging and up/down arrows; height persists in localStorage.
  Existing right-hand splitter remains intact.

Verification: 36 focused tests passed (`test_personal_history.py` + `test_console.py`). Local
Playwright smoke test passed expand/Escape, real pointer drag, persisted height after reload,
personal-view switching and all three GBP cash traces, with no JavaScript errors. Initial
browser cold load exceeded 30 seconds; the repeated check with a 60-second load timeout passed.
Screenshot inspected at `sandbox/personal-console.png`. No full-suite run or new commits.

Follow-on: [10-06-PLAN.md](phases/10-deployment-web-app/10-06-PLAN.md), planning only. Reuse the
existing Order JSON metadata/state/history shape, preserve unknown submission facts, reconcile
GBP accounting, then add trade markers and actual return/P&L comparison. IDE-context could not
be toggled with the available tools; workspace files were read directly.

### 2026-12-06 correction: actual executed trades rebuilt

The earlier cash-only interpretation above is superseded. Both named CSV exports contain
772 market/limit executions. Personal portfolio now uses the securities purchased since
January 2025, with sales and two split pairs replayed. Excess sales of pre-existing holdings
are audited separately; no opening holdings or cash are invented.

Saved definitions: `config/console_portfolios.yaml`. Private derived files:
`data/processed/saved_portfolios/personal/` (transactions, quantities, replayed_trades,
weights, values_gbp, return_prices_gbp, price_dates and rebuild_report). Run
`python -m pipelines.import_personal_history` then `python -m pipelines.rebuild_personal_portfolio`
to refresh from local inputs/caches. Public Yahoo instrument/FX downloads were explicitly
authorized after disclosure; raw caches and source/ISIN provenance are retained locally.

At 4 December: 87 holdings, estimated GBP 17,811.17. ALAG's last close is 11 November;
its carried-forward value is labelled stale in the chart, holdings status and audit report.
Price comparison uses previous-day weights and split-adjusted GBP prices; it excludes cash,
dividends, trading costs and intraday fill effects, and is not account P&L. SPY is also GBP.
The value toggle shows actual reconstructed holdings value. Trades tab exposes all 772 fills.

Chart Expand/Escape and vertical dragging work; selected ticker chips now scroll to leave
space for the chart. Forty focused tests passed; Playwright checked portfolio selection,
87 holdings, return/value toggles, trades, resizing and persistence without JS errors.
Order traceback JSON, markers and realised/unrealised P&L remain future plan 10-06.
No prior human verification checkpoint was approved; no commits or broker orders were made.
Console runs detached with inspectable logs in `sandbox/console.stdout.log` and
`sandbox/console.stderr.log` at http://127.0.0.1:8050.

### Watchlist and theme correction (2026-12-06)

Removed the personal portfolio's separate holdings grid: all views now share the existing
135-symbol themed watchlist with column filters, sorting and theme editing. The selected
book changes weights/value; personal values are GBP and unreconciled P&L stays blank.
Held only (weight > 0) narrows personal to 87 positions; turning it off restores the full list.
All imported ticker mappings are in config/themes.yaml. Fixed income is brown, including
EM bonds; uranium, smart grid and semis are AI enablers; AI adopters and biotech are
Diversifiers. UI edits via theme cell or drag-and-drop override defaults in
config/theme_overrides.yaml. Compact dark-grey dropdowns replace white view-menu boxes.
Validation: 42 focused tests passed, including YAML ON ticker and GBP-format regressions.
Playwright verified the same 135 symbols across views, the 87-held filter, theme grouping,
compact dark controls and no JS errors; screenshot sandbox/watchlist-restored.png reviewed.
