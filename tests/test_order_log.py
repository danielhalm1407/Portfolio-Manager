"""Order log tests (plan 10-08): append-only history, idempotent replays, fills in base currency."""

import pandas as pd
import pytest

from portutils.portfolio.order_log import OrderLog, instrument_key, snapshot_row


def _open(status, filled, remaining, perm=111, oid=5):
    return pd.DataFrame([{"orderId": oid, "permId": perm, "clientId": 152, "symbol": "IGUS",
                          "secType": "STK", "currency": "GBP", "conId": 79667181,
                          "action": "BUY", "orderType": "MKT", "totalQuantity": 100,
                          "lmtPrice": 0.0, "tif": "DAY", "status": status, "filled": filled,
                          "remaining": remaining, "avgFillPrice": 0.0}])


def _exec(exec_id, qty, price, perm=111, side="BOT"):
    return pd.DataFrame([{"execId": exec_id, "permId": perm, "orderId": 5, "symbol": "IGUS",
                          "secType": "STK", "currency": "GBP", "conId": 79667181,
                          "side": side, "shares": qty, "price": price,
                          "time": "20261208 09:00:02 Europe/London", "commission": 1.0,
                          "realizedPNL": 1.7976931348623157e308}])


def test_submission_then_lifecycle_is_append_only():
    log = OrderLog()
    log.record_submission(111, 5, 152, "IGUS", "STK", "GBP", "BUY", 100,
                          good_after="20261208 09:00:00 Europe/London",
                          rationale={"reason": "podcasts"}, strategy_tag="T212 pie + puts")
    log.on_open_orders(_open("PreSubmitted", 0, 100))
    log.on_executions(_exec("e1", 40, 10.0), fx_to_base={"GBP": 1.0})
    log.on_executions(_exec("e2", 60, 10.5), fx_to_base={"GBP": 1.0})
    o = log.orders["111"]
    events = [(e["event"], e.get("status")) for e in o["history"]]
    assert events == [("SENT", "Sent"), ("ORDER_UPDATE", "PreSubmitted"), ("FILL", None),
                      ("ORDER_UPDATE", "PartiallyFilled"), ("FILL", None),
                      ("ORDER_UPDATE", "Filled")]
    assert o["metadata"]["rationale"] == {"reason": "podcasts"}
    assert o["metadata"]["con_id"] == 79667181          # filled in from the openOrder row
    # Opening fill: IBKR's Double.MAX realised is treated as absent, not as a number.
    assert log.fills[0]["ib_realised"] is None


def test_replaying_the_same_snapshots_adds_nothing():
    log = OrderLog()
    for _ in range(3):
        log.on_open_orders(_open("Submitted", 0, 100))
        log.on_executions(_exec("e1", 100, 10.0), fx_to_base={"GBP": 1.0})
    assert len(log.fills) == 1
    assert len(log.orders["111"]["history"]) == 3       # Submitted, FILL, Filled


def test_order_that_leaves_the_book_unfilled_is_marked_gone():
    log = OrderLog()
    log.on_open_orders(_open("Submitted", 0, 100))
    log.on_open_orders(pd.DataFrame())                   # cancelled in TWS: no longer listed
    assert log.orders["111"]["state"]["status"] == "Gone"
    assert log.working() == {}


def test_round_trip_and_fills_frame_in_base_currency():
    log = OrderLog(account="DUP1")
    log.on_executions(_exec("e1", 2, 5.0, perm=9).assign(currency="USD", secType="OPT",
                                                          conId=42),
                      fx_to_base={"USD": 0.8}, multipliers={42: 100})
    again = OrderLog(log.payload())
    f = again.fills_frame()
    assert f.loc[0, "price_gbp"] == pytest.approx(5.0 * 100 * 0.8)
    assert again.account == "DUP1" and len(again.orders) == 1


def test_snapshot_row_keys_options_by_their_own_name():
    pf = pd.DataFrame([
        {"symbol": "SPY", "secType": "OPT", "currency": "USD", "position": 3,
         "marketPrice": 2.0, "averageCost": 150.0, "realizedPnL": 0.0, "multiplier": "100",
         "lastTradeDateOrContractMonth": "20270319", "right": "P", "strike": 560.0},
        {"symbol": "IGUS", "secType": "STK", "currency": "GBP", "position": 10,
         "marketPrice": 100.0, "averageCost": 90.0, "realizedPnL": 5.0}])
    snap = snapshot_row(pf, {"USD": 0.8})
    assert set(snap.index) == {"SPY 20270319 P560", "IGUS"}
    assert snap.loc["SPY 20270319 P560", "value"] == pytest.approx(3 * 2.0 * 100 * 0.8)
    assert snap.loc["IGUS", "unrealised"] == pytest.approx(100.0)
    assert instrument_key("SPY", "STK") == "SPY"
