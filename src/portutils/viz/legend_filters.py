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
    var full = gd._fullLayout, start = {};
    // Event labels need about a thousand pixels. On a phone the marker stays and a tap gives the text.
    var labels = [];
    gd.data.forEach(function (t, i) {
      if (/^event: /.test(t.legendgroup || "") && t.mode === "markers+text") labels.push(i);
    });
    if (window.innerWidth < 700 && labels.length) Plotly.restyle(gd, {mode: "markers"}, labels);
    // Legends stacked in rows: when a narrow screen wraps one, those below it move down, and the
    // chart grows by as much so that its panels keep their height.
    if (full && full.legend2) {
      var y = full.legend.y, h = full._size.h, first = y;
      ["legend", "legend2", "legend3"].forEach(function (id) {
        if (!full[id]) return;
        start[id + ".y"] = y;
        y -= ((full[id]._effHeight || full[id]._height || 28) + 4) / h;
      });
      var need = Math.ceil(-y * h) + 10, more = Math.max(need - full.margin.b, 0);
      start["margin.b"] = full.margin.b + more;
      start.height = full.height + more;
      if (more) gd.parentElement.style.height = start.height + "px";
      Plotly.relayout(gd, start);
    }
    // Names along the axis need about sixty pixels each. A phone leaves them to the legend, or turns them.
    var info = gd.layout.meta;
    if (info && info.names && window.innerWidth < 700) {
      var last = "xaxis" + (full._subplots.xaxis.length > 1 ? full._subplots.xaxis.length : "");
      var turn = {};
      if (info.dropNames) turn[last + ".showticklabels"] = false;
      else if (info.names > 4) { turn[last + ".tickangle"] = -90; turn[last + ".tickfont.size"] = 9; }
      Plotly.relayout(gd, turn);
    }
    var on = {};
    gd.data.forEach(function (t) {
      if (t.meta && t.meta.key) on[t.meta.key] = t.visible !== "legendonly";
    });
    // Points that speak only when the pointer is on them: trades, and dated events, whose markers
    // also carry a printed label ("markers+text"). Taken for lines, every event on the chart answered
    // wherever the pointer was (fixed 2026-12-26, user).
    function isPoint(t) { return /markers/.test(t.mode) && !/lines/.test(t.mode); }
    // A chart with events and one box per day needs the hover rule even without any switches.
    var base = gd.layout.hovermode;
    var dated = base === "x unified" && gd.data.some(function (t) {
      return isPoint(t) && /^event: /.test(t.legendgroup || "");
    });
    if (!Object.keys(on).length && !dated) return;

    // A scatter comparison uses the same switches but has no time axis.
    // SVG hatching leaves a translucent fallback for renderers without patterns.
    var comparison = gd.layout.meta && gd.layout.meta.pointComparison;
    if (comparison) {
      function hatchCalm() {
        var ns = "http://www.w3.org/2000/svg";
        var defs = gd.querySelector("svg.main-svg defs");
        if (!defs) return;
        // Identical calm results occupy one position. Interleave the visible
        // strategy colours there instead of letting the last trace hide the rest.
        var colours = Array.from(new Set(gd.data.filter(t => t.meta && t.meta.sharedCalm &&
          t.visible !== "legendonly" && t.visible !== false).map(t => t.marker.color)));
        gd.querySelectorAll(".scatterlayer .point, .legendpoints .scatterpts").forEach(function (el) {
          var data = el.__data__, t = data && (data.trace || (data[0] && data[0].trace));
          if (!t || !t.meta || !(/^Calm(\\||$)/.test(t.meta.key || "") || t.meta.keys.includes("Calm"))) return;
          var colour = t.marker.color, stripes = t.meta.sharedCalm && colours.length ? colours : [colour];
          var id = gd.id + "-hatch-" + stripes.map(c => c.replace(/[^a-z0-9]/gi, "")).join("-");
          var gap = stripes.length > 1 ? 3 : 5;
          if (!document.getElementById(id)) {
            var pattern = document.createElementNS(ns, "pattern");
            pattern.id = id;
            pattern.setAttribute("width", gap * stripes.length);
            pattern.setAttribute("height", 5);
            pattern.setAttribute("patternTransform", "rotate(45)");
            pattern.setAttribute("patternUnits", "userSpaceOnUse");
            stripes.forEach(function (c, i) {
              var path = document.createElementNS(ns, "path");
              path.setAttribute("d", "M" + (1 + i * gap) + " 0v5");
              path.setAttribute("stroke", c);
              path.setAttribute("stroke-width", 2);
              pattern.appendChild(path);
            });
            defs.appendChild(pattern);
          }
          el.style.fill = "url(#" + id + ")";
          el.style.stroke = stripes.length > 1 ? t.marker.line.color : colour;
          el.style.opacity = 1;
        });
      }
      gd.on("plotly_afterplot", hatchCalm);
      hatchCalm();
    }

    // Is the pointer on a trade? Markers sit in several panels, so each is placed by its own axes.
    function onTrade(e) {
      var box = gd.getBoundingClientRect(), hit = false;
      // The page may be scaled, so pointer distances are put back into the chart's own pixels.
      var k = gd._fullLayout.width / box.width || 1;
      var px = (e.clientX - box.left) * k, py = (e.clientY - box.top) * k;
      gd.calcdata.forEach(function (cd) {
        var t = cd[0] && cd[0].trace;
        if (hit || !t || t.visible !== true || !isPoint(t) || t.opacity === 0) return;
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
      if (comparison || !gd._fullLayout || !gd.calcdata || e.buttons) return;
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
        t.hoverinfo = isPoint(t) === trade ? own : "skip";
      });
    }, true);

    gd.on("plotly_legendclick", function (e) {
      // A category of dated events is drawn as lines (shapes) and labelled markers (traces), and its
      // legend entry belongs to the first line. Plotly numbers lines and traces separately, so the
      // entry has to be recognised as a line before its number is used (fixed 2026-12-26, user: the
      // labels stayed on when a category was switched off).
      var entry = e.node && e.node.__data__ && e.node.__data__[0] && e.node.__data__[0].trace;
      if (entry && entry._isShape) {
        var group = entry.legendgroup, change = {}, traces = [], next = null;
        if (!/^event: /.test(group || "")) return true;
        gd.layout.shapes.forEach(function (s, i) {
          if (s.legendgroup !== group) return;
          if (next === null) next = s.visible === "legendonly" ? true : "legendonly";
          change["shapes[" + i + "].visible"] = next;
        });
        gd.data.forEach(function (t, i) { if (t.legendgroup === group) traces.push(i); });
        Plotly.update(gd, {visible: next}, change, traces).then(function () { Plotly.Fx.unhover(gd); });
        return false;
      }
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


# Fills a marker with dots or hatching, which Plotly offers for areas but not for markers. A trace asks
# for one with ``meta={"texture": "dots"}`` or ``"hatch"``; without the script it stays a plain ring.
TEXTURE_SCRIPT = """
<script>
window.addEventListener("load", function () {
  var ns = "http://www.w3.org/2000/svg";
  document.querySelectorAll(".plotly-graph-div").forEach(function (gd) {
    if (!gd.on || !gd.data || !gd.data.some(t => t.meta && t.meta.texture)) return;
    function fill() {
      var defs = gd.querySelector("svg.main-svg defs");
      if (!defs) return;
      gd.querySelectorAll(".scatterlayer .point, .legendpoints .scatterpts").forEach(function (el) {
        var data = el.__data__, t = data && (data.trace || (data[0] && data[0].trace));
        // Only the first point of a series carries its trace. The rest read it from their group.
        var group = el.parentNode.__data__;
        if (!t && group && group[0]) t = group[0].trace;
        var texture = t && t.meta && t.meta.texture;
        if (!texture) return;
        var id = gd.id + "-" + texture;
        if (!document.getElementById(id)) {
          var pattern = document.createElementNS(ns, "pattern"), dots = texture === "dots";
          pattern.id = id;
          pattern.setAttribute("width", dots ? 3.6 : 4);
          pattern.setAttribute("height", dots ? 3.6 : 4);
          pattern.setAttribute("patternUnits", "userSpaceOnUse");
          pattern.setAttribute("patternTransform", "rotate(45)");
          var mark = document.createElementNS(ns, dots ? "circle" : "path");
          if (dots) { mark.setAttribute("cx", 1.8); mark.setAttribute("cy", 1.8); mark.setAttribute("r", 0.95);
                      mark.setAttribute("fill", t.marker.color); }
          else { mark.setAttribute("d", "M1 0v4"); mark.setAttribute("stroke", t.marker.color);
                 mark.setAttribute("stroke-width", 1.6); }
          pattern.appendChild(mark);
          defs.appendChild(pattern);
        }
        el.style.fill = "url(#" + id + ")";
      });
    }
    gd.on("plotly_afterplot", fill);
    fill();
  });
});
</script>"""


def as_tab(fig, group, name):
    """Make ``fig`` one of several figures shown in the same place, chosen by a button.

    Figures with the same ``group`` share one row of buttons, in page order, and the first opens.
    Each is a whole figure, because a period counted from its own first day needs its own numbers
    and not a zoom of a longer chart. Without ``TAB_SCRIPT`` they simply follow one another.
    """
    fig.update_layout(meta={**(fig.layout.meta or {}), "tabs": group, "tab": name})
    return fig


# Add it AFTER the page's other scripts, which size and caption each figure while it can still be seen.
TAB_SCRIPT = """
<style>
  .tabs { display: flex; flex-wrap: wrap; gap: .5rem; margin: 0 0 .75rem; }
  .tabs button { font: inherit; font-size: .9rem; color: inherit; background: rgba(255,255,255,.05);
                 border: 1px solid rgba(255,255,255,.25); border-radius: 4px; padding: .35rem .8rem;
                 cursor: pointer; }
  .tabs button[aria-pressed="true"] { background: rgba(255,255,255,.2); border-color: currentColor; }
</style>
<script>
window.addEventListener("load", function () {
  var groups = {};
  document.querySelectorAll(".figure .plotly-graph-div").forEach(function (gd) {
    var meta = gd.layout && gd.layout.meta;
    if (meta && meta.tabs) (groups[meta.tabs] = groups[meta.tabs] || []).push(gd);
  });
  // The state of every legend switch on one chart, by name.
  function switches(gd) {
    var out = {};
    gd.data.forEach(function (t, i) {
      if (t.meta && t.meta.key) out[t.meta.key] = {on: t.visible !== "legendonly", index: i};
    });
    return out;
  }
  Object.keys(groups).forEach(function (name) {
    var figs = groups[name], shown = 0, bar = document.createElement("div");
    bar.className = "tabs";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Period shown");
    function show(next) {
      // A reader's own choice of lines carries over, so two periods compare the same things.
      var from = switches(figs[shown]), to = switches(figs[next]), gd = figs[next];
      figs.forEach(function (g, i) {
        g.closest(".figure").style.display = i === next ? "" : "none";
        bar.children[i].setAttribute("aria-pressed", String(i === next));
      });
      gd.closest(".figure").prepend(bar);
      Object.keys(to).forEach(function (key) {
        if (next !== shown && from[key] && from[key].on !== to[key].on) {
          gd.emit("plotly_legendclick", {curveNumber: to[key].index});
        }
      });
      shown = next;
      // The window may have changed size while this chart was hidden.
      Plotly.Plots.resize(gd);
    }
    figs.forEach(function (gd, i) {
      var button = document.createElement("button");
      button.type = "button";
      button.textContent = gd.layout.meta.tab;
      button.addEventListener("click", function () { show(i); button.focus(); });
      bar.appendChild(button);
    });
    show(0);
  });
});
</script>"""


# The put study uses ordinal dates in both the unified hover and the trade readout.
# The page can contain many figures, each with its own Plotly event listener.
ORDINAL_DATES = r"""
<script>
window.addEventListener("load", function () {
    // Plotly date tokens lack ordinal days. Format only visible text, keeping
    // the original dates for the trading calendar, zoom and CSV exports.
    const months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
    function ordinal(day) {
      const d = Number(day);
      return d + ((d >= 11 && d <= 13) ? "th" : (["th","st","nd","rd"][d % 10] || "th"));
    }
    function formatDates(root) {
      const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (nodes.nextNode()) {
        const n = nodes.currentNode;
        const formatted = n.data.replace(/\b(\d{4})-(\d\d)-(\d\d)\b/g,
          (_, y, m, d) => ordinal(d) + " " + months[Number(m)-1] + " " + y)
          .replace(/\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b/g,
            (_, d, m) => ordinal(d) + " " + m);
        if (formatted !== n.data) n.data = formatted;
      }
    }
    document.querySelectorAll(".plotly-graph-div").forEach(function (gd) {
      // Plotly can replace the hover label after the hover event, including
      // during a redraw. Observe only that layer. Formatting is idempotent.
      const layer = gd.querySelector(".hoverlayer");
      if (layer) new MutationObserver(() => formatDates(layer))
        .observe(layer, {subtree: true, childList: true, characterData: true});
    });
    document.querySelectorAll("td:first-child").forEach(formatDates);

});
</script>"""
