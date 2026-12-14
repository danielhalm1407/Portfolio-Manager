"""Cache the closes that turn stated level targets into implied returns.

    python src/pipelines/fetch_reference_levels.py

WHAT IT DOES
------------
Reads the score ledger, finds every outcome whose unit names a reference series in
config/outcome_references.yaml (KOSPI, Brent, ...), and downloads that series' daily closes from
Yahoo from a week before the earliest such call to today. Writes
data/processed/theme_scores/reference_levels.csv (date, ticker, close), replacing the previous
file: it is a cache of public index and futures prices, rebuilt whole each run, not raw data.

WHY YAHOO
---------
The shared IBKR price store holds the book's tickers, not indices or futures. Yahoo is already
the store's gap-filler (build_price_store.py), so this adds no new source.

Run it after scoring new calls, and whenever "now" should move forward; the console and the
playground export read the CSV, they never fetch.
"""

from __future__ import annotations

import csv
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from portutils.research.scores import ScoreRow, latest_scores   # noqa: E402
from portutils.research.targets import match_reference          # noqa: E402
from portutils.utils import config                              # noqa: E402

LEDGER = ROOT / "data" / "processed" / "theme_scores" / "scores.jsonl"
OUT = ROOT / "data" / "processed" / "theme_scores" / "reference_levels.csv"


def main() -> None:
    import json
    import yfinance as yf

    # Which tickers, and from when: only series some current answer actually needs.
    rows = [ScoreRow.from_json(json.loads(l)) for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip()]
    first: dict[str, str] = {}
    for r in latest_scores(rows).values():
        ref = match_reference((r.outcome or {}).get("unit", ""), config.OUTCOME_REFERENCES) if r.outcome else None
        if ref:
            first[ref["ticker"]] = min(first.get(ref["ticker"], r.doc_date), r.doc_date)
    if not first:
        print("no outcome needs a reference series")
        return

    out_rows = []
    for ticker, since in sorted(first.items()):
        # A week of slack before the call date, so a call made on a holiday or weekend still
        # finds the last close before it.
        start = (date.fromisoformat(since) - timedelta(days=7)).isoformat()
        closes = yf.download(ticker, start=start, progress=False, auto_adjust=False)["Close"]
        closes = closes.iloc[:, 0] if hasattr(closes, "columns") else closes
        closes = closes.dropna()
        for d, v in closes.items():
            out_rows.append((d.date().isoformat(), ticker, round(float(v), 4)))
        print(f"{ticker}: {len(closes)} closes {closes.index[0].date()} .. {closes.index[-1].date()}, last {float(closes.iloc[-1]):,.2f}")

    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "ticker", "close"])
        w.writerows(sorted(out_rows, key=lambda t: (t[1], t[0])))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
