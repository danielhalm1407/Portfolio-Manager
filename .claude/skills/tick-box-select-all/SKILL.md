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

1. **Master:** a `dcc.Checklist` with one option and no label in the header cell, wrapped in `html.Div(className="tri", **{"data-state": "all" | "some" | "none"})`. Examples: `app/components/orders_panel.py` (`osel-master`) and `app/pages/add_calls.py` (`addc-master`).
2. **Rows:** one `dcc.Checklist` per row with a pattern-matching id (`{"type": "<list>-row", "key": ...}`), with `"disabled": True` on the option of a row that cannot be selected.
3. **One server callback owns both directions.** Inputs: the master's `value` and every row's `value`. Use `ctx.triggered_id` to tell which was clicked. Master clicked: set every enabled row to ticked or unticked. A row clicked: recompute the master's `value` and the wrapper's `data-state`. One callback avoids a circular dependency between master and rows (Dash allows a callback to output to its own input).
4. **The dash:** `app/assets/tristate.js` already does this for every page. It watches the page and sets `input.indeterminate` on any `.tri[data-state="some"]` master's checkbox. Only write the `data-state`.
5. **Style:** `.osel input:indeterminate` in `app/assets/style.css` draws the dash in the tick's accent colour.

**Nested groups** (a tree such as podcast ▸ call ▸ speaker, as in the Themes page's Columns and Questions pickers): draw each tick as an `html.Button` with class `pick-tick pick-on | pick-some | pick-off`, and keep the whole tree's state in one store of hidden leaves, with one controller callback. A parent's state is computed from the leaves under it; clicking a parent shows all its leaves, or hides them all when they were all shown. See `_tick` and `pick_toggle` in `app/pages/themes.py`.

## Check before finishing

- In the browser: tick one row, and the master shows a dash; tick the rest, and it shows a tick; click it, and every row clears; click again, and every row ticks.
- With a filter on, the master acts only on the rows shown.
- Comments: a header comment says the list's default and that the master follows this skill.
