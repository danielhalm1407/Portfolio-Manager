// Watch-list column behaviour that only the browser can do (10-02 checkpoint, second round).
//
//   1. placeColPop — a Dash clientside callback that puts the per-column ⋮ menu directly
//      under the ⋮ that was clicked. The server decides WHAT the menu shows; only the
//      browser knows WHERE that button is.
//   2. Column resizing — drag the handle on a header cell's right edge. The width is written
//      as CSS variables on #watchlist (--w-<col> = px, --g-<col> = 0 so it stops growing),
//      which every row's cells read. #watchlist itself is never re-rendered (only its
//      children are), so the widths survive every filter and sort. Kept in localStorage.

window.dash_clientside = Object.assign({}, window.dash_clientside, {
  console: {
    placeColPop: function () {
      var t = window.dash_clientside.callback_context.triggered_id;
      if (!t || !t.col) return window.dash_clientside.no_update;
      // Dash renders a pattern-matching id as JSON with its keys sorted.
      var btn = document.getElementById(JSON.stringify({col: t.col, type: "colmenu"}));
      var panel = document.querySelector(".watch-panel");
      if (!btn || !panel) return window.dash_clientside.no_update;
      var b = btn.getBoundingClientRect(), p = panel.getBoundingClientRect();
      // Panel-relative, and kept inside the panel's right edge so the menu is never clipped.
      var left = Math.min(b.left - p.left + panel.scrollLeft, panel.scrollWidth - 290);
      return {left: Math.max(4, left) + "px", top: (b.bottom - p.top + panel.scrollTop + 4) + "px"};
    },
  },
});

(function () {
  var KEY = "console.colWidths";
  var MIN = 36;          // px: narrower than this and a number cannot be read at all
  var drag = null;       // {col, startX, startW}

  function list() { return document.getElementById("watchlist"); }

  // The narrowest the whole row may get before #watchlist scrolls sideways: every visible
  // column's minimum added up. The minimums are read from the browser's COMPUTED min-width, so
  // style.css stays the one place they are set; a column dragged to a custom width counts at
  // that width (it no longer squeezes). The symbol column is included, so with the list squeezed
  // its name shortens first and the numbers keep their full width.
  function fitColumns() {
    var l = list(), head = l && l.querySelector(".wl-head");
    if (!head) return;
    var width = 12;   // the row's own padding
    Array.from(head.children).forEach(function (cell) {
      var key = Array.from(cell.classList).find(function (c) { return c.indexOf("c-") === 0; });
      if (!key) return;
      var min = parseFloat(getComputedStyle(cell).minWidth) || MIN;
      var custom = parseFloat(l.style.getPropertyValue("--w-" + key.slice(2)));
      width += (Number.isFinite(custom) ? Math.max(min, custom) : min) + 6;   // + column gap
    });
    var value = width + "px";
    // Only write when it changes: this runs from a MutationObserver, and a needless write would
    // keep re-triggering layout work on every watch-list re-render.
    if (l.style.getPropertyValue("--wl-data-min") !== value) l.style.setProperty("--wl-data-min", value);
  }

  function setWidth(col, px) {
    var l = list();
    if (!l) return;
    l.style.setProperty("--w-" + col, px + "px");
    l.style.setProperty("--g-" + col, "0");
    fitColumns();
  }

  function saved() {
    try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; }
  }

  // Re-apply saved widths whenever #watchlist (re)appears, e.g. after a page navigation.
  new MutationObserver(function () {
    var l = list();
    fitColumns();
    if (!l || l.dataset.widthsApplied) return;
    l.dataset.widthsApplied = "1";
    var w = saved();
    Object.keys(w).forEach(function (c) { setWidth(c, w[c]); });
  }).observe(document.documentElement, {childList: true, subtree: true});

  document.addEventListener("mousedown", function (e) {
    var h = e.target.closest ? e.target.closest(".col-resize") : null;
    if (!h) return;
    var cell = h.parentElement;
    drag = {col: h.getAttribute("data-col"), startX: e.clientX,
            startW: cell.getBoundingClientRect().width};
    document.body.classList.add("resizing");
    e.preventDefault();
    e.stopPropagation();   // not a row drag, not a sort click
  }, true);

  document.addEventListener("mousemove", function (e) {
    if (!drag) return;
    setWidth(drag.col, Math.max(MIN, Math.round(drag.startW + e.clientX - drag.startX)));
  });

  document.addEventListener("mouseup", function () {
    if (!drag) return;
    var w = saved();
    var v = list().style.getPropertyValue("--w-" + drag.col);
    if (v) { w[drag.col] = parseFloat(v); localStorage.setItem(KEY, JSON.stringify(w)); }
    drag = null;
    document.body.classList.remove("resizing");
  });

  // Double-click a handle to give that column back its automatic width.
  document.addEventListener("dblclick", function (e) {
    var h = e.target.closest ? e.target.closest(".col-resize") : null;
    if (!h) return;
    var col = h.getAttribute("data-col"), l = list(), w = saved();
    l.style.removeProperty("--w-" + col);
    l.style.removeProperty("--g-" + col);
    delete w[col];
    fitColumns();
    localStorage.setItem(KEY, JSON.stringify(w));
  });
})();

// A symbol or theme name in a group's header row is a show/hide button for the chart. It sits
// inside <summary>, whose default click action is to fold the group — so the default is
// cancelled for these buttons only. Dash still receives the click (React listens separately),
// and clicking anywhere else on the header still folds and unfolds the group.
document.addEventListener("click", function (e) {
  if (e.target.closest && e.target.closest("summary .sym-btn, summary .cmp-box")) e.preventDefault();
}, true);
