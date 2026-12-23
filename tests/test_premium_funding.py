"""Premium must be paid with money the book has (put hedge V2, step 1)."""

import numpy as np
import pandas as pd
import pytest

import pipelines.option_grid_sweep as sweep
from portutils.portfolio.book import Book
from portutils.portfolio.fills import Fill
from portutils.strategies.rules.options import PortfolioBudgetPutRule, book_cash


def _market(n=300, crash_at=150):
    # Calm drift, then a 20% fall with implied vol doubling: rolls, a sale and a reopen all happen.
    r = np.random.default_rng(7).normal(0.0004, 0.008, n)
    r[crash_at:crash_at + 15] = -0.015
    idx = pd.bdate_range("2024-01-02", periods=n)
    iv = pd.Series(0.15, index=idx)
    iv.iloc[crash_at:crash_at + 30] = 0.30
    return pd.Series(400 * np.exp(np.cumsum(r)), index=idx), iv


def _run(funded, **kw):
    spot, iv = _market()
    return sweep.run_config(floor=0.90, monetise_drawdown=0.08, spot=spot, iv=iv, quiet=True,
                            fund_premium=funded, **kw)


def _cash_path(res):
    # Rebuilt from the fills alone, so it does not rely on the function under test.
    flows = -res["blotter"].groupby("ts")["notional"].sum()
    return res["spot"].iloc[0] + flows.cumsum()


def test_v1_borrows_and_funded_run_does_not():
    assert _cash_path(_run(False)).min() < -1.0
    assert _cash_path(_run(True)).min() >= -1e-6


@pytest.mark.parametrize("kw", [{}, {"rule_cls": PortfolioBudgetPutRule}])
def test_funded_equity_equals_cash_plus_holdings(kw):
    res = _run(True, **kw)
    blot, spot = res["blotter"], res["spot"]
    # SPY only on the last bar: any open put is added from the rule's own mark.
    spy = blot[blot["symbol"] == "SPY"]
    units = (spy["side"] * spy["qty"]).sum()
    rule = res["rule"]
    puts = sum(e["qty"] * rule._price(e, spot.iloc[-1]) for e in rule._legs)
    expected = _cash_path(res).iloc[-1] + units * spot.iloc[-1] + puts
    assert res["series"]["equity"].iloc[-1] == pytest.approx(expected)


def test_funding_changes_only_the_spy_holding():
    v1, v2 = _run(False), _run(True)
    puts = lambda r: r["blotter"][r["blotter"]["symbol"] != "SPY"]  # noqa: E731
    # Same puts on the same days at the same prices.
    assert list(puts(v1)["symbol"]) == list(puts(v2)["symbol"])
    np.testing.assert_allclose(puts(v1)["price"], puts(v2)["price"])
    # One purchase of SPY, and at least one sale, each on a day a put was bought.
    spy = v2["blotter"][v2["blotter"]["symbol"] == "SPY"]
    assert (spy["side"] > 0).sum() == 1 and (spy["side"] < 0).sum() >= 1
    bought = set(puts(v2).loc[puts(v2)["side"] > 0, "ts"])
    assert set(spy.loc[spy["side"] < 0, "ts"]) <= bought


def test_book_cash_counts_cost_and_realised():
    book = Book(base_equity=100.0)
    assert book_cash(book) == 100.0
    book.apply_fill(Fill(order_id=1, side=1, qty=2.0, price=30.0, ts=None, symbol="A"))
    assert book_cash(book) == pytest.approx(40.0)
    book.apply_fill(Fill(order_id=1, side=-1, qty=2.0, price=35.0, ts=None, symbol="A"))
    assert book_cash(book) == pytest.approx(110.0)
