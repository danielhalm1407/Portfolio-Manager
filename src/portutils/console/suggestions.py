"""Suggested orders: the schema the console's bottom panel and reasoning page render.

A suggested order is a trade the rules WOULD place over the coming period, together with the
case for it. Nothing here places anything; the console has no order buttons in plan 10-02.

WHERE THE FIELDS WILL COME FROM (later plans)
---------------------------------------------
Today every row is loaded from a dummy fixture (``app/demo/suggested_orders.yaml``). The field
names are chosen so the live source maps straight on, column for column, from
``pipelines.rebalance_live.build_orders``:

    start_weight      <- current_weight        what the book holds now
    suggested_weight  <- target_weight         what the policy asks for
    weight_change     <- end_weight - start_weight
    end_weight        <- current_weight + units * base_price / net_liq
                         i.e. the weight AFTER the live guards (min_turnover gate, whole-share
                         rounding, max_order_value refusal) — which is why it can differ from
                         suggested_weight, and why both are shown
    units             <- units
    price             <- base_price
    value             <- notional_base

The reason text will come from 02-02's rule rationale (``last_rationale``), the commentary and
sources from the Phase 9 theme briefs, and option rows' triggers from 10-03's pending-trigger
evaluator ("reopen by <date>, or earlier if IV < 18").
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Fields every row must carry. A row missing one of these would render as a blank cell that
# looks like a zero, so the loader refuses it instead.
REQUIRED = ("id", "symbol", "instrument", "units", "price", "start_weight",
            "suggested_weight", "end_weight", "reason_short")


@dataclass
class Source:
    id: int
    title: str
    ref: str = ""     # URL or repo path
    date: str = ""


@dataclass
class Claim:
    text: str
    sources: list[int] = field(default_factory=list)


@dataclass
class SuggestedOrder:
    id: str
    symbol: str
    instrument: str          # human label, e.g. "ES Dec18'26 7300 P" for an option leg
    units: float
    price: float
    start_weight: float
    suggested_weight: float
    end_weight: float
    reason_short: str
    sec_type: str = "STK"
    # Contract multiplier: 1 for a share, 50 for an ES option (price quoted in index points).
    # Without it an option row's value would be understated fifty-fold.
    multiplier: float = 1.0
    theme: str = ""
    # Hover card: three one-liners.
    thesis: str = ""
    risk: str = ""
    trigger: str = ""
    # Reasoning page sections.
    commentary: list[Claim] = field(default_factory=list)
    risks: list[Claim] = field(default_factory=list)
    sizing_and_triggers: list[str] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    demo: bool = True

    @property
    def value(self) -> float:
        """Trade value in USD: units x price x multiplier (negative for a sale)."""
        return float(self.units) * float(self.price) * float(self.multiplier)

    @property
    def weight_change(self) -> float:
        """The change actually implemented: end weight minus start weight."""
        return float(self.end_weight) - float(self.start_weight)


def _claims(items) -> list[Claim]:
    out = []
    for it in items or []:
        if isinstance(it, str):
            out.append(Claim(it))
        else:
            out.append(Claim(it["text"], list(it.get("sources") or [])))
    return out


def load_suggestions(data: dict) -> list[SuggestedOrder]:
    """Validate and build rows from a parsed fixture (``{"orders": [...]}``).

    Raises ValueError naming the row and the missing field, so a broken fixture fails loudly
    at startup instead of rendering a plausible-looking table with holes in it.
    """
    rows = []
    seen = set()
    for i, r in enumerate(data.get("orders") or []):
        missing = [f for f in REQUIRED if r.get(f) in (None, "")]
        if missing:
            raise ValueError(f"suggested order #{i} ({r.get('id', '?')}) missing {missing}")
        if r["id"] in seen:
            # The id is the reasoning page's URL; two rows sharing one would show the wrong case.
            raise ValueError(f"duplicate suggested-order id {r['id']!r}")
        seen.add(r["id"])
        summary = r.get("summary") or {}
        rows.append(SuggestedOrder(
            id=str(r["id"]), symbol=str(r["symbol"]), instrument=str(r["instrument"]),
            units=float(r["units"]), price=float(r["price"]),
            start_weight=float(r["start_weight"]), suggested_weight=float(r["suggested_weight"]),
            end_weight=float(r["end_weight"]), reason_short=str(r["reason_short"]),
            sec_type=str(r.get("sec_type", "STK")), multiplier=float(r.get("multiplier", 1.0)),
            theme=str(r.get("theme", "")),
            thesis=summary.get("thesis", ""), risk=summary.get("risk", ""),
            trigger=summary.get("trigger", ""),
            commentary=_claims(r.get("commentary")), risks=_claims(r.get("risks")),
            sizing_and_triggers=list(r.get("sizing_and_triggers") or []),
            sources=[Source(int(s["id"]), s["title"], s.get("ref", ""), str(s.get("date", "")))
                     for s in (r.get("sources") or [])],
            demo=bool(r.get("demo", True)),
        ))
    return rows
