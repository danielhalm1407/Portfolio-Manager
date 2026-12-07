"""Pure building blocks for the local portfolio console (Phase 10 Track B, plan 10-02).

Everything here takes data in and hands data (or a Plotly figure) back. Nothing reads a file,
opens a socket or writes anywhere: the Dash app under ``app/`` owns those side effects, per the
repo rule that ``portutils`` is import-safe. That split is also what lets every panel's data
source be swapped later (demo book today, live IBKR account tomorrow) without touching the
maths or the layout.

Modules
-------
themes       ticker -> (theme, sub_theme, colour) map, defaults overlaid with page edits
metrics      per-ticker period stats (total return, drawdown, peak, P&L) and theme roll-ups
chart        the sleeve-comparison figure, rebased at a chosen start date
suggestions  the suggested-order schema and its validating loader
"""
