// Theme perspectives page (app/pages/themes.py) and call page (app/pages/call.py).
//
// 1. HOVER BOX. Each scored chip carries data-tip-head / -summary / -quote / data-cell-key. The box
//    is one fixed-position element (#persp-tip) outside the table, because the table sits in a
//    scrolling container that would clip a tooltip near its edges. It is anchored beside the chip
//    (not the cursor) and stays open while the pointer moves into it, so its "View source →"
//    button can be clicked. That button reaches the server by writing the `persp-source-req`
//    Store with dash_clientside.set_props; the page's callbacks then open the transcript drawer.
// 2. SCROLL TO SOURCE. Whenever a transcript is drawn with a `.src-target` passage (the drawer,
//    or the call page opened with ?p=), it is scrolled into view once.
// Delegated listeners on document: the table and drawer are redrawn by callbacks, so binding to
// the elements themselves would be lost on every redraw.
(function () {
    var hideTimer = null;
    var currentKey = null;

    function tip() { return document.getElementById("persp-tip"); }

    function cancelHide() { if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; } }

    function scheduleHide() {
        cancelHide();
        // A short grace period lets the pointer travel from the chip into the box.
        hideTimer = setTimeout(function () {
            var box = tip();
            if (box) box.style.display = "none";
            currentKey = null;
        }, 220);
    }

    function show(chip) {
        var box = tip();
        if (!box) return;
        cancelHide();
        var key = chip.getAttribute("data-cell-key");
        if (key === currentKey && box.style.display === "block") return;
        currentKey = key;
        // Built with textContent, never innerHTML: summaries and quotes are data, not markup.
        box.textContent = "";
        var h = document.createElement("div"); h.className = "persp-tip-head";
        h.textContent = chip.getAttribute("data-tip-head") || "";
        var s = document.createElement("div");
        s.textContent = chip.getAttribute("data-tip-summary") || "";
        box.appendChild(h); box.appendChild(s);
        var quote = chip.getAttribute("data-tip-quote") || "";
        if (quote) {
            var q = document.createElement("div"); q.className = "persp-tip-quote";
            q.textContent = "“" + quote + "”";
            box.appendChild(q);
        }
        var foot = document.createElement("div"); foot.className = "persp-tip-foot";
        var btn = document.createElement("button"); btn.className = "persp-tip-view";
        btn.textContent = "View source →";
        btn.addEventListener("click", function () {
            if (window.dash_clientside && window.dash_clientside.set_props) {
                window.dash_clientside.set_props("persp-source-req", { data: { key: key, t: Date.now() } });
            }
            box.style.display = "none";
            currentKey = null;
        });
        foot.appendChild(btn); box.appendChild(foot);
        box.style.display = "block";
        place(box, chip.getBoundingClientRect());
    }

    function place(box, r) {
        // Right of the chip if there is room, else left; aligned to the chip's top, kept on screen.
        var w = box.offsetWidth, hgt = box.offsetHeight, gap = 8;
        var x = r.right + gap;
        if (x + w > window.innerWidth - 8) x = r.left - w - gap;
        var y = r.top - 4;
        if (y + hgt > window.innerHeight - 8) y = window.innerHeight - hgt - 8;
        box.style.left = Math.max(8, x) + "px";
        box.style.top = Math.max(8, y) + "px";
    }

    document.addEventListener("mouseover", function (ev) {
        if (!ev.target.closest) return;
        var chip = ev.target.closest("[data-tip-summary]");
        if (chip) { show(chip); return; }
        if (ev.target.closest("#persp-tip")) { cancelHide(); return; }
        if (currentKey) scheduleHide();
    });
    document.addEventListener("scroll", function (ev) {
        // Scrolling the table moves the chip away from the box: close it. Scrolling inside the
        // box or the transcript drawer does not.
        if (ev.target && ev.target.closest && (ev.target.closest(".src-drawer") || ev.target.closest("#persp-tip"))) return;
        var box = tip(); if (box) box.style.display = "none"; currentKey = null;
    }, true);

    // 3. INTERVIEWEE PICKER. The pill toggles its card; a click anywhere else closes it; typing
    //    filters the rows by their data-search text. All in the browser: no server round trip.
    //    Choosing a row is an ordinary Dash click (it selects that answer and redraws the sidebar).
    document.addEventListener("click", function (ev) {
        if (!ev.target.closest) return;
        var pill = ev.target.closest(".qp-who-pill");
        var insideCard = ev.target.closest(".qp-pop");
        var pick = pill ? pill.closest(".qp-pick") : null;
        // Close every open card except the one whose pill was just clicked (that one toggles).
        document.querySelectorAll(".qp-pick.open").forEach(function (el) {
            if (el !== pick && !(insideCard && el.contains(insideCard))) el.classList.remove("open");
        });
        if (pick) {
            pick.classList.toggle("open");
            var input = pick.querySelector(".qp-pop-search input");
            if (pick.classList.contains("open") && input) setTimeout(function () { input.focus(); }, 30);
        }
        // Picking a row closes its card (the Dash click then redraws the sidebar).
        if (ev.target.closest(".qp-pop-item")) {
            var open = ev.target.closest(".qp-pick"); if (open) open.classList.remove("open");
        }
    });
    document.addEventListener("input", function (ev) {
        // dcc.Input wraps the real <input> in a container, so match on the search box around it.
        if (!ev.target.closest || !ev.target.closest(".qp-pop-search")) return;
        var q = ev.target.value.trim().toLowerCase();
        var list = ev.target.closest(".qp-pop").querySelectorAll(".qp-pop-item");
        list.forEach(function (it) {
            var hay = it.getAttribute("data-search") || "";
            it.classList.toggle("hidden", q !== "" && hay.indexOf(q) === -1);
        });
    });
    document.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") document.querySelectorAll(".qp-pick.open").forEach(function (el) { el.classList.remove("open"); });
        if (ev.key === "Escape") document.querySelectorAll(".persp-view.open").forEach(function (el) { el.classList.remove("open"); });
    });

    // ============================================================================
    // ROW SORT / FILTER MENU. The button opens its card; the card is fixed-position
    // and placed under the button (the sticky row header would clip it otherwise).
    // Choosing an option is a normal Dash click; any other click closes the card.
    // ============================================================================
    document.addEventListener("click", function (ev) {
        var btn = ev.target.closest && ev.target.closest(".persp-view-btn");
        var inMenu = ev.target.closest && ev.target.closest(".persp-view-menu");
        document.querySelectorAll(".persp-view.open").forEach(function (el) {
            if (!btn || el !== btn.parentElement) el.classList.remove("open");
        });
        if (inMenu) { var v = inMenu.parentElement; setTimeout(function () { v.classList.remove("open"); }, 0); return; }
        if (!btn) return;
        ev.stopPropagation();
        var wrap = btn.parentElement, menu = wrap.querySelector(".persp-view-menu");
        wrap.classList.toggle("open");
        if (wrap.classList.contains("open")) {
            var r = btn.getBoundingClientRect();
            menu.style.top = Math.min(r.bottom + 4, window.innerHeight - menu.offsetHeight - 8) + "px";
            menu.style.left = Math.min(r.left, window.innerWidth - menu.offsetWidth - 8) + "px";
        }
    }, true);

    // ============================================================================
    // DRAG TO RESIZE (user, 2026-12-14): the question column, the commentator columns
    // (all together) and the header row. Handles are re-added whenever Dash redraws the
    // table; sizes are CSS variables on :root, so a redraw keeps them, and localStorage
    // keeps them across visits.
    // ============================================================================
    var SIZE_KEY = "persp-sizes";
    var sizes = {};
    try { sizes = JSON.parse(localStorage.getItem(SIZE_KEY) || "{}"); } catch (e) { sizes = {}; }
    function applySizes() {
        Object.keys(sizes).forEach(function (k) { document.documentElement.style.setProperty(k, sizes[k] + "px"); });
    }
    applySizes();
    function grip(th, cls, prop, axis, min, max, sign) {
        // One handle per header cell; dragging sets `prop` from the cell's starting size.
        // sign -1 (the sidebar's LEFT edge, 17-11): dragging left makes it wider.
        sign = sign || 1;
        if (!th || th.querySelector("." + cls)) return;
        var g = document.createElement("span");
        g.className = cls;
        g.title = "Drag to resize";
        // POINTER events, not mouse events: one code path for mouse, pen and touch (iPad sends
        // touch, which mousedown never sees). The pointer is captured by the handle, so the drag
        // keeps tracking even when the finger leaves the thin handle; CSS sets touch-action: none
        // on it so the browser does not scroll the table instead.
        g.addEventListener("pointerdown", function (ev) {
            ev.preventDefault(); ev.stopPropagation();
            try { g.setPointerCapture(ev.pointerId); } catch (e) {}
            var start = axis === "x" ? ev.clientX : ev.clientY;
            var base = axis === "x" ? th.getBoundingClientRect().width : th.getBoundingClientRect().height;
            g.classList.add("dragging"); document.body.classList.add("persp-resizing");
            function move(e) {
                var v = Math.max(min, Math.min(max, base + sign * ((axis === "x" ? e.clientX : e.clientY) - start)));
                sizes[prop] = Math.round(v); document.documentElement.style.setProperty(prop, sizes[prop] + "px");
            }
            function up() {
                g.classList.remove("dragging"); document.body.classList.remove("persp-resizing");
                g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); g.removeEventListener("pointercancel", up);
                try { localStorage.setItem(SIZE_KEY, JSON.stringify(sizes)); } catch (e) {}
            }
            g.addEventListener("pointermove", move); g.addEventListener("pointerup", up); g.addEventListener("pointercancel", up);
        });
        // A tap would otherwise bubble up as a click on the header cell.
        g.addEventListener("click", function (ev) { ev.stopPropagation(); });
        // A double-click puts that size back to the default.
        g.addEventListener("dblclick", function (ev) {
            ev.stopPropagation(); delete sizes[prop]; document.documentElement.style.removeProperty(prop);
            try { localStorage.setItem(SIZE_KEY, JSON.stringify(sizes)); } catch (e) {}
        });
        // The sidebar's handle goes FIRST, so its sticky float sits at the top-left of the panel
        // and stays there while the panel scrolls; header cells take theirs at the end, as before.
        if (sign === -1) { th.insertBefore(g, th.firstChild); } else { th.appendChild(g); }
    }
    function addGrips() {
        var head = document.querySelector(".persp-table .persp-group-row + tr");
        if (!head) return;
        grip(head.querySelector(".persp-corner"), "persp-grip-x", "--persp-rowhead-w", "x", 120, 600);
        head.querySelectorAll(".persp-colhead").forEach(function (th) { grip(th, "persp-grip-x", "--persp-col-w", "x", 56, 260); });
        grip(head.querySelector(".persp-corner"), "persp-grip-y", "--persp-head-h", "y", 40, 220);
        // The question sidebar's left edge (plan 17-11): drag to widen it up to 85% of the window.
        // It sets --panel-w, which the grid's right margin already follows.
        var panel = document.querySelector(".persp-panel-open");
        if (panel) grip(panel, "persp-grip-panel", "--panel-w", "x", 320, Math.round(window.innerWidth * 0.85), -1);
    }

    // Scroll a newly drawn source passage into view, once per drawing.
    new MutationObserver(function () {
        addGrips();
        // A Bear / Base / Bull summary click opens the sidebar focused on implied returns.
        var f = document.querySelector(".qp-focus:not([data-scrolled])");
        if (f) { f.setAttribute("data-scrolled", "1"); setTimeout(function () { f.scrollIntoView({ block: "start", behavior: "smooth" }); }, 150); }
        var el = document.querySelector(".src-target:not([data-scrolled])");
        if (el) {
            el.setAttribute("data-scrolled", "1");
            setTimeout(function () { el.scrollIntoView({ block: "center", behavior: "smooth" }); }, 120);
        }
    }).observe(document.documentElement, { childList: true, subtree: true });
})();
