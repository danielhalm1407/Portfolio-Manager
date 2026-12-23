---
description: "Queued requests after 17-10 (user, 2026-12-18): fix row sort/filter, resizable sidebar, editable versioned summaries, rates implied returns, clickable names in chart hovers"
type: Backlog
about: "Portfolio-Manager"
---

# 17-11 backlog: Themes page follow-ups (user, 2026-12-18)

Queued by the user at the end of the 17-10 session, to be planned as 17-11 and approved before code (PAUL). Order is the user's; the first item is a bug.

1. **Row sort / filter menu does nothing.** The "Sort and filter the commentators by this row" button opens and looks right, but its options have no effect. Before 17-10 it worked (tested on the tablet: "Answered only"). Check whether the 17-10 refactor of `render_table` into `_view_columns` / `_draw_table` broke it, or the `pview` menu's click handling in `assets/perspectives.js`. The refresh buttons beside it must keep working.
2. **Resizable sidebar.** The question sidebar (right, navy) keeps its look, but its left edge can be dragged to make it wider, up to most of the page. Width remembered in the browser like the grid's column sizes.
3. **Editable, versioned summaries.** On the sidebar's Summary:
   - Edit the summary to add your own comment or nuance.
   - Bottom left: **See previous summaries**, listing every earlier version (model-written and user-edited), since an AI regenerate replaces the whole text.
   - Top right: a **save icon**. Saving names the version ("Summary 3"). When the current text came from an earlier saved version and was changed, saving asks **Save as new** or **Save and replace**.
   - Storage: append-only beside `syntheses.jsonl` (no transcript text), so history is never lost.
4. **Rates: implied or historical returns.** The rates questions were left without an implied return when targets became returns. Scope it now, script-based (code, not an agent): a yield level target converted to an expected bond return via duration (return ≈ −duration × Δyield + carry), or a historical-return fallback. Same display as the equity targets.
5. **Clickable names in chart hovers.** The score-distribution and frequency charts' hovers list who is in each bar. Clicking a name should open that answer, exactly as clicking their cell does (e.g. Bill Dudley on Rates & the Fed).
   - First try to mimic it inside Dash/Plotly: a pinned list under the chart on click (as the offline playground already does), each name a link to `select()`'s answer view.
   - Only if that cannot be made to feel like a clickable hover: consider a custom front end for this chart, but keep the current Dash hover template code aside (do not delete it) in case it is wanted again.

Later requests (2026-12-19, lower priority) are queued in [17-12-BACKLOG.md](17-12-BACKLOG.md).
