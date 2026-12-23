"""Target book tests (plan 10-08): weights, the premium budget, quarterly rolls, order timing."""

import datetime as dt
import pathlib
import sys
from zoneinfo import ZoneInfo

import pytest

from portutils.console import targets as T
from portutils.portfolio.order_log import OrderLog

REPO = pathlib.Path(__file__).resolve().parents[1]
BOOK = T.load_target_books(REPO / "config" / "target_books.yaml")["T212 pie + puts"]


def test_pie_scaled_to_95_and_sums():
    w = T.target_weights(BOOK)
    assert len(w) == 35
    assert sum(w.values()) == pytest.approx(0.95)
    assert w["5MVL"] == pytest.approx(0.09 * 0.95)      # 9% of the pie is 8.55% of the book
    assert w["URNM"] == pytest.approx(0.005 * 0.95)


def test_bad_pie_is_refused(tmp_path):
    p = tmp_path / "b.yaml"
    p.write_text("books:\n  x:\n    pie: {A: 0.5, B: 0.495}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="99.5"):
        T.load_target_books(p)


def test_theme_targets_sum_their_holdings():
    out = T.theme_targets({"A": 0.2, "B": 0.3, "C": 0.5}, {"A": "X", "B": "X"})
    assert out == pytest.approx({"X": 0.5, "Other": 0.5})


def test_premium_budget_per_roll():
    # 5% a year, four rolls, split 1 / 2 / 2.
    b = T.hedge_budgets(BOOK, 1_000_000)
    assert b == pytest.approx({"SPY": 2500.0, "QQQ": 5000.0, "SMH": 5000.0})
    assert T.put_units(5000.0, 8.0, 100, 0.8) == 7          # 640 a contract -> 7 contracts
    assert T.put_units(100.0, 8.0, 100, 0.8) == 0


def test_quarterly_expiries_and_rolls_across_a_year_end():
    assert T.quarterly_expiries(dt.date(2026, 12, 7), 3) == [
        dt.date(2026, 12, 18), dt.date(2027, 3, 19), dt.date(2027, 6, 18)]
    # 11 days to December's expiry is inside min_days: hold March's instead.
    assert T.target_expiry(dt.date(2026, 12, 7), 30) == dt.date(2027, 3, 19)
    assert T.roll_due(None, dt.date(2026, 12, 7), 30)
    assert not T.roll_due(dt.date(2027, 3, 19), dt.date(2027, 2, 1), 30)
    assert T.roll_due(dt.date(2027, 3, 19), dt.date(2027, 2, 17), 30)


def test_nearest_strike_tie_goes_to_the_lower_put():
    assert T.nearest_strike([540, 545, 550], 640.0, 0.85) == 545     # 0.85 x 640 = 544
    assert T.nearest_strike([540, 550], 640.0, 0.85) == 540          # 544 is 4 from 540, 6 from 550
    assert T.nearest_strike([540, 550], 641.176, 0.85) == 540        # exact tie -> lower


def test_execution_time_one_hour_after_each_markets_open():
    utc = dt.timezone.utc
    # Monday evening: London fires 09:00 Tuesday, New York 10:30 Tuesday.
    mon = dt.datetime(2026, 12, 7, 19, 0, tzinfo=utc)
    assert T.next_execution_time("LSE", mon) == dt.datetime(2026, 12, 8, 9, 0, tzinfo=ZoneInfo("Europe/London"))
    assert T.next_execution_time("US", mon).hour == 10
    # Before the hour on a trading day: today.
    assert T.next_execution_time("LSE", dt.datetime(2026, 12, 8, 8, 30, tzinfo=utc)).date() == dt.date(2026, 12, 8)
    # Friday evening before Christmas week: weekend and holidays skipped.
    xmas_eve = dt.datetime(2026, 12, 24, 20, 0, tzinfo=utc)
    assert T.next_execution_time("LSE", xmas_eve).date() == dt.date(2026, 12, 29)
    assert T.next_execution_time("US", xmas_eve).date() == dt.date(2026, 12, 28)
    assert T.good_after_string(T.next_execution_time("LSE", mon)) == "20261208-09:00:00"
    assert T.good_after_string(T.next_execution_time("US", mon)) == "20261208-15:30:00"


def test_venue_follows_the_primary_listing():
    assert T.venue_of("SMART", "LSEETF") == "LSE"
    assert T.venue_of("SMART", "IBIS2") == "XETRA"
    assert T.venue_of("SMART", None) == "US"


def test_second_run_same_day_does_not_resend():
    sys.path.insert(0, str(REPO / "src" / "pipelines"))
    import suggest_orders as S
    log = OrderLog()
    today = dt.date(2026, 12, 7)
    ts = "2026-12-07T19:00:00+00:00"
    log.record_submission(1, 10, 152, "IGUS", "STK", "GBP", "BUY", 352, ts=ts,
                          strategy_tag="T212 pie + puts")
    log.record_submission(2, 11, 152, "WDEP", "STK", "GBP", "BUY", 1800, ts=ts,
                          strategy_tag="T212 pie + puts")
    rows = [{"symbol": "IGUS", "sec_type": "STK", "units": 352, "status": "OK"},
            {"symbol": "WDEP", "sec_type": "STK", "units": 1806, "status": "OK"},
            {"symbol": "XSMW", "sec_type": "STK", "units": 495, "status": "OK"}]
    cancel = S.reconcile_today(rows, log, "T212 pie + puts", today)
    assert rows[0]["status"] == "SENT already today"      # same size: left alone
    assert cancel == [11]                                  # resized: replace
    assert rows[2]["status"] == "OK"                       # new: send


def test_edits_stick_for_the_day_and_closed_tws_sends_nothing(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO / "src" / "pipelines"))
    import suggest_orders as S
    monkeypatch.setattr(S, "OUT_DIR", tmp_path)
    monkeypatch.setattr(S, "_tws_reachable", lambda timeout=1.0: False)
    day = dt.date(2026, 12, 7)
    out = S.run(do_send=True, targets={"IGUS": 0.95}, today=day)
    assert out["status"] == "not sent: TWS not connected" and out["orders"] == []
    # A later run the same day, with no targets given, uses the saved edit.
    again = S.run(do_send=True, today=day)
    assert again["targets"] == {"IGUS": 0.95}
    # The next day starts from the book's own targets.
    assert len(S.run(today=day + dt.timedelta(days=1))["targets"]) == 35


# ---- Yield targets -> bond returns (plan 17-11) ----

def test_bond_return_carry_plus_duration():
    from portutils.research.targets import bond_return
    # 10y from 4.2% to 3.5% over one year, duration 8.2: 4.2 carry + 8.2 x 0.7 = 9.94.
    assert abs(bond_return(4.2, 3.5, 1.0, 8.2) - 9.94) < 1e-9
    # Yields up hurts: 4.0% to 5.0% over a year loses 8.2 - 4.0 = -4.2.
    assert abs(bond_return(4.0, 5.0, 1.0, 8.2) + 4.2) < 1e-9


def test_convert_yield_reference_assumes_one_year_without_horizon():
    from portutils.research.targets import convert
    ref = {"ticker": "^TNX", "name": "US 10y yield", "kind": "yield", "duration": 8.2}
    out = convert({"mid": 3.5, "unit": "% US 10-year yield (range centre), near term"}, ref,
                  ("2026-12-08", 4.2), ("2026-12-18", 4.0), "2026-12-08")
    assert out["kind"] == "yield" and out["assumed_1y"] and out["years"] == 1.0
    assert abs(out["at_call"]["mid"] - 9.94) < 1e-9
    assert abs(out["now"]["mid"] - (4.0 + 8.2 * 0.5)) < 1e-9


def test_implied_text_for_yield_reads_as_bond_return():
    from portutils.research.targets import convert, implied_text
    ref = {"ticker": "^TNX", "name": "US 10y yield", "kind": "yield", "duration": 8.2}
    out = convert({"mid": 3.5, "unit": "% 10y yield, near term"}, ref, ("2026-12-08", 4.2), ("2026-12-18", 4.0), "2026-12-08")
    t = implied_text(out)
    assert "bond return" in t and "(assumed)" in t and "4.20% at call" in t
    # The target rate is shown beside the current rate (2026-12-19).
    assert "4.00% now, target 3.50%" in t


def test_implied_text_shows_level_target():
    from portutils.research.targets import convert, implied_text
    ref = {"ticker": "^KS11", "name": "KOSPI"}
    out = convert({"mid": 10000, "unit": "KOSPI level, 4 years"}, ref, ("2026-12-08", 5064), ("2026-12-18", 5064), "2026-12-08")
    assert out["target"] == {"mid": 10000}
    assert "5,064 now, target 10,000:" in implied_text(out)
