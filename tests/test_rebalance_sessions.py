"""Plan 10-10: rebalance sessions, pending-adjusted sizing, and the panel's explanations."""

import datetime as dt
import json

import pandas as pd
import pytest

from portutils.console import ib_messages as IM
from portutils.console import rebalance_sessions as RS


def test_pending_orders_are_signed_and_count_only_their_remainder():
    working = pd.DataFrame([
        {"symbol": "IGUS", "secType": "STK", "action": "BUY", "totalQuantity": 100, "filled": 40,
         "orderId": 1},
        {"symbol": "IGUS", "secType": "STK", "action": "SELL", "totalQuantity": 10, "filled": 0,
         "orderId": 2},
        {"symbol": "QQQ", "secType": "OPT", "action": "BUY", "totalQuantity": 6, "filled": 0,
         "orderId": 3}])
    assert RS.pending_by_symbol(working) == {"IGUS": 50.0}
    # An order about to be cancelled (Execute now replaces it) is not counted.
    assert RS.pending_by_symbol(working, exclude_order_ids=[2]) == {"IGUS": 60.0}


def test_a_pending_sell_lowers_the_start_weight_and_the_order_is_sized_from_it():
    # Held 200 at £10 on £100k = 2.00%; a working SELL of 14 makes it 1.86% once filled.
    r = RS.size_row(0.0186, 200, -14, 10.0, 100_000)
    assert r["held_weight"] == pytest.approx(0.02)
    assert r["start_weight"] == pytest.approx(0.0186)
    # Already at the target once the sell fills: no second sell.
    assert r["units"] == 0 and r["status"].startswith("SKIP below min_turnover")
    note = RS.start_note(r["held_weight"], r["start_weight"], -14)
    assert "If the open orders fill: 1.86%" in note and "Held now: 2.00%" in note


def test_min_and_max_turnover_explain_the_end_weight():
    small = RS.size_row(0.0206, 200, 0, 10.0, 100_000)       # +0.06% change
    assert small["units"] == 0 and small["end_weight"] == small["start_weight"]
    assert "below the minimum turnover (0.10%)" in small["end_note"]
    big = RS.size_row(0.15, 0, 0, 10.0, 100_000)              # +15% change -> capped at 10%
    assert big["units"] == 1000 and big["end_weight"] == pytest.approx(0.10)
    assert "above the maximum turnover (10.00%)" in big["end_note"]


def test_a_holding_outside_the_target_is_closed_including_what_is_pending():
    r = RS.size_row(0.0, 50, 10, 10.0, 100_000, in_target=False)
    assert r["units"] == -60 and r["status"] == "CLOSE not in target"


def test_refresh_keeps_sent_rows_and_takes_fresh_numbers_for_the_rest():
    old = [{"id": "igus-stk", "units": 352, "order_id": 9, "ack": "WORKING",
            "start_weight": 0.0, "end_weight": 0.057},
           {"id": "wdep-stk", "units": 10, "order_id": 10, "ack": "REJECTED"}]
    new = [{"id": "igus-stk", "units": 0, "start_weight": 0.057, "end_weight": 0.057,
            "held_weight": 0.0},
           {"id": "wdep-stk", "units": 12, "start_weight": 0.0, "end_weight": 0.03}]
    out = {r["id"]: r for r in RS.keep_sent(old, new)}
    assert out["igus-stk"]["units"] == 352 and out["igus-stk"]["status"] == "SENT"
    # A rejected order is not "sent": its row takes the fresh sizing, ready for Send now.
    assert out["wdep-stk"]["units"] == 12 and "order_id" not in out["wdep-stk"]


def test_sessions_save_list_and_read_legacy_files(tmp_path):
    sessions, legacy = tmp_path / "sessions", tmp_path
    (legacy / "suggested_20261206.json").write_text(json.dumps(
        {"generated_at": "2026-12-06T18:00:05+00:00", "book": "B", "orders": []}))
    RS.save(sessions, {"id": RS.new_id(dt.datetime(2026, 12, 7, 19, 20)), "kind": "manual",
                       "orders": []})
    listed = RS.list_sessions(sessions, legacy)
    assert [s["id"] for s in listed] == ["20261207-192000", "20261206-180005"]
    assert listed[0]["label"] == "7 Dec 2026 · 19:20 manual"
    assert RS.load(sessions, "20261207-192000")["kind"] == "manual"


def test_ib_messages_explain_known_codes_and_fall_back():
    e = IM.explain("IB Error 37: 2188 - Up-to-the-second historical data requires ...")
    assert e["code"] == 2188 and "subscription" in e["meaning"]
    rej = IM.explain("201: Order rejected - reason: KID not available")
    assert rej["code"] == 201 and "Send now" in rej["action"]
    unknown = IM.explain("9999: something new")
    assert unknown["meaning"] and "Send now" in unknown["action"]
    assert IM.explain(None, verdict="WORKING")["meaning"].startswith("Working at IBKR")


def test_send_sends_only_the_chosen_rows_and_never_a_sent_one(monkeypatch):
    # suggest_orders.send with TWS faked: ids picks the rows; a SENT row is skipped even if
    # asked for; a row with no order is skipped.
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "pipelines"))
    import suggest_orders as S
    from portutils.ingestion import ibkr_requests as ib
    from portutils.portfolio.order_log import OrderLog

    submitted = []

    class FakeOrderApp:
        def __init__(self, app):
            pass

        def submit_market_order(self, symbol, action, qty, **kw):
            submitted.append((symbol, action, qty))
            return 100 + len(submitted)

    monkeypatch.setattr(ib, "OrderApp", FakeOrderApp)
    monkeypatch.setattr(ib, "check_orders", lambda app, ids, show=False: pd.DataFrame(
        [{"orderId": i, "verdict": "WORKING", "reason": ""} for i in ids]))
    monkeypatch.setattr(ib, "get_open_orders_data", lambda app, **kw: pd.DataFrame())
    rows = [{"id": "igus-stk", "symbol": "IGUS", "sec_type": "STK", "units": 10, "status": "OK",
             "instrument": "IGUS", "reason_short": "", "suggested_weight": 0.06},
            {"id": "wdep-stk", "symbol": "WDEP", "sec_type": "STK", "units": 5, "status": "OK",
             "instrument": "WDEP", "reason_short": "", "suggested_weight": 0.05},
            {"id": "ggrg-stk", "symbol": "GGRG", "sec_type": "STK", "units": 7, "status": "SENT",
             "order_id": 9, "instrument": "GGRG", "reason_short": "", "suggested_weight": 0.08},
            {"id": "nucg-stk", "symbol": "NUCG", "sec_type": "STK", "units": 0,
             "status": "SKIP below min_turnover", "instrument": "NUCG", "reason_short": "",
             "suggested_weight": 0.005}]
    sent = S.send(None, rows, {}, {}, OrderLog(), "T212 pie + puts",
                  ids={"igus-stk", "ggrg-stk", "nucg-stk"})
    assert submitted == [("IGUS", "BUY", 10)]
    assert sent[0]["ack"] == "WORKING" and rows[0]["order_id"] == 101
