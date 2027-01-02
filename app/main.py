"""Local portfolio console — entry point.

Run:  python app/main.py   then open http://127.0.0.1:8050/

RUN SETTINGS (Phase 10 Track B, fixed for every plan in the track):
  host 127.0.0.1  the loopback address: only this machine can connect. 0.0.0.0 would expose the
                  console to the local network, and it is not done.
  port 8050       never TWS's port (7497 paper / 7496 live); the two share the address only.
  debug False     the Dash debugger exposes an in-browser code console, which must never sit
                  next to a page that will one day carry order buttons.
"""

import dash
from dash import dcc, html

from portutils.utils import config


def _view_only_notice(err):
    # ============================================================================
    # WHAT A REFUSED SAVE LOOKS LIKE (plan 20-01). Dash calls this when a callback
    # raises; it is installed only when CONSOLE_READ_ONLY is on. A ReadOnlyError opens
    # the pop-up in the layout below and leaves the page as it was (None means "no
    # update"). Any other error is raised again, as it would be without this handler.
    # ============================================================================
    if not isinstance(err, config.ReadOnlyError):
        raise err
    dash.set_props("view-only-note", {"displayed": True})


app = dash.Dash(
    __name__,
    use_pages=True,
    suppress_callback_exceptions=True,
    title="Portfolio console",
    on_error=_view_only_notice if config.CONSOLE_READ_ONLY else None,
)
# After Dash(), which imports the pages; they put app/ on the path.
from components.score_dialog import score_dialog  # noqa: E402

server = app.server  # exposes the Flask server — required for Render deployment

app.layout = html.Div([
    dcc.Location(id="url"),
    # Which calls, speakers and questions the Themes table hides. Here rather than in themes.py because
    # the Calls page's tick boxes change it too. HIDDEN items are stored, not shown ones, so a call or
    # question added later appears by default. Kept in this browser until changed.
    dcc.Store(id="persp-hidden", data={"cols": [], "subs": []}, storage_type="local"),
    html.Nav([
        dcc.Link("Console", href="/"),
        dcc.Link("Themes", href="/themes"),
        dcc.Link("Calls", href="/calls"),
        dcc.Link("Conviction", href="/conviction"),
    ]),
    dash.page_container,
    # Opens before any scoring job, from whichever page asked for it (plan 17-15).
    score_dialog(),
    # The pop-up a refused save opens; only on the view-only website.
    *([dcc.ConfirmDialog(id="view-only-note", message=config.READ_ONLY_MESSAGE)]
      if config.CONSOLE_READ_ONLY else []),
])


def start_daily_rebalance(hour=18, minute=0):
    # ============================================================================
    # THE DAILY PAPER REBALANCE (plan 10-08), while the console is open.
    # A daemon thread runs the target book's suggest-and-send once at start-up and then
    # every day at 18:00 London (after London's close, before New York's): suggest_orders
    # sends each order to paper TWS as a market order that executes at once while its market
    # is open, else at its next open (until 2026-12-07: one hour after the next open). With
    # TWS closed the run only writes the suggestions ("not sent: TWS not connected") and the
    # next day's run tries again. A second run on the same day works in today's daily
    # rebalance session (plan 10-10): rows it already sent are never sent again, and every
    # working order counts towards the start weights, so a console restart never doubles the
    # orders (this replaced the once-a-day reconcile). Runs through the panel's job runner,
    # so a Save or Execute now in progress is never raced.
    # ============================================================================
    # Never on the view-only website (plan 20-01). gunicorn does not call this function, and
    # start_job refuses as well; this stops the thread from starting at all.
    if config.CONSOLE_READ_ONLY:
        return
    import datetime as dt
    import threading
    import time
    from zoneinfo import ZoneInfo

    from components.orders_panel import JOB, start_job

    london = ZoneInfo("Europe/London")

    def loop():
        start_job("Daily rebalance (start-up)", do_send=True)
        while True:
            now = dt.datetime.now(london)
            nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if nxt <= now:
                nxt += dt.timedelta(days=1)
            time.sleep((nxt - now).total_seconds())
            # Wait out a Save / Execute now in progress rather than skip the day.
            while JOB["running"]:
                time.sleep(30)
            start_job("Daily rebalance", do_send=True)

    threading.Thread(target=loop, daemon=True, name="daily-rebalance").start()


if __name__ == "__main__":
    start_daily_rebalance()
    app.run(host="127.0.0.1", port=8050, debug=False)  # local only — production uses gunicorn
