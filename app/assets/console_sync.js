// LIVE LINK between the dashboard and its pop-out chart window (2026-12-07).
//
// Every window of the console writes its live chart state (the JSON the view-menu callback keeps
// in #popout-snapshot) into the "sync" Store, which lives in localStorage and so is shared by
// every window of the site. When ANOTHER window writes it, the browser fires a storage event, the
// Store here takes the new value, and the reader below hands it to the server callback
// _apply_sync, which sets this window's controls to match.
//
// Loop guards, because applying a state changes this window's own state, which it then writes:
//   - a message carries the id of the window that wrote it; a window ignores its own;
//   - for 3 seconds after applying another window's state, every state this window passes
//     through is ABSORBED (remembered, never written): the controls settle in several steps,
//     and echoing a half-settled state back once undid a newer click in the other window;
//   - the first state a window sees after loading is not written, so opening or reloading a
//     window never overwrites the other window's chart;
//   - a message older than this page's load is ignored, so a stale value left in localStorage by
//     a closed window is not applied on load.

(function () {
  var WINDOW_ID = Math.random().toString(36).slice(2);
  var LOADED_AT = Date.now();
  var last = null;          // the last state this window wrote or applied
  var seen = false;         // has this window reported its first state yet?
  var applying = null;      // the other window's state being applied, if any
  var applyingSince = 0;

  window.dash_clientside = Object.assign({}, window.dash_clientside, {
    consoleSync: {
      write: function (json) {
        var no = window.dash_clientside.no_update;
        if (!json) return no;
        if (!seen) { seen = true; last = json; return no; }      // page load: report nothing
        if (applying !== null) {
          // Settling after an apply: remember the state reached, write nothing.
          if (Date.now() - applyingSince < 3000) { last = json; return no; }
          applying = null;
          // A state that is merely where the apply settled is not a change of this window's own.
          if (json === last) return no;
        }
        if (json === last) return no;
        last = json;
        return {src: WINDOW_ID, state: json, t: Date.now()};
      },
      read: function (msg) {
        var no = window.dash_clientside.no_update;
        if (!msg || msg.src === WINDOW_ID || !msg.state) return no;
        if ((msg.t || 0) < LOADED_AT) return no;                  // left over from before load
        if (msg.state === last) return no;                        // already in this state
        applying = msg.state;
        applyingSince = Date.now();
        return msg.state;
      },
    },
  });
})();

// LEGEND PARTS in the "Realised / unrealised" chart: each legend item ("realised" or
// "unrealised" under a leg's group title) stands for TWO traces, the part's positive and negative
// halves, which share meta.pair. Plotly would toggle only the half that carries the legend item,
// so the click is handled here: both halves are shown or hidden together. Group-title clicks
// (the whole leg) carry no single item and are left to Plotly.
//
// TRADE MARKERS (2026-12-29): "buys" and "sells" share their leg's legend group, so Plotly switched
// the whole leg off with them. meta.trade names each one, and a click on it switches that one alone.
// A click on the leg itself still takes its markers along, but the ones switched off by hand stay
// off when the leg returns, and when the server redraws the chart (a new window, other units).
(function () {
  var off = {};                      // meta.trade -> true, the markers switched off by hand
  var drawn = null;                  // the figure they were last applied to
  function reapply(gd) {
    if (gd.data === drawn) return;
    drawn = gd.data;
    var idx = [];
    gd.data.forEach(function (t, i) {
      if (t.meta && t.meta.trade && off[t.meta.trade] && t.visible !== "legendonly") idx.push(i);
    });
    if (idx.length) window.Plotly.restyle(gd, {visible: "legendonly"}, idx);
  }
  function tradeClick(gd, data, tr) {
    var hide = tr.visible !== "legendonly", idx = [], vis = [];
    if (tr.meta && tr.meta.trade) {
      if (hide) off[tr.meta.trade] = true; else delete off[tr.meta.trade];
      window.Plotly.restyle(gd, {visible: hide ? "legendonly" : true}, [data.indexOf(tr)]);
      return;
    }
    data.forEach(function (t, i) {
      if (t.legendgroup !== tr.legendgroup) return;
      idx.push(i);
      vis.push(hide || (t.meta && t.meta.trade && off[t.meta.trade]) ? "legendonly" : true);
    });
    window.Plotly.restyle(gd, {visible: vis}, idx);
  }
  // HOVER (2026-12-29, user): on a trade marker, the trades of that day and nothing else; anywhere
  // else, the chart's own hover without the trades. Plotly has one hover mode at a time and would show
  // one of several markers on the same spot, so the mode is chosen from where the pointer is and the
  // label is written here. Plotly's resolved values are set directly, as a relayout on every move
  // would redraw the chart. The approach is viz/legend_filters.py's, which published pages use.
  function isTrade(t) { return !!(t && t.meta && t.meta.trade); }
  function chooseHover(gd, e) {
    var layout = gd._fullLayout;
    if (!layout || !gd.calcdata || e.buttons || !gd._fullData.some(isTrade)) return;
    var box = gd.getBoundingClientRect(), k = layout.width / box.width || 1;
    var px = (e.clientX - box.left) * k, py = (e.clientY - box.top) * k;
    var xa = layout.xaxis, ya = layout.yaxis, near = null, best = 10;
    var marks = gd.calcdata.filter(function (cd) {
      return cd[0] && isTrade(cd[0].trace) && cd[0].trace.visible === true; });
    marks.forEach(function (cd) {
      cd.forEach(function (p) {
        var far = Math.hypot(xa._offset + xa.c2p(p.x) - px, ya._offset + ya.c2p(p.y) - py);
        if (far < best) { best = far; near = {day: p.x, trace: cd[0].trace}; }
      });
    });
    var mode = near ? "closest" : gd.layout.hovermode;
    // Plotly clears only the kind of label it is about to draw, so the other kind would stay.
    if (layout.hovermode !== mode) {
      gd.querySelectorAll(".hoverlayer").forEach(function (h) { h.replaceChildren(); });
    }
    layout.hovermode = mode;
    var label = null;
    if (near) {
      // As many trades as fit beside the chart, at about 62 pixels each. The Trades tab lists them all.
      var found = [], most = Math.max(2, Math.min(8, Math.floor((layout.height - 60) / 62)));
      marks.forEach(function (cd) {
        var t = cd[0].trace;
        cd.forEach(function (p, i) { if (p.x === near.day) found.push([+t.customdata[i], t.text[i]]); });
      });
      found.sort(function (a, b) { return b[0] - a[0]; });
      label = new Date(near.day).toLocaleDateString("en-GB",
        {day: "2-digit", month: "short", year: "numeric", timeZone: "UTC"}) + "<br>" +
        found.slice(0, most).map(function (f) { return f[1]; }).join("<br><br>") +
        (found.length > most ? "<br><br>and " + (found.length - most) + " smaller trades" : "") +
        "<extra></extra>";
    }
    gd._fullData.forEach(function (t) {
      var given = gd.data[t.index] || {};
      if (isTrade(t)) t.hovertemplate = label || given.hovertemplate;
      // A "skip" set by the figure itself stays: the lower half of a band has nothing to say.
      t.hoverinfo = isTrade(t) === !!near ? given.hoverinfo || "all" : "skip";
    });
  }
  function attach(gd) {
    if (!gd || gd.dataset.pairLegend || !gd.on) return;
    gd.dataset.pairLegend = "1";
    gd.on("plotly_afterplot", function () { reapply(gd); });
    // Capture: before Plotly's own handler sees the move (as in viz/legend_filters.py).
    gd.addEventListener("mousemove", function (e) { chooseHover(gd, e); }, true);
    gd.on("plotly_legendclick", function (ev) {
      var tr = ev.data && ev.data[ev.curveNumber];
      var pair = tr && tr.meta && tr.meta.pair;
      // A click on a group TITLE arrives with the group's first trace; only an item click has
      // its own legend text equal to the trace's name, so anything else is left to Plotly.
      var target = ev.event && ev.event.target;
      var onTitle = target && target.closest && target.closest(".legendtitle");
      var leg = tr && tr.legendgroup, marked = leg && ev.data.some(function (t) {
        return t.legendgroup === leg && t.meta && t.meta.trade; });
      if (tr && !pair && !onTitle && ((tr.meta && tr.meta.trade) || marked)) {
        tradeClick(gd, ev.data, tr);
        return false;
      }
      if (!pair || onTitle) return true;
      var idx = [], hide = tr.visible !== "legendonly";
      ev.data.forEach(function (t, i) { if (t.meta && t.meta.pair === pair) idx.push(i); });
      window.Plotly.restyle(gd, {visible: hide ? "legendonly" : true}, idx);
      return false;
    });
  }
  new MutationObserver(function () {
    attach(document.querySelector("#chart .js-plotly-plot"));
  }).observe(document.documentElement, {childList: true, subtree: true});
})();

// A theme header's ⋮ and its open menu sit inside <summary> (so the menu shows even when the
// group is folded), whose default click folds the group: cancelled for them, as for the header's
// marker and name (console_cols.js).
document.addEventListener("click", function (e) {
  if (e.target.closest && e.target.closest("summary .row-kebab, summary .row-menu")) e.preventDefault();
}, true);

// IMMEDIATE TICK FEEDBACK (2026-12-07): a watch-list tick flips the moment it is clicked and
// shows a "pending" ring until the server's re-render replaces it (about a second). The server
// stays the source of truth: its re-render sets the real state, so a click it rejects simply
// flips back.
document.addEventListener("click", function (e) {
  var box = e.target.closest && e.target.closest(".cmp-box, .menu-chip");
  if (!box) return;
  box.classList.toggle("on");
  box.classList.add("pending");
}, true);


// THE WATCH LIST'S ONE CLICK LISTENER (2026-12-07). Row controls carry data-act / data-key /
// data-part instead of Dash pattern-matching ids (components/watchlist.py _attrs explains why:
// ~650 such ids made every click block the browser for seconds). A click on any of them writes
// {act, key, part, ts} to the "wl-click" Store; ts makes a repeat click on the same control a
// new value. Controls inside a theme header (<summary>) also cancel the fold.
document.addEventListener("click", function (e) {
  var el = e.target.closest && e.target.closest("#watchlist [data-act], #row-pop [data-act]");
  if (!el || !window.dash_clientside || !window.dash_clientside.set_props) return;
  if (el.closest("summary")) e.preventDefault();
  // A ⋮: place the one floating menu (#row-pop) just under the clicked ⋮, inside the panel.
  if (el.classList.contains("row-kebab")) {
    var pop = document.getElementById("row-pop"), panel = document.querySelector(".watch-panel");
    if (pop && panel) {
      var b = el.getBoundingClientRect(), pr = panel.getBoundingClientRect();
      // Keep the anchor outside Dash's replaced style prop and inside the viewport.
      panel.style.setProperty("--row-pop-top", Math.max(8, Math.min(b.bottom + 4, window.innerHeight - 330)) + "px");
      panel.style.setProperty("--row-pop-left", Math.max(8, Math.min(Math.max(pr.left + 8, b.right - 310), window.innerWidth - 334)) + "px");
    }
  }
  window.dash_clientside.set_props("wl-click", {data: {
    act: el.getAttribute("data-act"), key: el.getAttribute("data-key"),
    part: el.getAttribute("data-part"), ts: Date.now()}});
}, true);


// APPLY THE TICKS (2026-12-07): the server sends only WHICH tickers and themes are on the chart
// ("wl-marks"); this sets each marker's class, without Dash rebuilding the 161-row list. Runs
// again whenever the list itself is re-rendered, so a fresh list is marked at once.
window.dash_clientside = Object.assign({}, window.dash_clientside);
window.dash_clientside.consoleSync = Object.assign({}, window.dash_clientside.consoleSync, {
  applyMarks: function (marks) {
    if (!marks) return window.dash_clientside.no_update;
    var tick = new Set(marks.tickers || []), theme = new Set(marks.themes || []);
    document.querySelectorAll("#watchlist .cmp-box[data-act]").forEach(function (b) {
      var act = b.getAttribute("data-act");
      // The overview row's select / deselect-all box (2026-12-07): ticked while anything is
      // on the chart at all.
      var on = act === "allToggle" ? (tick.size > 0 || theme.size > 0)
        : (act === "cmpTheme" ? theme : tick).has(b.getAttribute("data-key"));
      b.classList.toggle("on", on);
      b.classList.remove("pending");
      b.textContent = on ? "\u2713" : "+";
    });
    return Date.now();
  },
});

// Dismiss the floating chart controls using the same store as the close button.
(function () {
  function closeMenu() {
    var pop = document.getElementById("row-pop");
    if (pop && pop.getClientRects().length && window.dash_clientside && window.dash_clientside.set_props) {
      window.dash_clientside.set_props("wl-click", {data: {act: "rowmenuClose", ts: Date.now()}});
    }
  }
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeMenu(); });
  document.addEventListener("click", function (e) {
    if (!e.target.closest("#row-pop, .row-kebab")) closeMenu();
  });
})();
