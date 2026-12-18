---
name: tick-box-select-all
description: Conventions for any list of tick boxes in the Portfolio-Manager console (Dash pages under app/). Use automatically whenever building or editing a page, panel, table or sidebar with one tick box per row (sources, orders, passages, tickers, calls), or when the user asks for "select all", "deselect all" or a master tick box. Every such list gets one three-state select-all tick box in the tick column's header.
---

# Tick boxes with select all

The user's standing rule (2026-12-07 for the orders panel, made general 2026-12-18): wherever a page has one tick box per row, the user can select or deselect every row with one click, without "All" and "None" buttons.

## The rule

- **One master tick box in the column header.** It sits in the header cell of the tick column, the same square as the rows' tick boxes, with the tooltip "Select / deselect all". No separate "All" / "None" buttons.
- **Three states.** Every row ticked: the master is ticked. No row ticked: the master is empty. Some rows ticked: the master shows a horizontal dash (the indeterminate state), neither empty nor ticked.
- **Clicking the master.** From empty or dash, it ticks every row. From ticked, it unticks every row. A dash never stays after a click on the master.
- **Rows drive the master.** Ticking or unticking a row recomputes the master's state at once.
- **Only visible rows.** When the list is filtered or searched, the master acts on, and reflects, the rows currently shown. Hidden rows keep their state.
- **Disabled rows** (a source that needs Claude, a row that cannot be selected) are skipped by the master and do not count towards its state.
- **Default.** Follow the page's purpose. Lists of things to act on usually start all ticked (orders); lists of things to pull or add start with none ticked unless the plan says otherwise. State the default in the page's header comment.

## How to build it in Dash

`dcc.Checklist` has no indeterminate state, and `indeterminate` is a DOM property of `<input type="checkbox">`, not an HTML attribute, so it cannot be set from a layout or a server callback.

1. **Master:** a `dcc.Checklist` with one option and no label in the header cell, as in `app/components/orders_panel.py` (`osel-master`).
2. **Rows:** one `dcc.Checklist` per row with a pattern-matching id (`{"type": "<list>-row", "key": ...}`), or one `dcc.Checklist` for the whole list.
3. **One server callback owns both directions.** Inputs: the master's `value` and every row's `value`. Use `ctx.triggered_id` to tell which was clicked. Master clicked: set every enabled row to ticked or unticked. A row clicked: recompute the master's `value` (ticked only if every enabled row is ticked). One callback avoids a circular dependency between master and rows.
4. **The dash:** a clientside callback, or a small function in `app/assets/`, sets `input.indeterminate = true` on the master's `<input>` when some but not all enabled rows are ticked, and `false` otherwise. Feed it a `dcc.Store` holding `"all" | "none" | "some"` written by the server callback. Note that the browser clears `indeterminate` on the next click, which matches the rule above.
5. **Style:** the dash uses the same accent colour as a tick, through `input:indeterminate` in the page's CSS.

## Check before finishing

- In the browser: tick one row, and the master shows a dash; tick the rest, and it shows a tick; click it, and every row clears; click again, and every row ticks.
- With a filter on, the master acts only on the rows shown.
- Comments: a header comment says the list's default and that the master follows this skill.
