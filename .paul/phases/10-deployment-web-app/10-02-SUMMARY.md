---
phase: 10-deployment-web-app
plan: 02
subsystem: ui
tags: [dash, plotly, console, attribution, themes]
requires: ["10-01 (theme palette, static-export pattern)"]
provides: ["local portfolio console shell", "portutils.console library", "config/themes.yaml taxonomy"]
affects: ["10-02.1", "10-02.2", "10-03", "10-04"]
duration: one session, four checkpoint rounds
started: 2026-12-06T15:00:00Z
completed: 2026-12-06T18:30:00Z
description: "The local console's front end: a stacked return-attribution chart with its own period, a themed and fully configurable watch list, and suggested orders with a reasoning page"
type: Summary
about: "Portfolio-Manager"
---

# Phase 10 Plan 02: Console front end Summary

## Performance
One session. Three tasks built as planned, then four rounds of feedback at the human-verify
checkpoint, each recorded in the plan as a spec addition (AC-7 to AC-11) before it was built.
The user then approved, moving the next round's larger scope into 10-02.1 and 10-02.2.

## Acceptance Criteria Results

| AC | Result | Evidence |
|----|--------|----------|
| AC-1 Theme taxonomy, overridable | PASS | `config/themes.yaml`; overrides in machine-written `theme_overrides.yaml`; tests |
| AC-2 Chart re-periods and rebases | PASS | first point 0 for every trace (test); browser |
| AC-3 Watch-list metrics, grouping, period | PASS | metrics tests; browser |
| AC-4 Re-theming by click and drag | PASS | click tested with a real mouse; drag via dispatched DOM events (automation cannot do native drag) |
| AC-5 Suggested orders + reasoning page | PASS | `/reasoning/<id>` 200; hover card; demo badge |
| AC-6 Local, safe, suite green | PASS | 127.0.0.1:8050, debug=False; 323 + 26 console tests, only the known ARM_LIVE failure |
| AC-7 Dense, resizable, column chooser, sort, filter | PASS | browser |
| AC-8 Per-column ⋮ menus, resizable columns | PASS | browser |
| AC-9 Theme layout and in-app colours | PASS | browser; colour override round-trip |
| AC-10 Stacked attribution default, modes, units, slider | PASS | chart tests; browser |
| AC-11 Dated refresh, units on every column, honest period buttons, list as legend | PASS | live pull 2025-01-02 → 2026-12-04; browser |

## Accomplishments
- `src/portutils/console/` (themes, metrics, chart, suggestions): pure and offline-tested
- A console page with a stacked return-attribution chart (`stack_split_sign` on a real date axis), a
  watch list with per-column units, filters and resizing, and suggested orders with a reasoning page
- A Refresh with a chosen date range, which writes append-only stamped files to `data/raw/market/`

## Deviations (logged for the audit trail)
1. Watch list blank on first load: Dash merged the first `list-range` call with the chart's update. Fixed with a `State` guard.
2. Hover card clipped; header misalignment from `display:flex` beating the column-drop rule; colour
   Apply returned `no_update` to a wildcard output; slider value clamped before its max was known;
   unformatted hover on stackgroup traces. All found in the browser and fixed.
3. The ES put's source points at 13-01-SUMMARY.md, because `option_monetisation_gfc.md` does not exist.
4. AINF placed under AI enablers on a guess; XLB added as a Materials watch line.

## Deferred
- Non-US lines (BARC, HSBA, 5MVL, AINF, CSPX) are not in the quick Refresh pull: they need contract specs.
- "Hide column" from a ⋮ menu is not persisted (Dash persistence records user edits only).
- The slider redraws on release, not while dragging (by choice).

## Files Changed
`config/themes.yaml`, `src/portutils/utils/config.py`, `src/portutils/console/*`, `app/main.py`,
`app/pages/portfolio.py`, `app/pages/reasoning.py`, `app/console_data.py`, `app/components/watchlist.py`,
`app/components/orders_panel.py`, `app/assets/{style.css,console_dnd.js,console_split.js,console_cols.js}`,
`app/demo/suggested_orders.yaml`, `tests/test_console.py`
