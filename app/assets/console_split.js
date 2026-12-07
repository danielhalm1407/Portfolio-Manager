// Draggable splitter between the chart column and the watch list (10-02 checkpoint feedback).
//
// The console grid's left column width lives in the CSS variable --left-w on #console-grid.
// Dragging the .splitter rewrites it; the last width is kept in localStorage so the layout
// survives a reload. Delegated from the document because Dash renders the grid after this
// script runs, and re-renders can replace it.

(function () {
  var KEY = "console.leftWidthPct";
  var MIN = 25, MAX = 75;   // percent of the grid; neither panel may be dragged away entirely
  var dragging = false;

  function grid() { return document.getElementById("console-grid"); }

  function apply(pct) {
    var g = grid();
    if (g) g.style.setProperty("--left-w", pct + "%");
  }

  // Re-apply the saved width whenever the grid (re)appears.
  new MutationObserver(function () {
    var saved = parseFloat(localStorage.getItem(KEY));
    var g = grid();
    if (g && !isNaN(saved) && !g.style.getPropertyValue("--left-w")) apply(saved);
  }).observe(document.documentElement, {childList: true, subtree: true});

  document.addEventListener("mousedown", function (e) {
    if (!e.target.classList || !e.target.classList.contains("splitter")) return;
    dragging = true;
    document.body.classList.add("resizing");
    e.preventDefault();   // no text selection while dragging
  });

  document.addEventListener("mousemove", function (e) {
    if (!dragging) return;
    var r = grid().getBoundingClientRect();
    var pct = Math.min(MAX, Math.max(MIN, (e.clientX - r.left) / r.width * 100));
    apply(pct.toFixed(1));
  });

  document.addEventListener("mouseup", function () {
    if (!dragging) return;
    dragging = false;
    document.body.classList.remove("resizing");
    var v = grid().style.getPropertyValue("--left-w");
    if (v) localStorage.setItem(KEY, parseFloat(v));
    // Plotly sizes itself to its container only on a window resize, so announce one.
    window.dispatchEvent(new Event("resize"));
  });
})();
