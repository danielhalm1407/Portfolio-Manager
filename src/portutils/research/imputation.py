"""Imputed returns from scores, and the kernel density behind the sidebar's frequency charts.

Pure: takes ScoreRows and numbers, returns numbers. app/pages/themes.py draws the charts.

THE MAPPING (user spec, 2026-12-14)
-----------------------------------
For a question (sub-theme) whose experts stated numbers, three ANCHORS are taken from them:
bear (the low end), base (the middle), bull (the high end). The -100..+100 score scale is then
laid over the return distribution QUANTILE-WISE, not linearly in returns:

    score -100  ->  10th percentile  = bear
    score    0  ->  50th percentile  = base
    score +100  ->  90th percentile  = bull
    score  s    ->  quantile q = 0.5 + 0.4 * s / 100

and the return at quantile q is read off a SPLIT-NORMAL fitted through the three anchors: a
normal below the base with sigma (base - bear) / z90, another above with sigma (bull - base) / z90,
where z90 = 1.2816 is the 90th-percentile z-score. Equal score steps are therefore small steps
near the middle and stretch in the tails, which is what "interpolated quantile-wise" means.

An imputed answer is an INTERVAL, not a point: the score is widened by an amount that depends
on the extraction confidence (high +/-5, medium +/-12, low +/-25 score points) and both ends are
mapped. A number the expert actually stated replaces the imputation for that answer.
"""

from __future__ import annotations

import math
from statistics import NormalDist, median

_Z90 = NormalDist().inv_cdf(0.90)          # 1.2816: the 10th / 90th percentile z-score
_HALF_WIDTH = {"high": 5, "medium": 12, "low": 25}

# Units that express a RETURN and so can be anchored together; levels (KOSPI 10,000), yields
# and growth rates are not returns until code converts them (planned: price-target conversion).
_RETURN_UNITS = ("return", "% a year")


def is_return_unit(unit: str) -> bool:
    u = (unit or "").lower()
    return any(k in u for k in _RETURN_UNITS)


def return_view(o: dict) -> dict:
    # ============================================================================
    # THE RETURN-LIKE BOUNDS OF ONE OUTCOME, {low, mid, high} in % (any subset).
    #   - A stated return ("% equity return", "% a year") is used as given.
    #   - A level target converted by portutils.research.targets carries
    #     outcome["implied"]; its PER-YEAR return from TODAY's level is used, so a
    #     3-5 year KOSPI floor sits on the same scale as a 12-month return, and
    #     the view is priced from where the market is now, not where it was.
    #   - Anything else (yields, growth rates) gives {}.
    # ============================================================================
    o = o or {}
    if is_return_unit(o.get("unit", "")):
        return {k: o[k] for k in ("low", "mid", "high") if o.get(k) is not None}
    imp = o.get("implied") or {}
    pa = imp.get("now_pa") or {}
    return {k: v for k, v in pa.items() if v is not None}


def anchors(answers) -> dict | None:
    # ============================================================================
    # BEAR / BASE / BULL from the stated return numbers of one question's answers.
    #   bear = the lowest stated low (or mid), bull = the highest stated high (or mid),
    #   base = the median of the stated mids (or the midpoint of bear and bull).
    # None when fewer than two distinct values exist: one number cannot span a range.
    # ============================================================================
    lows, mids, highs = [], [], []
    for r in answers:
        # Stated returns and converted level targets alike (return_view above).
        o = return_view(r.outcome)
        if o.get("low") is not None:
            lows.append(o["low"])
        if o.get("mid") is not None:
            mids.append(o["mid"])
        if o.get("high") is not None:
            highs.append(o["high"])
    pool = lows + mids + highs
    if len(set(pool)) < 2:
        return None
    bear = min(lows + mids)
    bull = max(highs + mids)
    base = median(mids) if mids else (bear + bull) / 2
    # Keep the anchors ordered even if the mids sit outside the stated bounds.
    base = min(max(base, bear), bull)
    return {"bear": bear, "base": base, "bull": bull, "n": len(pool)}


def score_to_quantile(score: float) -> float:
    """-100 -> 0.10, 0 -> 0.50, +100 -> 0.90, linear in between (clipped to the score range)."""
    s = max(-100.0, min(100.0, float(score)))
    return 0.5 + 0.4 * s / 100.0


def quantile_to_return(q: float, a: dict) -> float:
    """The split-normal through the anchors, evaluated at quantile q."""
    z = NormalDist().inv_cdf(min(max(q, 1e-6), 1 - 1e-6))
    sigma = (a["base"] - a["bear"]) / _Z90 if z < 0 else (a["bull"] - a["base"]) / _Z90
    return a["base"] + sigma * z


def impute(row, a: dict) -> tuple[float, float, float, str]:
    # ============================================================================
    # ONE ANSWER -> (low, mid, high, how). A stated return wins ("stated"), then a
    # converted level target ("target", per year from today's level); otherwise
    # the score and its confidence band are mapped through the split-normal ("imputed").
    # ============================================================================
    # A stated return, or a level target converted to a per-year return from today, wins.
    o = return_view(row.outcome)
    if o:
        vals = [o[k] for k in ("low", "mid", "high") if o.get(k) is not None]
        mid = o.get("mid") if o.get("mid") is not None else sum(vals) / len(vals)
        how = "target" if (row.outcome or {}).get("implied") else "stated"
        return min(vals), mid, max(vals), how
    w = _HALF_WIDTH.get(row.confidence, 12)
    lo = quantile_to_return(score_to_quantile(row.score - w), a)
    hi = quantile_to_return(score_to_quantile(row.score + w), a)
    mid = quantile_to_return(score_to_quantile(row.score), a)
    return lo, mid, hi, "imputed"


def kde(points, grid, weights=None, bandwidth=None):
    # ============================================================================
    # GAUSSIAN KERNEL DENSITY on `grid`, scaled to integrate to len(points) so it
    # overlays a count histogram directly (density x n x bin width = expected count).
    # Bandwidth: Silverman's rule, floored so a handful of identical points still
    # draws a visible bump rather than a spike.
    # ============================================================================
    pts = [float(p) for p in points]
    n = len(pts)
    if n == 0:
        return [0.0 for _ in grid]
    w = [1.0] * n if weights is None else [float(x) for x in weights]
    total_w = sum(w) or 1.0
    if bandwidth is None:
        mean = sum(pts) / n
        sd = math.sqrt(sum((p - mean) ** 2 for p in pts) / max(n - 1, 1)) if n > 1 else 0.0
        span = (max(grid) - min(grid)) if len(grid) > 1 else 1.0
        bandwidth = max(1.06 * sd * n ** (-1 / 5), span / 25)
    h = bandwidth
    norm = 1.0 / (h * math.sqrt(2 * math.pi))
    out = []
    for x in grid:
        dens = sum(wi * norm * math.exp(-0.5 * ((x - p) / h) ** 2) for p, wi in zip(pts, w)) / total_w
        out.append(dens * n)
    return out
