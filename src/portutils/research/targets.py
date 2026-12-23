"""Level targets -> implied returns, measured from the level when the view was given.

Pure: numbers and dates in, numbers out. The levels come from
src/pipelines/fetch_reference_levels.py (Yahoo closes cached beside the ledger); the console and
the playground call `enrich` when they load the ledger.

WHY FROM THE CALL DATE (user spec, 2026-12-14)
----------------------------------------------
A target is a view about the path from where the market stood WHEN IT WAS SAID. "KOSPI 1,200"
said at 1,000 is a +20% call. If the index has since fallen to 800, the same target now implies
+50% from here. Both numbers matter: the first is what the commentator actually forecast and is
what any later scoring of their record must use; the second is what the view implies for a
position opened today. Both are kept; the page shows "now (at call)", e.g. "+50% (+20%)".

ANNUALISING
-----------
A 3-5 year index floor and a 12-month equity return are not comparable as totals. Each total is
also given per year, (1 + total) ** (1 / years) - 1, with `years` read from the unit text (the
middle of a range, or the time to the end of a named year). Implied-return anchoring
(portutils.research.imputation) uses the per-year figure from today's level.

WHAT IS NOT CONVERTED
---------------------
Growth rates ("% EPS growth") and anything without a reference series in
config/outcome_references.yaml stay as stated.

YIELDS (plan 17-11, user 2026-12-18)
------------------------------------
A yield target is a rates view, not a price target, so it is converted differently: a reference
with `kind: yield` turns it into the expected return on a bond of that tenor over the horizon,

    return % ~= yield_then x years  -  duration x (target - yield_then)

the carry earned plus the price change from the yield move (first-order, modified duration). A
view of "10y at 3.5% by end-2027" said at 4.2% is a +9.6% total over ~1y (4.2 carry + 8.2 x 0.7).
Without a horizon in the unit ("near term", "long term") one year is assumed and marked.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from datetime import date


def match_reference(unit: str, references: list[dict]) -> dict | None:
    """The first reference whose `match` text appears in the unit (case-insensitive), or None."""
    u = (unit or "").lower()
    for ref in references:
        if ref.get("match", "").lower() in u:
            return ref
    return None


def parse_years(unit: str, doc_date: str) -> float | None:
    # ============================================================================
    # THE HORIZON IN YEARS, read from the unit text:
    #   "3-5 years" -> 4.0 (the middle), "5 years" -> 5.0, "12m" / "12 months" -> 1.0,
    #   "2027" / "end-2027" -> years from the call date to 31 Dec 2027.
    # None when the text names no horizon; callers then show totals only.
    # ============================================================================
    u = (unit or "").lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(?:years|yrs|y)\b", u)
    if m:
        return (float(m.group(1)) + float(m.group(2))) / 2
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:years|yrs|year)\b", u)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+)\s*(?:m|months)\b", u)
    if m:
        return float(m.group(1)) / 12
    m = re.search(r"\b(20\d\d)\b", u)
    if m:
        # A named year means "by the end of it": count from the call date to 31 December.
        end = date(int(m.group(1)), 12, 31)
        days = (end - date.fromisoformat(doc_date[:10])).days
        return max(days, 1) / 365.25
    return None


def level_on(series: list[tuple[str, float]], day: str) -> tuple[str, float] | None:
    """The last (date, close) on or before `day` in a date-sorted series, or None."""
    dates = [d for d, _ in series]
    i = bisect_right(dates, day[:10]) - 1
    return series[i] if i >= 0 else None


def _pct(target: float, level: float) -> float:
    return (target / level - 1.0) * 100.0


def _per_year(total_pct: float, years: float | None) -> float | None:
    if not years or total_pct <= -100:
        return None
    return ((1 + total_pct / 100.0) ** (1.0 / years) - 1.0) * 100.0


def convert(outcome: dict, ref: dict, then: tuple[str, float], now: tuple[str, float], doc_date: str) -> dict:
    # ============================================================================
    # ONE OUTCOME'S IMPLIED RETURNS. Returns the dict stored under outcome["implied"]:
    #   name, ticker            the reference series ("KOSPI", "^KS11")
    #   level_then / date_then  last close on or before the call date
    #   level_now / date_now    the latest close
    #   years                   horizon from the unit, or None
    #   target                  {low, mid, high} the speaker's own levels (a yield in %, an
    #                           index level), so the page can show target beside today's level
    #   at_call / now           {low, mid, high} total % from each level to the target
    #   at_call_pa / now_pa     the same per year (None without a horizon)
    # Only the bounds the speaker gave are converted.
    # ============================================================================
    years = parse_years(outcome.get("unit", ""), doc_date)
    out = {"name": ref.get("name", ref.get("ticker")), "ticker": ref["ticker"],
           "date_then": then[0], "level_then": then[1], "date_now": now[0], "level_now": now[1],
           "years": years, "at_call": {}, "now": {}, "at_call_pa": {}, "now_pa": {},
           # The stated levels themselves (user, 2026-12-19: a rate view should show its target
           # rate next to the current rate, not only the bond return it converts to).
           "target": {k: outcome[k] for k in ("low", "mid", "high") if outcome.get(k) is not None}}
    if ref.get("kind") == "yield":
        # A yield view: bond return from carry plus duration x yield move (module doc, YIELDS).
        # No horizon in the unit means one year, flagged so the text can say so.
        out["kind"] = "yield"
        out["assumed_1y"] = years is None
        out["years"] = years = years or 1.0
        dur = float(ref.get("duration", 8.0))
        for k in ("low", "mid", "high"):
            v = outcome.get(k)
            if v is None:
                continue
            out["at_call"][k] = bond_return(then[1], v, years, dur)
            out["now"][k] = bond_return(now[1], v, years, dur)
            out["at_call_pa"][k] = out["at_call"][k] / years
            out["now_pa"][k] = out["now"][k] / years
        return out
    for k in ("low", "mid", "high"):
        v = outcome.get(k)
        if v is None:
            continue
        out["at_call"][k] = _pct(v, then[1])
        out["now"][k] = _pct(v, now[1])
        out["at_call_pa"][k] = _per_year(out["at_call"][k], years)
        out["now_pa"][k] = _per_year(out["now"][k], years)
    return out


def bond_return(yield_from: float, yield_target: float, years: float, duration: float) -> float:
    # ============================================================================
    # EXPECTED TOTAL RETURN (%) ON A BOND whose yield moves from `yield_from` to
    # `yield_target` (both in %) over `years`: the carry (yield x years) plus the
    # first-order price change (-duration x move). Simple, not compounded: over a
    # one-to-two-year horizon the convexity and roll-down terms are small next to
    # the uncertainty in the view itself.
    # ============================================================================
    return yield_from * years - duration * (yield_target - yield_from)


def enrich(rows, references: list[dict], levels: dict[str, list[tuple[str, float]]]):
    # ============================================================================
    # ADD outcome["implied"] TO EVERY ROW WHOSE UNIT HAS A REFERENCE SERIES.
    # Rows are returned as new objects (dataclasses.replace) so the caller's
    # ledger rows are never mutated. A row whose series has no close on or
    # before its call date is left as it is.
    # ============================================================================
    from dataclasses import replace
    out = []
    for r in rows:
        o = r.outcome or {}
        ref = match_reference(o.get("unit", ""), references) if o else None
        series = levels.get(ref["ticker"]) if ref else None
        then = level_on(series, r.doc_date) if series else None
        if not then:
            out.append(r)
            continue
        implied = convert(o, ref, then, series[-1], r.doc_date)
        out.append(replace(r, outcome={**o, "implied": implied}))
    return out


def implied_text(implied: dict) -> str:
    """'KOSPI 5,064 at call, 5,064 now: +97% (+97%) to target · 18.5% (18.5%) a year over 4y'."""
    def n(x):
        return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}".rstrip("0").rstrip(".")

    def pct(x):
        return f"{x:+.0f}%" if abs(x) >= 10 else f"{x:+.1f}%"

    k = "mid" if "mid" in implied["now"] else next(iter(implied["now"]), None)
    if k is None:
        return ""
    if implied.get("kind") == "yield":
        # A yield view reads as a bond return: "US 10y yield 4.20% at call, 4.15% now, target
        # 3.50%: bond return +9.4% (+9.8%) over 1y (assumed)". The target rate sits beside the
        # current one (user, 2026-12-19); rows converted before 2026-12-19 carry no target and
        # read as before.
        span = f"{round(implied['years'], 1):g}y" + (" (assumed)" if implied.get("assumed_1y") else "")
        tgt = (implied.get("target") or {}).get(k)
        return (f"{implied['name']} {implied['level_then']:.2f}% at call, {implied['level_now']:.2f}% now"
                + (f", target {tgt:.2f}%" if tgt is not None else "")
                + f": bond return {pct(implied['now'][k])} ({pct(implied['at_call'][k])}) over {span}")
    # The target level sits beside today's, as for yields (user, 2026-12-19).
    tgt = (implied.get("target") or {}).get(k)
    text = (f"{implied['name']} {n(implied['level_then'])} at call, {n(implied['level_now'])} now"
            + (f", target {n(tgt)}" if tgt is not None else "")
            + f": {pct(implied['now'][k])} ({pct(implied['at_call'][k])}) to target")
    if implied["now_pa"].get(k) is not None:
        text += (f" · {pct(implied['now_pa'][k])} ({pct(implied['at_call_pa'][k])}) a year over "
                 f"{round(implied['years'], 1):g}y")
    return text


def case_value(outcome: dict, bound: str) -> tuple[float | None, str, str]:
    # ============================================================================
    # WHAT A BEAR / BASE / BULL CELL SHOWS for one bound ("low" / "mid" / "high"):
    # (value, label, unit). A converted level target shows its RETURN to target from
    # today's level, with the return from the level on the call date in brackets
    # (user, 2026-12-14: "+97% (+97%)", never "10,000"); anything else shows the
    # stated number in its own unit.
    # ============================================================================
    o = outcome or {}
    imp = o.get("implied") or {}
    if imp.get("now", {}).get(bound) is not None:
        now, then = imp["now"][bound], imp["at_call"][bound]

        def pct(x):
            return f"{x:+.0f}%" if abs(x) >= 10 else f"{x:+.1f}%"
        # A yield view's number is a bond return (17-11); keep the "% to" prefix so the page's
        # return formatting (it keys on units starting "% to") treats it like other targets.
        what = f"% to {imp['name']} target" + (", as 10y bond return" if imp.get("kind") == "yield" else "")
        return now, f"{pct(now)} ({pct(then)})", f"{what}, from today (from the call)"
    v = o.get(bound)
    if v is None:
        return None, "", o.get("unit", "")
    unit = o.get("unit", "")
    n = f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"
    return v, f"{n}%" if unit.startswith("%") else n, unit
