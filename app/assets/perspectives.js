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
    });

    // Scroll a newly drawn source passage into view, once per drawing.
    new MutationObserver(function () {
        var el = document.querySelector(".src-target:not([data-scrolled])");
        if (el) {
            el.setAttribute("data-scrolled", "1");
            setTimeout(function () { el.scrollIntoView({ block: "center", behavior: "smooth" }); }, 120);
        }
    }).observe(document.documentElement, { childList: true, subtree: true });
})();
