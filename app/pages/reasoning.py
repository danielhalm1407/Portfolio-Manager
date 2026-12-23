"""/reasoning/<order_id>: the full case for one suggested order, opened in its own tab.

Structured the way a conviction brief is: what the market commentary says, what the risks are,
how the size and the triggers were set, and where each claim came from (numbered sources,
cited inline as [n]). In plan 10-02 the content is the demo fixture; the page shape is what is
being built.
"""

from __future__ import annotations

import sys
from pathlib import Path

import dash
from dash import dcc, html

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from components.watchlist import fmt_pct, fmt_usd  # noqa: E402

dash.register_page(__name__, path_template="/reasoning/<order_id>", name="Reasoning",
                   title="Suggested order — reasoning")


def _claim_list(claims):
    """Bulleted claims, each followed by its source numbers as [n] links to the list below."""
    items = []
    for c in claims:
        cites = [html.A(f"[{n}]", href=f"#src-{n}", className="cite") for n in c.sources]
        items.append(html.Li([c.text, " "] + cites))
    return html.Ul(items) if items else html.P("—", className="muted")


def layout(order_id=None, **_kwargs):
    # Live rows first (the daily run's ids), then the demo fixture's, so an old demo link
    # still opens.
    orders = {o.id: o for o in data.load_demo_suggestions()}
    orders.update({o.id: o for o in data.load_live_suggestions()[0]})
    o = orders.get(order_id)
    if o is None:
        # An unknown id is a stale or mistyped link, not a crash.
        return html.Div([
            html.H2("Suggested order not found"),
            html.P(f"No suggested order with id '{order_id}'. It may have been removed from the "
                   "current suggestions."),
            dcc.Link("← back to the console", href="/"),
        ], className="reasoning")

    return html.Div([
        html.Div([
            dcc.Link("← console", href="/"),
            html.Span("demo reasoning", className="badge demo") if o.demo else None,
        ], className="topbar"),
        html.H2(o.instrument),
        html.Div([
            html.Span(f"{o.theme}" if o.theme else "", className="pill"),
            html.Span(f"{o.units:+,.0f} units · {fmt_usd(o.value, signed=True)}", className="pill"),
            html.Span(f"weight {fmt_pct(o.start_weight, False)} → {fmt_pct(o.end_weight, False)} "
                      f"(policy asks {fmt_pct(o.suggested_weight, False)})", className="pill"),
        ], className="pills"),
        html.P(o.reason_short, className="lede"),

        html.H3("Market commentary"),
        _claim_list(o.commentary),
        html.H3("Risk considerations"),
        _claim_list(o.risks),
        html.H3("Sizing and triggers"),
        html.Ul([html.Li(s) for s in o.sizing_and_triggers]) if o.sizing_and_triggers
        else html.P("—", className="muted"),
        html.H3("Sources"),
        html.Ol([
            html.Li([s.title, (f" · {s.date}" if s.date else ""),
                     (html.Span([" · ", html.Code(s.ref)]) if s.ref else "")],
                    id=f"src-{s.id}", value=s.id)
            for s in o.sources
        ]),
    ], className="reasoning")
