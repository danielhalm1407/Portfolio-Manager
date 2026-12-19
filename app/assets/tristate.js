/* Three-state "select all" tick boxes (skill: .claude/skills/tick-box-select-all, plan 17-10).
 *
 * WHY THIS FILE EXISTS
 * A master tick box shows a horizontal dash when only some rows are ticked. That dash is the
 * checkbox's `indeterminate` state, which is a DOM PROPERTY, not an HTML attribute: Dash can't set
 * it from a layout or a server callback. So the server marks the master's wrapper with
 *     <div class="tri" data-state="all|some|none"> ... <input type="checkbox"> ... </div>
 * and this script copies data-state onto the input's `indeterminate` property whenever the page
 * changes. One observer serves every page (Add calls, the orders panel, anything later).
 *
 * The browser clears `indeterminate` itself on the next click, and the server callback then
 * writes the new data-state ("all" or "none"), so the two never disagree for long.
 */
(function () {
    // Apply data-state to every master tick box currently in the page.
    function sync() {
        var boxes = document.querySelectorAll(".tri[data-state]");
        for (var i = 0; i < boxes.length; i++) {
            var input = boxes[i].querySelector('input[type="checkbox"]');
            if (input) {
                // Only "some" is the dash; "all" and "none" are the ordinary checked / unchecked.
                input.indeterminate = boxes[i].getAttribute("data-state") === "some";
            }
        }
    }

    // Dash re-renders parts of the page at any time, so watch for new nodes and for data-state
    // changes rather than running once on load. Batched to one sync per animation frame.
    var pending = false;
    function schedule() {
        if (pending) { return; }
        pending = true;
        window.requestAnimationFrame(function () { pending = false; sync(); });
    }

    function start() {
        new MutationObserver(schedule).observe(document.body, {
            childList: true, subtree: true, attributes: true, attributeFilter: ["data-state"]
        });
        sync();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
