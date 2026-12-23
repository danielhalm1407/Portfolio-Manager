"""SHARED PRICE STORE (plan .claude/plans/shared-price-store.md) — merging IBKR and Yahoo closes.

WHAT LIVES HERE
---------------
The rule that turns one instrument's IBKR close and Yahoo close into one combined series. It was
written for the personal-account price packets (``pipelines.cache_ibkr_personal``) and moved here
(2026-12-08) so the packets and the shared date x ticker store (``pipelines.build_price_store``)
apply the SAME rule rather than two copies of it.

UNITS AND THE AGREEMENT CHECK
-----------------------------
IBKR quotes some London listings in pence and some in pounds. Each IBKR series is scaled by the
factor (1, 100 or 1/100) that puts it on the Yahoo series' quote units, then the two are compared:
IBKR is used for the combined close only if the median gap is under 1%. A failed check keeps the
IBKR part (for inspection) but the combined close uses Yahoo, and the returned entry says why. Since
2026-12-19 that is reporting only: IBKR_ALWAYS keeps IBKR in the combined close (below).

COMBINED CLOSE: IBKR where IBKR has a close, Yahoo for every other day (the user's rule).

IBKR ALWAYS (user, 2026-12-19): "it should use IBKR whenever it has a close, even when Yahoo
disagrees". The agreement and day checks above still RUN, but with IBKR_ALWAYS they only
report: the entry's ibkr_rejected / days_disputed / ibkr_days_flagged say where IBKR and Yahoo
part, and the combined close keeps IBKR there. Known costs, accepted: AAPL's IBKR bars before
2005 miss the 2:1 split (2x Yahoo) and BARC's before 2004-04-16 are 100x, so long histories
carry those faults. IBKR_ALWAYS = False restores the overruling rule of 2026-12-08.

Pure: no IO. Callers read the raw pulls and write the results.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# The median IBKR / Yahoo gap above which the IBKR series is not trusted for the combined close.
AGREEMENT = 0.01
# The unit factors tried when matching IBKR to Yahoo: same units, pounds -> pence, pence -> pounds.
UNIT_FACTORS = (1.0, 100.0, 0.01)
# The one-day IBKR / Yahoo gap beyond which that day's IBKR close is overruled by Yahoo's.
# Close-timing differences between the two are normally well under 1%; 3% leaves room for a
# volatile day without letting a missed split or a units change through.
DAY_TOLERANCE = 0.03
# IBKR wins every day it has a close; the checks only report (module doc, IBKR ALWAYS).
IBKR_ALWAYS = True
# Tickers whose IBKR series is a DIFFERENT security (user, 2026-12-19). Their IBKR closes sit
# 7-600% away from Yahoo even in the last year (LQDA 605%, DOCT 194%, LPLA and ENVX 28%,
# PAVE 7%), which no data fault explains: the contract lookup found another listing. For
# these IBKR counts as "no IBKR data", so Yahoo fills every day; ibkr_close keeps the series
# for inspection. Remove a ticker once its IBKR contract is fixed.
IBKR_WRONG_LISTING = frozenset({"DOCT", "ENVX", "LPLA", "LQDA", "PAVE"})
# The smallest split ratio tested against the price jump (3-for-2; 1/1.5 for a reverse split).
SPLIT_MIN_RATIO = 1.5
# Trading days either side of Yahoo's split stamp searched for the actual price jump.
SPLIT_WINDOW = 3
# Largest log distance between the observed jump and the split ratio still read as the split.
SPLIT_MATCH = 0.15
# Log distance (0.5 ~ a 65% move) beyond which a close that both neighbours disagree with is a
# one-day bad print rather than a market move.
SPIKE = 0.5


def merge_closes(ib: pd.Series | None, yh: pd.Series | None,
                 agreement: float = AGREEMENT,
                 day_tolerance: float | None = DAY_TOLERANCE,
                 ibkr_always: bool | None = None,
                 ibkr_listing_ok: bool = True) -> tuple[pd.DataFrame, dict]:
    # ============================================================================
    # ONE INSTRUMENT'S MERGE. Returns
    #   frame  Date-indexed: ibkr_close (on Yahoo's units), yahoo_close, combined_close, source
    #   entry  the check's record: unit_factor, median_gap, max_gap, overlap_days, ibkr_used,
    #          ibkr_rejected (only when the check failed), ibkr_days_overruled, days_ibkr,
    #          days_yahoo, first, last
    # Either input may be None or empty; the frame is then the other source alone.
    # day_tolerance (2026-12-08): even when IBKR passes the median check, a DAY on which the
    # two disagree by more than this goes to Yahoo. Deep IBKR history carries its own faults
    # that a median over decades hides: AAPL's bars before 2005 miss the 2:1 split (2x Yahoo),
    # BARC's before 2004-04-16 are 100x. None turns the day check off.
    # ibkr_always (2026-12-19, default IBKR_ALWAYS): the checks report but never overrule, so
    # every day IBKR has a close keeps IBKR's close.
    # ibkr_listing_ok=False (a ticker in IBKR_WRONG_LISTING): IBKR priced another security, so
    # it is treated as no IBKR data at all and Yahoo fills every day.
    # ============================================================================
    ibkr_always = IBKR_ALWAYS if ibkr_always is None else ibkr_always
    ib = None if ib is None or ib.dropna().empty else ib.dropna().astype(float)
    yh = None if yh is None or yh.dropna().empty else yh.dropna().astype(float)
    entry: dict = {}
    used_ib = None
    if ib is not None and yh is not None:
        both = pd.concat([ib, yh], axis=1, keys=["ib", "y"]).dropna()
        if len(both):
            # The unit factor (1, 100, 1/100) that best matches IBKR to Yahoo's quote units.
            k = min(UNIT_FACTORS, key=lambda f: abs(np.log((both.ib * f / both.y).median())))
            ib = ib * k
            gap = (both.ib * k / both.y - 1).abs()
            entry.update(unit_factor=k, median_gap=float(gap.median()), max_gap=float(gap.max()),
                         overlap_days=len(both))
            used_ib = bool(gap.median() < agreement)
            if not used_ib:
                entry["ibkr_rejected"] = (f"median gap {gap.median():.2%} vs Yahoo exceeds "
                                          f"{agreement:.0%}")
        # No common day at all: the check cannot run, so IBKR is not trusted (used_ib stays
        # None) and the combined close is Yahoo's — the packets' behaviour since 2026-12-07.
    elif ib is not None:
        used_ib = True   # no Yahoo series to check against: IBKR alone

    # Every day either source has a close; each column is reindexed onto that union.
    days = sorted(set(ib.index if ib is not None else []) | set(yh.index if yh is not None else []))
    frame = pd.DataFrame(index=pd.DatetimeIndex(days, name="Date"))
    frame["ibkr_close"] = ib.reindex(frame.index) if ib is not None else np.nan
    frame["yahoo_close"] = yh.reindex(frame.index) if yh is not None else np.nan
    # A rejected IBKR series is blanked for the combine only; ibkr_close keeps it for inspection.
    ib_ok = frame["ibkr_close"] if used_ib else frame["ibkr_close"] * np.nan
    if used_ib and day_tolerance is not None:
        # Days both sources have and on which they disagree beyond the tolerance.
        day_gap = (frame["ibkr_close"] / frame["yahoo_close"] - 1).abs()
        disagree = day_gap > day_tolerance
        # Which one is wrong is not always Yahoo: EQQQ's Yahoo closes for late 2014 sit 60%
        # above both IBKR and its own neighbours. So each disputed day goes to the source
        # nearer the PREVIOUS DAY'S chosen close, walking forward in time (a stale reference
        # drifts: AAPL's unadjusted 2002 IBKR bars were nearer a close months old than Yahoo
        # was). With no earlier close at all, the day goes to Yahoo.
        ibv = frame["ibkr_close"].to_numpy(float)
        yv = frame["yahoo_close"].to_numpy(float)
        dis = disagree.to_numpy()
        take_y = np.zeros(len(frame), dtype=bool)
        prev = np.nan
        for n in range(len(frame)):
            if dis[n]:
                # Disputed: Yahoo unless IBKR is strictly nearer yesterday's chosen close.
                take_y[n] = not (np.isfinite(prev)
                                 and abs(np.log(ibv[n] / prev)) < abs(np.log(yv[n] / prev)))
                prev = yv[n] if take_y[n] else ibv[n]
            elif np.isfinite(yv[n]):
                # Undisputed and Yahoo has a close: the two agree (IBKR's is the one kept, the
                # user's rule) or only Yahoo traded; either is a sound reference.
                prev = ibv[n] if np.isfinite(ibv[n]) else yv[n]
            elif not np.isfinite(prev) and np.isfinite(ibv[n]):
                # IBKR-only days before any Yahoo close: IBKR is all there is.
                prev = ibv[n]
            # An IBKR-only day after that cannot vouch for itself (AAPL's 2005-02-21 holiday
            # bar, at the unadjusted price, would otherwise flip the disputed days after it),
            # so it leaves the reference alone.
        overruled = pd.Series(take_y, index=frame.index) & disagree
        ib_ok = ib_ok.where(~overruled)
        # A disputed day IBKR wins keeps IBKR; one it loses takes Yahoo, as before.
        entry["ibkr_days_overruled"] = int(overruled.sum())
        entry["days_disputed"] = int(disagree.sum())
    if not ibkr_listing_ok and ib is not None:
        # WRONG LISTING: blank IBKR for the combine; ibkr_close keeps it for inspection.
        entry["ibkr_rejected"] = "wrong listing (IBKR_WRONG_LISTING): treated as no IBKR data"
        ib_ok = frame["ibkr_close"] * np.nan
        used_ib = False
    elif ibkr_always and ib is not None:
        # IBKR ALWAYS: what the checks would have overruled is recorded, then IBKR is kept.
        if "ibkr_days_overruled" in entry:
            entry["ibkr_days_flagged"] = entry.pop("ibkr_days_overruled")
        if "ibkr_rejected" in entry:
            entry["ibkr_rejected"] += " (kept: IBKR always)"
        ib_ok = frame["ibkr_close"]
        used_ib = True
    frame["combined_close"] = ib_ok.combine_first(frame["yahoo_close"])
    frame["source"] = np.where(ib_ok.notna(), "ibkr",
                               np.where(frame["yahoo_close"].notna(), "yahoo", ""))
    entry.update(ibkr_used=used_ib, days_ibkr=int((frame.source == "ibkr").sum()),
                 days_yahoo=int((frame.source == "yahoo").sum()),
                 first=str(frame.index.min().date()) if len(frame) else None,
                 last=str(frame.index.max().date()) if len(frame) else None)
    return frame, entry


def yahoo_split_adjusted(bars: pd.DataFrame) -> tuple[pd.Series, list[dict]]:
    # ============================================================================
    # YAHOO'S CLOSE, SPLIT-ADJUSTED WHERE YAHOO DID NOT DO IT ITSELF.
    # With auto_adjust=False Yahoo's Close is usually already split-adjusted (US lines), but
    # not always: BNKE.L's 80-for-1 split on 2026-10-27 came back unadjusted, so every close
    # before it was 80x the IBKR close (found 2026-12-08). Each split in "Stock Splits" is
    # therefore tested on the bars themselves:
    #   jump = close the day before / close on the split day
    #   an UNADJUSTED split shows jump ~ ratio; an adjusted one shows jump ~ 1
    # and only the splits the jump says are still in the data are divided out. Returns the
    # close and one record per split (date, ratio, applied) for the manifest.
    # ============================================================================
    close = bars["Close"].astype(float)
    if "Stock Splits" not in bars:
        return close, []
    splits = bars["Stock Splits"].fillna(0)
    records = []
    for day, ratio in splits[splits > 0].items():
        # A stock dividend of a few percent (TSM's 1.05, TAYD's 1.05) moves the price by less
        # than an ordinary day can, so its jump cannot be told from the market: only real
        # splits (3-for-2 or larger, either way) are tested; smaller ones are recorded, untouched.
        if 1 / SPLIT_MIN_RATIO < ratio < SPLIT_MIN_RATIO:
            records.append({"date": str(pd.Timestamp(day).date()), "ratio": float(ratio),
                            "applied": False, "why": "below the smallest testable split"})
            continue
        # Yahoo can stamp the split a day or two away from the price drop (BNKE.L: the price
        # fell on 2026-10-26, the split row is 2026-10-27), so the jump is looked for over the
        # few trading days around the stamp, and the day the price actually jumped is used.
        pos = close.index.searchsorted(day)
        lo, hi = max(pos - SPLIT_WINDOW, 1), min(pos + SPLIT_WINDOW, len(close) - 1)
        if hi < lo:
            continue
        window = close.iloc[lo - 1:hi + 1]
        jumps = (window.shift(1) / window).iloc[1:].dropna()
        jumps = jumps[jumps > 0]
        if jumps.empty:
            continue
        # The day whose jump is closest (in logs) to the split ratio.
        at = (np.log(jumps) - np.log(ratio)).abs().idxmin()
        jump = float(jumps[at])
        # Log distance of that jump from "no jump" and from "the full split": closer to the
        # split means Yahoo left it in the data.
        # It must also be near the ratio itself (within ~15%): INTC's 3-for-2 of 1987-10-29 sat
        # beside the October crash, whose 23% fall is nearer 1.5 than 1 but is no split.
        applied = (abs(np.log(jump) - np.log(ratio)) < abs(np.log(jump))
                   and abs(np.log(jump) - np.log(ratio)) < SPLIT_MATCH)
        if applied:
            # A split at day d affects dates strictly BEFORE d, not the split day itself.
            close = close.where(close.index >= at, close / ratio)
        records.append({"date": str(pd.Timestamp(day).date()), "ratio": float(ratio),
                        "jump_date": str(pd.Timestamp(at).date()), "jump": round(jump, 4),
                        "applied": bool(applied)})
    return close, records


def drop_spikes(close: pd.Series, threshold: float = SPIKE) -> tuple[pd.Series, int]:
    # ============================================================================
    # ONE-DAY SPIKES OUT. Old Yahoo LSE history has single days in the wrong units (ULVR on
    # 1990-01-01: 1,585 between 30.3 and 30.4). A close more than `threshold` (in logs) away
    # from BOTH neighbours, while the neighbours agree with each other, is a bad print, not a
    # market move: real moves do not reverse in full the next day. Those closes are blanked
    # (the other source or the next day fills them); the count goes to the manifest.
    # ============================================================================
    s = close.dropna()
    if len(s) < 3:
        return close, 0
    lg = np.log(s.where(s > 0))
    prev, nxt = lg.shift(1), lg.shift(-1)
    spike = ((lg - prev).abs() > threshold) & ((lg - nxt).abs() > threshold) \
        & ((prev - nxt).abs() < threshold / 2)
    bad = spike[spike].index
    return close.drop(bad), int(len(bad))


def wide(frames: dict[str, pd.DataFrame], column: str) -> pd.DataFrame:
    """One Date x ticker panel from each ticker's merged frame (``merge_closes``), for ``column``."""
    cols = {t: f[column] for t, f in frames.items() if len(f)}
    out = pd.concat(cols, axis=1).sort_index() if cols else pd.DataFrame()
    out.index.name = "Date"
    # Tickers in alphabetical order, so the file's column order never depends on pull order.
    return out.reindex(columns=sorted(out.columns))
