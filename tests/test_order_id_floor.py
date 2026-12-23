"""OrderApp lifts the order-id counter above every id already used on the account.

Measured 2026-12-07: TWS handed a fresh connection nextValidId 3 while ids up to 71 were in
use, and the orders were rejected with error 103 (duplicate order id). These tests pin the
fix in OrderApp.raise_order_id_floor without a TWS connection.
"""

import threading

import pandas as pd

from portutils.ingestion import ibkr_requests as ib


class FakeApp:
    # Just enough of IBApp for OrderApp: connected, a lock, the id counter, and the real
    # reserve_order_id so the counter logic under test is the production one.
    connected = True
    managed_accounts = ["DUTEST"]
    reserve_order_id = ib.IBApp.reserve_order_id

    def __init__(self, next_id):
        self.lock = threading.Lock()
        self.next_order_id = next_id


def _patch(monkeypatch, open_ids, exec_ids):
    monkeypatch.setattr(ib, "get_open_orders_data",
                        lambda app, all_clients=False: pd.DataFrame({"orderId": open_ids}))
    monkeypatch.setattr(ib, "get_executions_data",
                        lambda app, days_back=1: pd.DataFrame({"orderId": exec_ids}))


def test_low_next_valid_id_is_raised_above_used_ids(monkeypatch):
    # nextValidId 3, but 66 is working and 71 filled today: the next order must be 72.
    _patch(monkeypatch, [21, 66, 1, 2], [71])
    app = FakeApp(3)
    ib.OrderApp(app)
    assert app.reserve_order_id() == 72
    assert app.reserve_order_id() == 73


def test_next_valid_id_above_used_ids_is_kept(monkeypatch):
    # TWS's own value already clears every used id: it is not consumed or changed.
    _patch(monkeypatch, [57], [1000, 1001])
    app = FakeApp(1019)
    ib.OrderApp(app)
    assert app.reserve_order_id() == 1019


def test_manual_tws_orders_with_zero_or_negative_ids_are_ignored(monkeypatch):
    # Orders typed into TWS by hand carry id 0 or negative ids; they must not lift the floor.
    _patch(monkeypatch, [0, -5], [])
    app = FakeApp(10)
    ib.OrderApp(app)
    assert app.reserve_order_id() == 10


def test_failed_snapshot_keeps_next_valid_id(monkeypatch):
    # The safety check failing must never block an order: the callback's value stands.
    def boom(*a, **k):
        raise TimeoutError("no reply")
    monkeypatch.setattr(ib, "get_open_orders_data", boom)
    app = FakeApp(5)
    ib.OrderApp(app)
    assert app.reserve_order_id() == 5
