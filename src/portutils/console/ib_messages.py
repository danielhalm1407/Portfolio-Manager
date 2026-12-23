"""IBKR messages in plain words, for the suggested-orders panel's State pop-up (plan 10-10).

TWS reports a refused or held order through ``error()`` as a code and a terse message, e.g.
"201: Order rejected - reason:...". The panel shows that message as received, then what it
usually means and what to do about it. The codes below are the ones this project has met
(see the order log, ``rebalance_live.md`` and the probes) plus the common order-entry ones;
anything else falls back to a generic explanation, so an unknown code is still shown in full.

Pure: no TWS, no files.
"""

from __future__ import annotations

import re

# code -> (what it means, what to do). Kept short: the pop-up is a hover card, not a manual.
KNOWN: dict[int, tuple[str, str]] = {
    103: ("Duplicate order id: TWS already has an order with this id from this client.",
          "Use Send now to submit it again; it gets a fresh id."),
    110: ("The price does not conform to the instrument's minimum tick.",
          "Market orders do not hit this; re-send, and report it if it repeats."),
    200: ("No security definition: IBKR could not match the contract (symbol, exchange or "
          "currency).", "Check the line in config/contract_map.yaml, then use Send now."),
    201: ("Order rejected by IBKR (margin, permissions, a closed or restricted market, or a "
          "KID / PRIIPs block on this product).",
          "Read the reason after the code; fix it if it names a cause, then use Send now."),
    202: ("Order cancelled, by us (a replacement or Send now), by you in TWS, or by IBKR.",
          "Nothing to do if it was replaced; otherwise use Send now."),
    321: ("TWS refused the request as malformed (often a field this account type rejects).",
          "Use Send now; report it if it repeats."),
    354: ("No market data subscription for this instrument.",
          "Orders still work; only the price shown may be stale."),
    366: ("No historical data request found (follows a refused history request).",
          "Harmless for orders: the price came from another request."),
    399: ("Order message, usually a warning that it will execute at the next open.",
          "Nothing to do: the order is working."),
    2188: ("Up-to-the-second historical data needs another subscription.",
           "Harmless for orders: the price is read again by conId."),
    10311: ("Accepted, but held in TWS for manual confirmation (Transmit).",
            "Confirm it in TWS, or switch off that precaution in TWS's API settings."),
}

# The order verdicts suggest_orders records from wait_for_order_ack, in plain words.
VERDICTS: dict[str, str] = {
    "FILLED": "Filled at IBKR.",
    "WORKING": "Working at IBKR: it executes at once while its market is open, else at the next open.",
    "PENDING_OPEN": "Accepted; waiting for its market to open.",
    "HELD": "Held in TWS for manual confirmation.",
    "REJECTED": "Rejected by IBKR: see the message below.",
    "NO_ANSWER": "TWS did not answer in time. The order may still be working: Refresh to see.",
}


def parse_code(text) -> int | None:
    # ============================================================================
    # THE IBKR CODE IN A MESSAGE: the first 3-5 digit number, as TWS writes it ("201: ...",
    # "IB Error 37: 2188 - ..."). In the second form the first number is the request id, so
    # a number followed by " - " (the "code - message" form) wins over a bare leading one.
    # ============================================================================
    if not text:
        return None
    s = str(text)
    m = re.search(r"\b(\d{3,5})\s+-\s", s)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{3,5})\b", s)
    return int(m.group(1)) if m else None


def explain(text, verdict: str | None = None) -> dict:
    """{"message", "meaning", "action", "code"} for a State pop-up; empty strings when unknown.

    ``text`` is the message as received from IBKR (or None). ``verdict`` is the acknowledgement
    verdict, used when there is no message at all."""
    code = parse_code(text)
    meaning, action = KNOWN.get(code, ("", ""))
    if text and not meaning:
        # Unknown code: still useful to say what kind of thing it is and how to recover.
        meaning = "A message from IBKR this console does not have an explanation for yet."
        action = "If the order is not working, use Send now to submit it again."
    if not text and verdict:
        meaning = VERDICTS.get(str(verdict).upper(), "")
    return {"message": str(text or ""), "meaning": meaning, "action": action, "code": code}
