"""ORDER EDITS (plan 10-09) — the pure rules behind the suggested-orders editor.

The editor's input for each row is the % of the book the instrument should be AFTER the
rebalance. These functions decide what the editor shows and what a save sends:

  allocation_status   how far the targets are from 100% ("x% left to allocate" / "over-
                      allocated by x%" / "fully allocated"), counting the hedge-and-cash
                      reserve the target book keeps outside the pie (5%)
  addable             which watch-list tickers can be added (those not already rows)
  edited_targets      the editor's rows as {ticker: fraction}
  changed_symbols     which rows the user actually changed, so "Execute now" can fast-track
                      just those instead of the whole rebalance

Pure: no IO.
"""

from __future__ import annotations

TOLERANCE = 1e-4      # 0.01%: a rounding difference, not an allocation gap


def allocation_status(targets: dict[str, float], reserve: float = 0.0) -> tuple[str, float, bool]:
    # ============================================================================
    # (message, gap, is_full). gap > 0 means weight still to allocate; gap < 0 means the
    # targets exceed 100%. The reserve (puts and cash) counts towards the 100%.
    # ============================================================================
    gap = 1.0 - reserve - sum(float(w or 0.0) for w in targets.values())
    if abs(gap) <= TOLERANCE:
        return "fully allocated", 0.0, True
    if gap > 0:
        return f"{gap:.2%} left to allocate", gap, False
    return f"over-allocated by {-gap:.2%}", gap, False


def addable(watchlist, current) -> list[str]:
    """Watch-list tickers not already in the orders, sorted. Nothing outside the watch list."""
    have = set(current)
    return sorted(t for t in set(watchlist) if t and t not in have)


def edited_targets(rows: list[dict]) -> dict[str, float]:
    # Editor rows carry "target_pct" in PERCENT (what the user types); returned as fractions.
    # A blank cell is a cancelled row: target 0 (sell any holding).
    out = {}
    for r in rows:
        v = r.get("target_pct")
        out[str(r["symbol"])] = (float(v) / 100.0) if v not in (None, "") else 0.0
    return out


def changed_symbols(original: dict[str, float], edited: dict[str, float]) -> set[str]:
    """Rows whose target differs from the suggestion, plus rows added or removed."""
    keys = set(original) | set(edited)
    return {k for k in keys
            if abs(float(original.get(k, 0.0)) - float(edited.get(k, 0.0))) > TOLERANCE}
