"""Import local broker exports for the console; never contact a broker or submit orders.

Run: python -m pipelines.import_personal_history
Raw exports stay untouched. Outputs are an auditable transaction table and quantity changes,
not a fabricated weight path. Registration preserves every existing saved portfolio and view.
"""

import json
from pathlib import Path

import pandas as pd
import yaml

from portutils.console.history import audit_history, invested_cash
from portutils.utils.config import PROJECT_ROOT


def main():
    root = Path(PROJECT_ROOT)
    files = sorted((root / "data/raw/portfolio history").glob("*.csv"))
    if not files:
        raise ValueError("No portfolio history CSV exports found")
    frames = []
    for path in files:
        frame = pd.read_csv(path)
        frame["source_file"] = path.relative_to(root).as_posix()
        frame["source_row"] = range(2, len(frame) + 2)
        frames.append(frame)
    pulls = sorted((root / "data/raw/market").glob("console_prices_*.csv"))
    price_file = pulls[-1] if pulls else root / "data/raw/market/portfolio_prices.csv"
    symbols = pd.read_csv(price_file, nrows=0).columns.drop("Date")
    events, changes, report = audit_history(pd.concat(frames, ignore_index=True), symbols)
    report["sources"] = [p.relative_to(root).as_posix() for p in files]
    out = root / "data/processed/saved_portfolios/personal"
    out.mkdir(parents=True, exist_ok=True)
    events.to_csv(out / "transactions.csv", index=False)
    changes.to_csv(out / "quantity_changes.csv")
    # Cash invested from the account's FIRST event (August 2022 since the 2022-24 exports were
    # added), not from January 2025.
    first_day = pd.to_datetime(events["Time (UTC)"], utc=True).min().tz_convert(None).normalize()
    invested_cash(events, start=str(first_day.date())).to_csv(out / "invested_cash.csv")
    (out / "import_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # A pending history is selectable, but explicitly cannot enter return attribution until
    # opening balances and valuation inputs have been reconciled into a real weight path.
    path = root / "config/console_portfolios.yaml"
    original = path.read_text(encoding="utf-8")
    header = "\n".join(line for line in original.splitlines() if line.startswith("#")) + "\n"
    saved = yaml.safe_load(original) or {}
    portfolios = saved.setdefault("portfolios", {})
    previous = portfolios.get("Personal portfolio", {})
    portfolios["Personal portfolio"] = previous if previous.get("weights_file") else {
        "history_file": (out / "transactions.csv").relative_to(root).as_posix(),
        "status": "Invested cash since January 2025: GBP deposits less withdrawals. Net purchases are listed separately by currency. Market value and P&L are not yet available.",
    }
    path.write_text(header
                    + yaml.safe_dump(saved, sort_keys=False), encoding="utf-8")
    path = root / "config/console_views.yaml"
    original = path.read_text(encoding="utf-8")
    header = "\n".join(line for line in original.splitlines() if line.startswith("#")) + "\n"
    saved = yaml.safe_load(original) or {}
    views = saved.setdefault("views", [])
    if not any(v["name"] == "Personal portfolio" for v in views):
        views.append({"name": "Personal portfolio", "portfolio": "Personal portfolio",
                      "mode": "compare", "group": "ticker", "units": "pct",
                      "series": None, "compare": [], "range": "All"})
    path.write_text(header
                    + yaml.safe_dump(saved, sort_keys=False), encoding="utf-8")
    print(f"Imported {report['executions']} executions; {len(report['minimum_opening_units_long_only'])} opening-position gaps. Run pipelines.rebuild_personal_portfolio to refresh holdings and weights.")


if __name__ == "__main__":
    main()
