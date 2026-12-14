// Hover box for the theme perspectives page (app/pages/themes.py).
//
// Each scored chip carries data-tip-head / data-tip-summary / data-tip-quote attributes. The box
// is a single fixed-position element (#persp-tip) outside the table, because the table sits in a
// scrolling container that would clip an absolutely positioned tooltip near its edges.
// Delegated listeners on document: the table is redrawn by callbacks, so binding to the chips
// themselves would be lost on every redraw.
(function () {
    function tip() { return document.getElementById("persp-tip"); }

    function show(chip, ev) {
        var box = tip();
        if (!box) return;
        var head = chip.getAttribute("data-tip-head") || "";
        var summary = chip.getAttribute("data-tip-summary") || "";
        var quote = chip.getAttribute("data-tip-quote") || "";
        // Built with textContent, never innerHTML: summaries and quotes are data, not markup.
        box.textContent = "";
        var h = document.createElement("div"); h.className = "persp-tip-head"; h.textContent = head;
        var s = document.createElement("div"); s.textContent = summary;
        box.appendChild(h); box.appendChild(s);
        if (quote) {
            var q = document.createElement("div"); q.className = "persp-tip-quote"; q.textContent = "“" + quote + "”";
            box.appendChild(q);
        }
        box.style.display = "block";
        move(ev);
    }

    function move(ev) {
        var box = tip();
        if (!box || box.style.display !== "block") return;
        // Keep the box on screen: flip to the left / above the cursor near the right / bottom edge.
        var pad = 14, w = box.offsetWidth, h = box.offsetHeight;
        var x = ev.clientX + pad, y = ev.clientY + pad;
        if (x + w > window.innerWidth - 8) x = ev.clientX - w - pad;
        if (y + h > window.innerHeight - 8) y = ev.clientY - h - pad;
        box.style.left = Math.max(8, x) + "px";
        box.style.top = Math.max(8, y) + "px";
    }

    function hide() { var box = tip(); if (box) box.style.display = "none"; }

    document.addEventListener("mouseover", function (ev) {
        var chip = ev.target.closest && ev.target.closest("[data-tip-summary]");
        if (chip) show(chip, ev); else hide();
    });
    document.addEventListener("mousemove", move);
    document.addEventListener("scroll", hide, true);
})();
