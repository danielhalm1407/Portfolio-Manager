"""Rebalance sessions and the sizing explanations of the suggested-orders panel (plan 10-10).

A SESSION is one rebalance: the target book's rows as computed at one moment, which of them
were sent, and what became of each order. The daily run makes one a day; "New rebalance" in
the panel makes another; Refresh recomputes a session in place. Sessions are kept, so the panel
can switch back to "this morning's" or "yesterday's" rebalance the way the chart switches views.

FILE SHAPE. A session is the same JSON payload ``suggest_orders`` has always written
(``suggested_<date>.json``: book, targets, reserve, status, orders, ...) plus three keys:
``id`` (YYYYMMDD-HHMMSS, London time), ``kind`` (daily | manual) and ``created_at``. A legacy
``suggested_<date>.json`` therefore reads as a session too (``from_payload``), so the runs made
before this plan appear in the menu without being rewritten.

SIZING WITH PENDING ORDERS (AC-5). A rebalance run while orders are still working must not
size against the holdings alone: the working orders will move them. ``size_row`` takes the
held quantity AND the pending quantity (signed, all clients) and sizes the order from their
sum, so a second rebalance in a day trades only what is still missing. The start weight it
reports is the weight IF the working orders fill at the latest price; the weight actually held
now is reported beside it, for the panel's circled "!" pop-up.

Pure: the folder is a parameter; no TWS.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

# Sizing guards of a target book (config/target_books.yaml overrides them): a change smaller
# than MIN_TURNOVER is not worth the spread; one larger than MAX_TURNOVER is capped to it.
MIN_TURNOVER = 0.001
MAX_TURNOVER = 0.10

# Order states that mean "this row has been sent and must not be sent again from this session".
SENT_STATES = {"sent", "WORKING", "FILLED", "PENDING_OPEN", "HELD", "Submitted", "PreSubmitted",
               "Filled", "PartiallyFilled", "Sent"}


# ----------------------------------------------------------------------------------------
# SIZING
# ----------------------------------------------------------------------------------------

def pending_by_symbol(working: pd.DataFrame | None, exclude_order_ids=()) -> dict[str, float]:
    # ============================================================================
    # SIGNED QUANTITY STILL TO FILL, per symbol, from a get_open_orders_data frame (all
    # clients). BUY is +, SELL is -; a partly filled order counts only its remainder.
    # Options are left out: the equity sleeve is sized here, the hedge by its premium.
    # `exclude_order_ids` drops orders about to be cancelled (Execute now replaces them).
    # ============================================================================
    out: dict[str, float] = {}
    if working is None or len(working) == 0 or "symbol" not in working.columns:
        return out
    skip = {int(i) for i in exclude_order_ids if i is not None}
    for _, r in working.iterrows():
        if str(r.get("secType") or "STK") == "OPT":
            continue
        if r.get("orderId") is not None and not pd.isna(r.get("orderId")) and int(r["orderId"]) in skip:
            continue
        total = float(r.get("totalQuantity") or 0.0)
        filled = float(r.get("filled") or 0.0) if not pd.isna(r.get("filled", np.nan)) else 0.0
        left = max(total - filled, 0.0)
        sign = -1.0 if str(r.get("action", "")).upper() == "SELL" else 1.0
        out[r["symbol"]] = out.get(r["symbol"], 0.0) + sign * left
    return out


def size_row(target_w: float, held_qty: float, pending_qty: float, px: float, net_liq: float,
             in_target: bool = True, min_turnover: float = MIN_TURNOVER,
             max_turnover: float = MAX_TURNOVER) -> dict:
    # ============================================================================
    # ONE EQUITY ROW, sized from held + pending (see SIZING WITH PENDING ORDERS above).
    #   start_weight  weight if the working orders fill at `px` (what the panel shows)
    #   held_weight   weight of what is actually held now
    #   units         whole shares to trade now, after the turnover gates
    #   end_weight    start_weight + this order
    #   status        OK / SKIP ... / CLOSE ..., in rebalance_live's vocabulary
    #   end_note      why end_weight differs from target_w ("" when it does not, materially)
    # A holding outside the target is closed whatever the gates say: that is a decision
    # about the position's existence, not a drift correction (rebalance_live's rule).
    # ============================================================================
    if px is None or not np.isfinite(px) or px <= 0 or not net_liq:
        return {"start_weight": None, "held_weight": None, "units": 0, "end_weight": None,
                "status": "SKIP no mark", "end_note": "No price, so no order: the target "
                                                      "cannot be sized."}
    after_pending = held_qty + pending_qty
    held_w = held_qty * px / net_liq
    start_w = after_pending * px / net_liq
    diff = target_w - start_w
    note = ""
    if not in_target:
        # Close what will be held once the working orders fill.
        units = -int(np.trunc(after_pending))
        status = "CLOSE not in target" if units else "SKIP nothing left to close"
    elif abs(diff) < min_turnover:
        units, status = 0, f"SKIP below min_turnover ({min_turnover:.2%})"
        note = (f"End weight = start weight: the change ({diff:+.2%}) is below the minimum "
                f"turnover ({min_turnover:.2%}).")
    else:
        step = diff
        if abs(diff) > max_turnover:
            # CAPPED (user decision 2026-12-07): move by the maximum, and say so; the rest
            # follows at the next rebalance.
            step = np.sign(diff) * max_turnover
            note = (f"Capped: the change ({diff:+.2%}) is above the maximum turnover "
                    f"({max_turnover:.2%}), so this order moves the weight by {step:+.2%}.")
        raw = step * net_liq / px
        units = int(np.trunc(raw))
        status = "OK" if units else "SKIP rounds to zero shares"
        if not units:
            note = (f"End weight = start weight: the change ({diff:+.2%}) is {raw:+.2f} shares, "
                    f"which rounds to 0.")
    end_w = start_w + units * px / net_liq
    if not note and in_target and abs(end_w - target_w) > 0.0005:
        # Whole-share rounding moved it noticeably (0.05% or more) away from the target.
        note = f"Rounded to whole shares: {end_w:.2%} instead of {target_w:.2%}."
    return {"start_weight": start_w, "held_weight": held_w, "units": units, "end_weight": end_w,
            "status": status, "end_note": note}


def start_note(held_w, start_w, pending_qty: float, pending_desc: str = "") -> str:
    """The Start wgt pop-up: shown only when working orders make the two weights differ."""
    if not pending_qty or held_w is None or start_w is None:
        return ""
    side = "buy" if pending_qty > 0 else "sell"
    return (f"If the open orders fill: {start_w:.2%}. Held now: {held_w:.2%}. Working: "
            f"{side} {abs(pending_qty):,.0f}" + (f" ({pending_desc})" if pending_desc else "")
            + ".")


# ----------------------------------------------------------------------------------------
# SESSIONS
# ----------------------------------------------------------------------------------------

def new_id(now: dt.datetime) -> str:
    """Session id from its London creation time: sorts by time, reads as a date."""
    return f"{now:%Y%m%d-%H%M%S}"


def label(session: dict) -> str:
    """Menu label: '7 Dec 2026 · 18:00 daily'."""
    sid = str(session.get("id") or "")
    try:
        t = dt.datetime.strptime(sid, "%Y%m%d-%H%M%S")
        when = f"{t.day} {t:%b %Y} · {t:%H:%M}"
    except ValueError:
        when = sid
    return f"{when} {session.get('kind') or ''}".strip()


def from_payload(payload: dict, fallback_id: str = "") -> dict:
    # A legacy suggested_<date>.json (no id / kind): its run time becomes the id.
    s = dict(payload)
    if not s.get("id"):
        try:
            t = pd.Timestamp(s.get("generated_at"))
            # London wall-clock time, like a new session's id.
            if t.tzinfo is not None:
                t = t.tz_convert("Europe/London").tz_localize(None)
            s["id"] = new_id(t.to_pydatetime())
        except (ValueError, TypeError):
            s["id"] = fallback_id
    s.setdefault("kind", "daily")
    s.setdefault("created_at", s.get("generated_at", ""))
    return s


def save(folder: Path, session: dict) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{session['id']}.json"
    path.write_text(json.dumps(session, indent=2, default=str) + "\n", encoding="utf-8")
    return path


def load(folder: Path, session_id: str) -> dict | None:
    path = Path(folder) / f"{session_id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def list_sessions(folder: Path, legacy_folder: Path | None = None) -> list[dict]:
    # ============================================================================
    # EVERY SESSION, NEWEST FIRST, as {"id", "label", "kind"}. Legacy suggested_<date>.json
    # files from `legacy_folder` are listed too, unless a session already covers that run.
    # ============================================================================
    out: dict[str, dict] = {}
    for p in sorted(Path(folder).glob("*.json")) if Path(folder).exists() else []:
        s = json.loads(p.read_text(encoding="utf-8"))
        out[s["id"]] = {"id": s["id"], "label": label(s), "kind": s.get("kind", "")}
    if legacy_folder is not None:
        for p in sorted(Path(legacy_folder).glob("suggested_*.json")):
            s = from_payload(json.loads(p.read_text(encoding="utf-8")), p.stem)
            if s.get("session_id") in out or s["id"] in out:
                continue
            out[s["id"]] = {"id": s["id"], "label": label(s), "kind": s["kind"],
                            "legacy": str(p)}
    return sorted(out.values(), key=lambda x: x["id"], reverse=True)


def is_sent(row: dict) -> bool:
    """A row this session already sent (and that did not fail): never sent twice."""
    if not row.get("order_id"):
        return False
    state = str(row.get("state") or row.get("ack") or row.get("sent_status") or "")
    return state in SENT_STATES or state == ""


def keep_sent(old_rows: list[dict], new_rows: list[dict]) -> list[dict]:
    # ============================================================================
    # REFRESH KEEPS WHAT WAS SENT (AC-1). A recomputed row whose instrument this session
    # already sent keeps the sent row's size, order id, acknowledgement and fire time: the
    # fresh sizing would net the working order out and show 0, hiding what was sent. Rows
    # not sent take the fresh numbers. Matched by row id (symbol and security type).
    # ============================================================================
    # Keyed by row_id(symbol, sec_type), not the stored id: a run written before sessions used
    # ids like "5mvl-buy-0", and must still match its instrument's row (a roll-out keeps its id).
    def key(r):
        if r.get("symbol") and not str(r.get("id", "")).endswith("-roll"):
            return row_id(r["symbol"], r.get("sec_type"))
        return r.get("id")
    sent = {key(r): r for r in old_rows if is_sent(r)}
    out = []
    for r in new_rows:
        o = sent.pop(key(r), None)
        if o is None:
            out.append(r)
            continue
        keep = {k: o.get(k) for k in ("units", "order_id", "perm_id", "ack", "reason_ib",
                                      "fires_at", "sent_status", "sent_at", "instrument",
                                      "price", "con_id")}
        # A sent row shows the weights of the order as sent (before -> after it fills), so the
        # fresh "if the open orders fill" note would describe a different picture: it is
        # replaced by one about this order.
        held = r.get("held_weight")
        note = (f"Sent in this session: {o.get('start_weight') or 0:.2%} before it, "
                f"{o.get('end_weight') or 0:.2%} once it fills."
                + (f" Held now: {held:.2%}." if held is not None else ""))
        out.append({**r, **keep, "status": "SENT", "end_weight": o.get("end_weight"),
                    "start_weight": o.get("start_weight"), "held_weight": held,
                    "start_note": "", "end_note": note})
    # A sent row whose instrument no longer appears (e.g. its target was removed) stays visible,
    # under the current id scheme so the panel's controls address it.
    out.extend({**o, "id": key(o), "status": "SENT"} for o in sent.values())
    return out


def row_id(symbol: str, sec_type: str) -> str:
    """Stable across refreshes: one row per instrument and security type."""
    return f"{str(symbol).lower()}-{str(sec_type or 'STK').lower()}"
