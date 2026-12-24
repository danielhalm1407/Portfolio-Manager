"""
LEGEND FILTERS — one legend entry per thing a reader may want to hide, on any Plotly page.

WHY THIS MODULE EXISTS (2026-12-24, user)
-----------------------------------------
Plotly lets a trace belong to ONE legend group. A trade marker belongs to two things at once: its
strategy and its kind (open, roll, step, monetise). Grouping it by strategy left the kinds in the
legend as labels that did nothing when clicked. An attribution band belongs to three: strategy,
instrument, and realised or unrealised.

Here a trace lists every key it depends on, and it is drawn only while ALL of them are switched on.
The figure carries that list in ``meta`` and the page carries ``FILTER_SCRIPT``. Without the script
(a notebook, for example) the figure still draws and its legend works as Plotly's normally does.

HOVER. The same figures answer two questions with one pointer: what every series was worth on a day,
and what one trade did. Plotly has one hover mode at a time, so the script picks it from where the
pointer is: on a trade marker, that trade alone; anywhere else, one box with every series on that
day. Without the script the box lists the series and any trade on that day together.

Pure: no IO.
"""

import pandas as pd


def tag(trace, *keys, key=None, section=None):
    """Draw ``trace`` only while every one of ``keys`` is on. ``key`` marks its legend entry as the
    switch for that name. ``section`` names a switch that shows or removes the entry itself, so the
    detailed rows of a strategy are listed only while that strategy is drawn."""
    trace.meta = {"keys": list(keys), **({"key": key} if key else {}),
                  **({"section": section} if section else {})}
    return trace


def enable(fig, days):
    """Layout the filters and the hover need. Call it last, after the legend has been placed.

    ``days`` are the trading days drawn. Weekends and market holidays are cut from the axis
    (2026-12-24, user), as a pointer resting on one found no data to show.
    """
    # Double click is off: it would isolate a trace behind the filters' back.
    fig.update_layout(legend=dict(groupclick="toggleitem", itemdoubleclick=False,
                                  traceorder="grouped"),
                      hovermode="x unified", hoverlabel=dict(bgcolor="rgba(17,17,17,0.92)"),
                      # However far a reader zooms in, the nearest day always answers.
                      hoverdistance=-1)
    days = pd.DatetimeIndex(days).normalize()
    closed = pd.bdate_range(days[0], days[-1]).difference(days)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"]),
                                  dict(values=list(closed.strftime("%Y-%m-%d")))])
    # The box is headed by its day, which Plotly would otherwise shorten to a month when zoomed out.
    fig.update_xaxes(hoverformat="%d %b %Y")
    return fig


# One listener per chart that has switches. Charts without any are left alone, so the script is safe
# on a page that mixes both kinds.
FILTER_SCRIPT = """
<script>
window.addEventListener("load", function () {
  document.querySelectorAll(".plotly-graph-div").forEach(function (gd) {
    if (!gd.on || !gd.data) return;
    var on = {};
    gd.data.forEach(function (t) {
      if (t.meta && t.meta.key) on[t.meta.key] = t.visible !== "legendonly";
    });
    if (!Object.keys(on).length) return;

    // Is the pointer on a trade? Markers sit in several panels, so each is placed by its own axes.
    function onTrade(e) {
      var box = gd.getBoundingClientRect(), hit = false;
      // The page may be scaled, so pointer distances are put back into the chart's own pixels.
      var k = gd._fullLayout.width / box.width || 1;
      var px = (e.clientX - box.left) * k, py = (e.clientY - box.top) * k;
      gd.calcdata.forEach(function (cd) {
        var t = cd[0] && cd[0].trace;
        if (hit || !t || t.visible !== true || t.mode !== "markers" || t.opacity === 0) return;
        var xa = gd._fullLayout["xaxis" + t.xaxis.slice(1)], ya = gd._fullLayout["yaxis" + t.yaxis.slice(1)];
        hit = cd.some(function (p) {
          return Math.hypot(xa._offset + xa.c2p(p.x) - px, ya._offset + ya.c2p(p.y) - py) < 9;
        });
      });
      return hit;
    }
    // Runs before Plotly's own handler sees the move. It sets Plotly's resolved values directly,
    // because a relayout on every move would redraw the whole chart.
    gd.addEventListener("mousemove", function (e) {
      if (!gd._fullLayout || !gd.calcdata || e.buttons) return;
      var trade = onTrade(e), mode = trade ? "closest" : "x unified";
      // Plotly clears only the kind of label it is about to draw, so the other kind would stay.
      if (gd._fullLayout.hovermode !== mode) {
        gd.querySelectorAll(".hoverlayer").forEach(function (h) { h.replaceChildren(); });
      }
      gd._fullLayout.hovermode = mode;
      gd._fullData.forEach(function (t) {
        // "skip" set by the figure itself stays: those traces have nothing to say. It is read from the
        // figure's own data, as Plotly carries values over between its resolved copies.
        var own = (gd.data[t.index] || {}).hoverinfo || "all";
        t.hoverinfo = (t.mode === "markers") === trade ? own : "skip";
      });
    }, true);

    gd.on("plotly_legendclick", function (e) {
      var hit = gd.data[e.curveNumber], key = hit && hit.meta && hit.meta.key;
      // An entry that is not a switch keeps Plotly's own behaviour.
      if (!key) return true;
      on[key] = !on[key];
      var which = [], show = [], listed = [];
      gd.data.forEach(function (t, i) {
        if (!t.meta || !t.meta.keys) return;
        // A switch follows its own state too, so its entry greys out when it is off. An unknown key
        // counts as on: a figure may have no switch for it.
        var needs = t.meta.keys.concat(t.meta.key || []);
        var want = needs.every(function (k) { return on[k] !== false; }) ? true : "legendonly";
        var had = t.showlegend === undefined ? true : t.showlegend;
        var list = t.meta.section ? on[t.meta.section] !== false : had;
        if (want !== (t.visible === undefined ? true : t.visible) || list !== had) {
          which.push(i); show.push(want); listed.push(list);
        }
      });
      // Plotly redraws the last hover after a restyle, listing traces that may now be hidden.
      if (which.length) Plotly.restyle(gd, {visible: show, showlegend: listed}, which)
        .then(function () { Plotly.Fx.unhover(gd); });
      return false;
    });
  });
});
</script>"""
