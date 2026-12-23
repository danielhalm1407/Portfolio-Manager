"""SAVE RUN RECORDS (plan 10-07) — the one writer for the standard record set.

``portutils.portfolio.run_records`` builds the records (pure); this module writes them, because
writing files is a side effect and side effects live in ``src/pipelines/``. Every pipeline that
finishes a simulation calls ``save`` once, so every saved run has the same files:

  orders.json   one Order per fill, fills inside each order's history
  fills.csv     one row per fill (the flat view of the same fills, with realised booked)
  totals.csv    one row per bar: realised, unrealised, entry cost, mark value, holdings, net flow
  <measure>.csv one day x symbol matrix per measure: units, avg_cost, price, value, realised,
                unrealised
  run.json      what produced the run, and its window

Usage from another pipeline:
    from portutils.portfolio.run_records import records_from_simulator
    from save_run_records import save
    save(records_from_simulator(sim, {"name": "spy_kmlm mix", ...}), REPO / "data/outputs/runs/...")
"""

from __future__ import annotations

import json
import pathlib

# File name for each record. The matrices are written as "<measure>.csv".
FILE_NAMES = {"orders": "orders.json", "fills": "fills.csv", "totals": "totals.csv",
              "run": "run.json"}


def save(records: dict, folder, names: dict | None = None) -> pathlib.Path:
    # ============================================================================
    # Write one run's records into `folder` (created if missing). `names` overrides a
    # file name per record or per measure ({"totals": "book_ledger.csv"}), so a caller
    # with established file names keeps them. Returns the folder.
    # ============================================================================
    names = {**FILE_NAMES, **(names or {})}
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # default=str so any stray Timestamp in the run description serialises cleanly.
    (folder / names["orders"]).write_text(json.dumps(records["orders"], indent=2, default=str)
                                          + "\n", encoding="utf-8")
    records["fills"].to_csv(folder / names["fills"], index=False)
    records["totals"].to_csv(folder / names["totals"])
    for measure, frame in records["matrices"].items():
        frame.to_csv(folder / names.get(measure, f"{measure}.csv"))
    (folder / names["run"]).write_text(json.dumps(records["run"], indent=2, default=str) + "\n",
                                       encoding="utf-8")
    return folder
