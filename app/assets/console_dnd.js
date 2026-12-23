// Drag-and-drop re-theming for the console watch list (plan 10-02).
//
// Native HTML5 drag events, delegated from the document so they keep working after Dash
// re-renders the list (the rows are replaced on every render; listeners on them would be lost).
// A row carries data-ticker and draggable="true"; a theme group carries data-theme. On a drop,
// the pair is handed to the Dash store "theme-drop" through dash_clientside.set_props, and the
// server callback that owns theme_overrides.yaml does the rest. Nothing here writes anything.

(function () {
  // The ticker being dragged. dataTransfer would carry it too, but it is unreadable during
  // dragover in some browsers, and dragover is where the drop target is highlighted.
  var dragging = null;

  function groupOf(el) {
    return el && el.closest ? el.closest("[data-theme]") : null;
  }

  function clearHighlight() {
    document.querySelectorAll(".wl-group.drop-target").forEach(function (g) {
      g.classList.remove("drop-target");
    });
  }

  document.addEventListener("dragstart", function (e) {
    var row = e.target.closest ? e.target.closest("[data-ticker]") : null;
    if (!row) return;
    dragging = row.getAttribute("data-ticker");
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", dragging);
    row.classList.add("dragging");
  });

  document.addEventListener("dragover", function (e) {
    if (!dragging) return;
    var g = groupOf(e.target);
    if (!g) return;
    // preventDefault is what marks this element as a valid drop target.
    e.preventDefault();
    clearHighlight();
    g.classList.add("drop-target");
  });

  document.addEventListener("drop", function (e) {
    var g = groupOf(e.target);
    if (!dragging || !g) return;
    e.preventDefault();
    var payload = {ticker: dragging, theme: g.getAttribute("data-theme"), ts: Date.now()};
    // ts makes every drop a NEW value, so dropping the same ticker on the same group twice
    // (e.g. after an undo) still fires the callback.
    if (window.dash_clientside && window.dash_clientside.set_props) {
      window.dash_clientside.set_props("theme-drop", {data: payload});
    }
  });

  document.addEventListener("dragend", function () {
    dragging = null;
    clearHighlight();
    document.querySelectorAll(".dragging").forEach(function (r) { r.classList.remove("dragging"); });
  });
})();
