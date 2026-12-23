// Chart expansion opens a separate, LIVE chart page (/chart) on the chart's current state; the
// dashboard's own controls stay alive and unchanged, and the two windows are independent.
(function () {
  var KEY = "console.chartHeightPx", active = false;
  function grid() { return document.getElementById("console-grid"); }
  function resize() { window.dispatchEvent(new Event("resize")); }
  function setHeight(height) {
    var g = grid();
    if (!g) return;
    // Keep a usable chart and at least 120px for orders; smaller windows can scroll.
    var max = Math.max(320, window.innerHeight - g.getBoundingClientRect().top - 140);
    g.style.setProperty("--chart-h", Math.max(320, Math.min(max, height)) + "px");
    resize();
  }
  function saveHeight() {
    try { localStorage.setItem(KEY, parseFloat(grid().style.getPropertyValue("--chart-h"))); }
    catch (_) { /* Layout still works when browser storage is disabled. */ }
  }
  // Expand opens the chart in its own window: the /chart page, which is the whole chart panel
  // (controls, legend switch, date slider) with live callbacks, opened on the chart's CURRENT
  // state. That state is the JSON the view-menu callback keeps in #popout-snapshot; it travels
  // as base64 in the ?state= query, which Dash pages passes to the page's layout() function.
  // The window is opened inside the click handler itself, so popup blockers allow it.
  function expand(on) {
    if (!on) return;
    var snap = document.getElementById("popout-snapshot");
    var json = snap && snap.textContent ? snap.textContent : "";
    // UTF-8 safe base64: view names can hold non-ASCII text (the default's "—").
    var state = json ? btoa(unescape(encodeURIComponent(json))) : "";
    window.open("/chart" + (state ? "?state=" + encodeURIComponent(state) : ""), "_blank",
                "popup,width=1300,height=900,resizable=yes,scrollbars=yes");
  }
  new MutationObserver(function () {
    var g = grid(), value;
    if (!g || g.style.getPropertyValue("--chart-h")) return;
    try { value = parseFloat(localStorage.getItem(KEY)); } catch (_) { return; }
    if (Number.isFinite(value)) setHeight(value);
  }).observe(document.documentElement, {childList: true, subtree: true});
  document.addEventListener("click", function (e) {
    if (e.target.id === "chart-expand") expand(e.target.getAttribute("aria-expanded") !== "true");
  });
  document.addEventListener("pointerdown", function (e) {
    if (!e.target.classList.contains("row-splitter")) return;
    active = true;
    e.target.setPointerCapture(e.pointerId);
    document.body.classList.add("resizing-rows");
    e.preventDefault();
  });
  document.addEventListener("pointermove", function (e) {
    if (active && grid()) setHeight(e.clientY - grid().getBoundingClientRect().top);
  });
  function finish() {
    if (!active) return;
    active = false;
    document.body.classList.remove("resizing-rows");
    if (grid()) saveHeight();
    resize();
  }
  document.addEventListener("pointerup", finish);
  document.addEventListener("pointercancel", finish);
  window.addEventListener("blur", finish);
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") expand(false);
    if (!e.target.classList.contains("row-splitter") || !["ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    var height = document.querySelector(".chart-panel").getBoundingClientRect().height;
    setHeight(height + (e.key === "ArrowDown" ? 20 : -20));
    saveHeight();
  });
})();

// "Controls ▴ / ▾" in the chart head: folds every control row under it away so the plot gets
// the panel's height. A class on .chart-panel (CSS does the hiding), remembered in
// localStorage so a reload keeps the choice. The controls stay mounted while hidden, so every
// Dash callback that reads them keeps working.
(function () {
  var KEY = "console.chartControlsCollapsed";
  function apply(collapsed) {
    var panel = document.querySelector(".chart-panel"),
        btn = document.getElementById("chart-controls-toggle");
    if (!panel || !btn) return;
    panel.classList.toggle("controls-collapsed", collapsed);
    btn.textContent = collapsed ? "Controls ▾" : "Controls ▴";
    btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
    // Plotly sizes itself to its container only on a window resize event.
    window.dispatchEvent(new Event("resize"));
  }
  function stored() {
    try { return localStorage.getItem(KEY) === "1"; } catch (_) { return false; }
  }
  document.addEventListener("click", function (e) {
    if (!e.target.closest || !e.target.closest("#chart-controls-toggle")) return;
    var collapsed = !document.querySelector(".chart-panel").classList.contains("controls-collapsed");
    try { localStorage.setItem(KEY, collapsed ? "1" : "0"); } catch (_) { /* storage off: still toggles */ }
    apply(collapsed);
  });
  // Re-apply the saved choice once the page's layout has been rendered by Dash.
  new MutationObserver(function () {
    var btn = document.getElementById("chart-controls-toggle");
    if (!btn || btn.dataset.applied) return;
    btn.dataset.applied = "1";
    apply(stored());
  }).observe(document.documentElement, {childList: true, subtree: true});
})();


// The page tabs in the nav (Console / Themes / Conviction): mark the open one, so the tab row
// reads as tabs. Dash navigates with history.pushState, which fires no event, so the check also
// runs after every click and whenever the page content changes.
(function () {
  function mark() {
    var here = window.location.pathname;
    document.querySelectorAll("nav a").forEach(function (a) {
      var path = new URL(a.href, window.location.origin).pathname;
      a.classList.toggle("active", path === here);
    });
  }
  document.addEventListener("click", function () { setTimeout(mark, 0); });
  window.addEventListener("popstate", mark);
  new MutationObserver(mark).observe(document.documentElement, {childList: true, subtree: true});
})();
