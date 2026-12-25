// The Calls page's "In table" tick boxes (app/pages/calls.py, 2026-12-24).
//
// Each tick carries the Themes columns it stands for in data-keys, joined by \u0002: one speaker's
// column, or all of a call's. The `persp-hidden` store lists the HIDDEN columns; a "*|doc" entry hides
// a whole call. The rules are those of app/components/table_view.py (is_hidden, set_shown): change
// them together. Everything happens in the browser, so a click never redraws the list.
(function () {
    var hidden = { cols: [], subs: [] };
    var SEP = "\u0002";

    function keysOf(tick) { return (tick.getAttribute("data-keys") || "").split(SEP).filter(Boolean); }
    function callKey(key) { return "*|" + key.slice(key.indexOf("|") + 1); }
    function ticks() { return Array.prototype.slice.call(document.querySelectorAll(".table-tick")); }

    // Every column behind the rows shown, once each.
    function shownKeys() {
        var seen = {};
        ticks().forEach(function (t) { keysOf(t).forEach(function (k) { seen[k] = true; }); });
        return Object.keys(seen);
    }

    function draw(tick, keys, gone) {
        var on = keys.filter(function (k) { return !gone[k] && !gone[callKey(k)]; }).length;
        var cls = !keys.length || !on ? "pick-off" : on === keys.length ? "pick-on" : "pick-some";
        tick.classList.remove("pick-on", "pick-some", "pick-off");
        tick.classList.add(cls);
    }

    function paint(next) {
        if (next) hidden = { cols: next.cols || [], subs: next.subs || [] };
        var gone = {};
        hidden.cols.forEach(function (k) { gone[k] = true; });
        ticks().forEach(function (t) { draw(t, keysOf(t), gone); });
        var master = document.querySelector(".table-tick-all");
        if (master) draw(master, shownKeys(), gone);
    }

    // Show or hide `keys`, leaving every other column as it was. A whole-call entry is spelled out as
    // the call's own columns first, so showing one speaker of a hidden call leaves the rest hidden; a
    // call that ends up fully hidden is stored as its "*" entry.
    function setShown(keys, show) {
        var gone = {}, calls = {};
        hidden.cols.forEach(function (k) { gone[k] = true; });
        // A call's full column list is on its own row, or gathered from its speakers' rows.
        ticks().forEach(function (t) {
            keysOf(t).forEach(function (k) { (calls[callKey(k)] = calls[callKey(k)] || {})[k] = true; });
        });
        keys.forEach(function (k) {
            var c = callKey(k), members = Object.keys(calls[c] || {});
            if (gone[c]) { delete gone[c]; members.forEach(function (m) { gone[m] = true; }); }
            if (show) delete gone[k]; else gone[k] = true;
        });
        Object.keys(calls).forEach(function (c) {
            var members = Object.keys(calls[c]);
            // Only a call row lists every speaker; without one (one row per expert, or a search) the
            // speakers are kept one by one.
            var whole = ticks().some(function (t) { return keysOf(t).length === members.length && t.closest(".calls-call-row"); });
            if (whole && members.every(function (m) { return gone[m]; })) {
                members.forEach(function (m) { delete gone[m]; });
                gone[c] = true;
            }
        });
        paint({ cols: Object.keys(gone).sort(), subs: hidden.subs });
        window.dash_clientside.set_props("persp-hidden", { data: hidden });
    }

    document.addEventListener("click", function (ev) {
        var t = ev.target.closest && ev.target.closest(".table-tick, .table-tick-all");
        if (!t) return;
        // From empty or a dash, a click ticks everything under it; from ticked, it clears it.
        setShown(t.classList.contains("table-tick-all") ? shownKeys() : keysOf(t), !t.classList.contains("pick-on"));
    });

    window.tableTicks = { paint: paint };
})();
