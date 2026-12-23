"""
Run-record tests (plan 10-07): the standard saved layout built from a simulator run.

The matrices are a CACHE of the wide StateLedger and of the fills; these tests pin both
directions. A matrix cell that disagreed with its ledger column, or a fills.csv that could not
rebuild the matrices, would mean the saved run no longer explains itself.
"""

import json
import sys
import pathlib

import numpy as np
import pandas as pd
import pytest

from portutils.portfolio import ConstantMixRule, PortfolioSimulator
from portutils.portfolio.run_records import (
    matrices_from_ledger, net_flows, records_from_simulator, replay_matrices,
    split_ledger_column,
)

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src" / "pipelines"))
from save_run_records import save  # noqa: E402


def make_run():
    # Two legs with different paths and a daily 60/40 rebalance, so there are sales (realised)
    # and open units (unrealised) on most bars. One symbol carries an underscore on purpose:
    # option legs do, and the column split must not break on it.
    idx = pd.date_range("2026-01-01", periods=40, freq="D")
    a = 100 * np.cumprod(1 + 0.01 * np.sin(np.arange(40) / 3))
    b = 50 * np.cumprod(1 + 0.008 * np.cos(np.arange(40) / 4))
    prices = pd.DataFrame({"SPY": a, "LEG_X": b}, index=idx)
    sim = PortfolioSimulator(prices, [ConstantMixRule({"SPY": 0.6, "LEG_X": 0.4}, every=1)],
                             starting_capital=1_000_000.0)
    sim.run()
    return prices, sim


def test_column_split_handles_underscored_symbols():
    assert split_ledger_column("LEG_X_unrealised_pnl") == ("LEG_X", "unrealised_pnl")
    assert split_ledger_column("SPY_realised_pnl") == ("SPY", "realised_pnl")
    assert split_ledger_column("TOTAL_realised_pnl") is None
    assert split_ledger_column("equity") is None


def test_matrices_equal_the_ledger_cell_for_cell():
    _, sim = make_run()
    df = sim.ledger.df
    mats = matrices_from_ledger(df)
    for measure, field in [("units", "position"), ("avg_cost", "avg_entry_price"),
                           ("price", "last_price"), ("value", "mark_value"),
                           ("realised", "realised_pnl"), ("unrealised", "unrealised_pnl")]:
        for sym in ("SPY", "LEG_X"):
            np.testing.assert_allclose(mats[measure][sym].values,
                                       df[f"{sym}_{field}"].astype(float).values, atol=1e-9)


def test_totals_equal_the_total_columns_and_flows_match_the_fills():
    _, sim = make_run()
    rec = records_from_simulator(sim, {"name": "test mix"})
    df = sim.ledger.df
    np.testing.assert_allclose(rec["totals"]["realised_pnl"], df["TOTAL_realised_pnl"], atol=1e-9)
    np.testing.assert_allclose(rec["totals"]["unrealised_pnl"], df["TOTAL_unrealised_pnl"],
                               atol=1e-9)
    # Net flow summed over the run = money bought minus money sold.
    assert rec["totals"]["net_flow"].sum() == pytest.approx(rec["fills"]["notional"].sum())
    # Realised per fill sums to the book's final realised.
    assert rec["fills"]["realised"].sum() == pytest.approx(df["TOTAL_realised_pnl"].iloc[-1])


def test_fills_rebuild_the_matrices():
    # Fills are the source of truth: replaying fills.csv against the price matrix with no
    # strategy logic reproduces the saved matrices.
    prices, sim = make_run()
    rec = records_from_simulator(sim, {"name": "test mix"})
    rebuilt = replay_matrices(rec["fills"], prices)
    for measure in ("units", "avg_cost", "realised", "unrealised", "value"):
        np.testing.assert_allclose(rebuilt[measure][["SPY", "LEG_X"]].values,
                                   rec["matrices"][measure][["SPY", "LEG_X"]].values, atol=1e-6)


def test_saved_files_load_back(tmp_path):
    _, sim = make_run()
    rec = records_from_simulator(sim, {"name": "test mix"},
                                 rationale={"SPY": {"source": "test"}})
    folder = save(rec, tmp_path / "run")
    for name in ("orders.json", "fills.csv", "totals.csv", "run.json", "units.csv",
                 "avg_cost.csv", "price.csv", "value.csv", "realised.csv", "unrealised.csv"):
        assert (folder / name).is_file(), name
    orders = json.loads((folder / "orders.json").read_text(encoding="utf-8"))["orders"]
    # One order per fill, each Submitted then Filled, with the rationale on SPY orders.
    assert len(orders) == len(rec["fills"])
    first = next(iter(orders.values()))
    assert [e["status"] for e in first["history"]] == ["Submitted", "Filled"]
    spy = [o for o in orders.values() if o["metadata"]["contract"]["symbol"] == "SPY"]
    assert spy and all(o["metadata"]["rationale"] == {"source": "test"} for o in spy)
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    assert run["bars"] == 40 and run["fills"] == len(rec["fills"])


def test_narrow_ledger_is_refused():
    with pytest.raises(ValueError, match="NarrowLedger"):
        matrices_from_ledger(pd.DataFrame({"TOTAL_realised_pnl": [0.0], "equity": [1.0]}))


def test_net_flows_on_daily_index_normalise_intraday_fills():
    idx = pd.date_range("2026-01-01", periods=3, freq="D")
    fills = pd.DataFrame({"ts": ["2026-01-02T14:30:00", "2026-01-02T15:00:00"],
                          "side": [1, -1], "qty": [10, 4], "price": [5.0, 6.0]})
    flow = net_flows(fills, idx)
    assert flow.tolist() == [0.0, 26.0, 0.0]
