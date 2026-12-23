"""Offline tests for 12-02: describing, discovering, resolving and quoting real options.

No TWS connection is needed. Contract building is pure, and the request helpers
are exercised against a stub app whose callbacks are driven by hand: the
project's standing rule is "stub the app, not the network" (PROJECT.md).
"""

import pytest
from ibapi.contract import Contract

from portutils.ingestion.ibkr_requests import contract


# ── Task 1: contract() field mapping ─────────────────────────────────────────

def _fields(c):
    # The fields this plan touches plus the ones contract() always sets, read
    # off the Contract so two builds can be compared value for value.
    return {
        name: getattr(c, name)
        for name in ("symbol", "secType", "exchange", "currency", "primaryExchange",
                     "lastTradeDateOrContractMonth", "conId", "strike", "right",
                     "multiplier", "tradingClass")
    }


def _legacy_contract(symbol, sec_type="STK", exchange="SMART", currency="USD"):
    # A Contract built the way contract() did before 12-02, as the reference
    # the default path must still match exactly.
    c = Contract()
    c.symbol = symbol
    c.secType = sec_type
    c.exchange = exchange
    c.currency = currency
    return c


def test_default_contract_unchanged():
    # Every existing caller passes only the old arguments; their Contract must
    # be identical to the pre-12-02 build, new option fields left at ibapi defaults.
    assert _fields(contract("SPY")) == _fields(_legacy_contract("SPY"))


@pytest.mark.parametrize("sec_type,exchange", [("IND", "CBOE"), ("FUT", "CME"), ("CASH", "IDEALPRO")])
def test_non_option_types_unchanged(sec_type, exchange):
    # Index, future and FX contracts carry none of the option fields.
    assert _fields(contract("X", sec_type=sec_type, exchange=exchange)) == _fields(
        _legacy_contract("X", sec_type, exchange))


@pytest.mark.parametrize("kwargs,expected", [
    # ETF option: SPY put on SMART.
    (dict(symbol="SPY", sec_type="OPT", exchange="SMART", last_trade_date_or_contract_month="20270115",
          strike=550, right="P", multiplier=100),
     dict(secType="OPT", exchange="SMART", strike=550.0, right="P", multiplier="100", tradingClass="")),
    # Index option: SPX weekly class on CBOE.
    (dict(symbol="SPX", sec_type="OPT", exchange="CBOE", last_trade_date_or_contract_month="20270115",
          strike=5000, right="PUT", multiplier="100", trading_class="SPXW"),
     dict(secType="OPT", exchange="CBOE", strike=5000.0, right="P", multiplier="100", tradingClass="SPXW")),
    # Futures option: ES on CME.
    (dict(symbol="ES", sec_type="FOP", exchange="CME", last_trade_date_or_contract_month="20270319",
          strike=5000, right="c", multiplier=50, trading_class="ES"),
     dict(secType="FOP", exchange="CME", strike=5000.0, right="C", multiplier="50", tradingClass="ES")),
])
def test_option_fields_set(kwargs, expected):
    c = contract(**kwargs)
    got = _fields(c)
    for key, value in expected.items():
        assert got[key] == value, key
    assert got["lastTradeDateOrContractMonth"] == kwargs["last_trade_date_or_contract_month"]


def test_future_and_index_contracts():
    # ES future and SPX index, the underlyings of the option rows above.
    es = contract("ES", sec_type="FUT", exchange="CME", last_trade_date_or_contract_month="202703")
    assert (es.secType, es.exchange, es.lastTradeDateOrContractMonth) == ("FUT", "CME", "202703")
    spx = contract("SPX", sec_type="IND", exchange="CBOE")
    assert (spx.secType, spx.exchange, spx.strike, spx.right) == ("IND", "CBOE", Contract().strike, "")


@pytest.mark.parametrize("given,expected", [("P", "P"), ("put", "P"), (" Put ", "P"),
                                            ("C", "C"), ("call", "C")])
def test_right_normalised(given, expected):
    assert contract("SPY", sec_type="OPT", right=given).right == expected


def test_bad_right_raises():
    with pytest.raises(ValueError, match="right must be"):
        contract("SPY", sec_type="OPT", right="X")


def test_partial_option_allowed():
    # A strike-less, expiry-less option is valid input for resolve_contract.
    c = contract("SPY", sec_type="OPT", right="P")
    assert c.secType == "OPT" and c.lastTradeDateOrContractMonth == ""


# ── Task 2: get_option_chain() and resolve_contract() against a stub app ─────

import time
from types import SimpleNamespace

from portutils.ingestion.ibkr_requests import IBApp, get_option_chain, resolve_contract


def _details(symbol, con_id, trading_class="", exchange="SMART", local_symbol=""):
    # Minimal stand-in for ibapi's ContractDetails: resolve_contract only reads
    # .contract and its symbol/conId/tradingClass/exchange/localSymbol.
    c = Contract()
    c.symbol, c.conId, c.tradingClass, c.exchange, c.localSymbol = (
        symbol, con_id, trading_class, exchange, local_symbol)
    return SimpleNamespace(contract=c)


class StubOptionApp(IBApp):
    """A real IBApp (so the real callbacks and error() run), never connected.

    The two request methods are overridden to replay scripted callbacks
    synchronously, in the order TWS would send them. That exercises the
    store/Event/cleanup logic without a socket.
    """

    def __init__(self, details=(), chain_rows=(), refuse_code=None):
        super().__init__()
        self.scripted_details = list(details)
        self.scripted_chain = list(chain_rows)
        self.refuse_code = refuse_code
        self.sent = []

    def reqContractDetails(self, reqId, contract_obj):
        self.sent.append(("details", contract_obj))
        if self.refuse_code is not None:
            # TWS refuses with an error and then NOTHING: no End callback.
            self.error(reqId, self.refuse_code, "No security definition has been found")
            return
        for d in self.scripted_details:
            self.contractDetails(reqId, d)
        self.contractDetailsEnd(reqId)

    def reqSecDefOptParams(self, reqId, symbol, fut_fop_exchange, sec_type, con_id):
        self.sent.append(("chain", symbol, fut_fop_exchange, sec_type, con_id))
        if self.refuse_code is not None:
            self.error(reqId, self.refuse_code, "No security definition has been found")
            return
        for row in self.scripted_chain:
            self.securityDefinitionOptionParameter(reqId, *row)
        self.securityDefinitionOptionParameterEnd(reqId)


def test_resolve_contract_single_match():
    app = StubOptionApp(details=[_details("SPY", 123, "SPY")])
    got = resolve_contract(app, contract("SPY", sec_type="OPT", right="P"))
    assert got.contract.conId == 123
    # Per-request state is cleaned up, so a long-lived app does not accumulate it.
    assert app.contract_details == {} and app._details_events == {}


def test_resolve_contract_zero_and_many():
    with pytest.raises(LookupError, match="No listing"):
        resolve_contract(StubOptionApp(details=[]), contract("SPY", sec_type="OPT"))
    many = StubOptionApp(details=[_details("SPX", 1, "SPX"), _details("SPX", 2, "SPXW")])
    with pytest.raises(LookupError, match="2 listings") as exc:
        resolve_contract(many, contract("SPX", sec_type="OPT"))
    # The message names each candidate's trading class so the caller can choose.
    assert "class=SPX " in str(exc.value) and "class=SPXW" in str(exc.value)


def test_resolve_contract_refusal_returns_promptly():
    app = StubOptionApp(refuse_code=200)
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="200"):
        resolve_contract(app, contract("SPY", sec_type="OPT", strike=1.5, right="P"), timeout=10)
    # error() set the Event, so the refusal came back long before the timeout.
    assert time.monotonic() - start < 1.0


def test_option_chain_frame_shape_and_order():
    rows = [
        # (exchange, underlyingConId, tradingClass, multiplier, expirations, strikes)
        ("SMART", 756733, "SPY", "100", {"20270115", "20261218"}, {550.0, 500.0}),
        ("CBOE", 756733, "SPY", "100", {"20261218"}, {500.0}),
    ]
    app = StubOptionApp(chain_rows=rows)
    frame = get_option_chain(app, "SPY", con_id=756733)
    assert list(frame.columns) == ["exchange", "trading_class", "multiplier", "expirations",
                                   "strikes", "underlying_con_id"]
    # Sorted by exchange, and expirations/strikes ascending within each row.
    assert list(frame["exchange"]) == ["CBOE", "SMART"]
    smart = frame.iloc[1]
    assert smart["expirations"] == ["20261218", "20270115"] and smart["strikes"] == [500.0, 550.0]
    # The request carried the underlying's secType and conId as IB requires.
    assert app.sent[-1] == ("chain", "SPY", "", "STK", 756733)
    assert app.option_chains == {} and app._chain_events == {}


def test_option_chain_resolves_underlying_when_con_id_missing():
    app = StubOptionApp(details=[_details("SPY", 756733)],
                        chain_rows=[("SMART", 756733, "SPY", "100", {"20261218"}, {500.0})])
    frame = get_option_chain(app, "SPY")
    assert app.sent[0][0] == "details" and app.sent[1][-1] == 756733
    assert len(frame) == 1


def test_option_chain_refusal_returns_promptly():
    app = StubOptionApp(refuse_code=200)
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="200"):
        get_option_chain(app, "SPY", con_id=1, timeout=10)
    assert time.monotonic() - start < 1.0


# ── Task 3: tickOptionComputation storage and sentinels ──────────────────────

def test_greeks_stored_per_tick_label():
    app = IBApp()
    # A model computation on a live subscription: every field valid.
    app.tickOptionComputation(7, 13, 0, 0.18, -0.25, 4.10, 0.0, 0.012, 0.85, -0.06, 600.0)
    row = app.option_greeks[7]["model"]
    assert row["impliedVol"] == 0.18 and row["delta"] == -0.25 and row["theta"] == -0.06
    assert row["undPrice"] == 600.0 and row["delayed"] is False


def test_delayed_ticks_map_to_same_labels():
    app = IBApp()
    app.tickOptionComputation(7, 83, 0, 0.2, -0.3, 5.0, 0.0, 0.01, 0.9, -0.05, 590.0)
    app.tickOptionComputation(7, 80, 0, 0.21, -0.31, 4.9, 0.0, 0.01, 0.9, -0.05, 590.0)
    assert app.option_greeks[7]["model"]["delayed"] is True
    assert set(app.option_greeks[7]) == {"model", "bid"}


def test_sentinels_become_none():
    app = IBApp()
    big = 1.7976931348623157e308
    # IV -1, delta -2, price -1, pvDividend -1, gamma/vega -2, theta -2, und MAX.
    app.tickOptionComputation(3, 10, 0, -1.0, -2.0, -1.0, -1.0, -2.0, -2.0, -2.0, big)
    row = app.option_greeks[3]["bid"]
    for field in ("impliedVol", "delta", "optPrice", "pvDividend", "gamma", "vega",
                  "theta", "undPrice"):
        assert row[field] is None, field


def test_large_negative_theta_kept():
    # An index option can lose more than 2 a day; only the exact -2 is a sentinel.
    app = IBApp()
    app.tickOptionComputation(3, 13, 0, 0.2, -0.4, 80.0, 0.0, 0.001, 12.0, -5.5, 5000.0)
    assert app.option_greeks[3]["model"]["theta"] == -5.5


def test_unknown_tick_type_ignored():
    app = IBApp()
    app.tickOptionComputation(3, 99, 0, 0.2, -0.4, 1.0, 0.0, 0.1, 0.1, -0.1, 1.0)
    assert app.option_greeks == {}


def test_get_contract_details_returns_every_listing():
    # A partial spec (no strike) lists every strike for one expiry; the helper
    # returns them all instead of refusing, which is how the probe picks a
    # strike that actually lists for the chosen expiry.
    from portutils.ingestion.ibkr_requests import get_contract_details
    app = StubOptionApp(details=[_details("SPY", 1, "SPY"), _details("SPY", 2, "SPY"),
                                 _details("SPY", 3, "SPY")])
    got = get_contract_details(app, contract("SPY", sec_type="OPT", right="P"))
    assert [d.contract.conId for d in got] == [1, 2, 3]
    assert app.contract_details == {}


# --- Candidate search and pricing helpers (extracted from the 12-02 scripts) ---

from datetime import date as _date

import pandas as pd

from portutils.ingestion import ibkr_requests as ibr


def test_candidate_expiries_nearest_and_at_least():
    # 82 / 103 / 131 days out from 2026-12-06: "nearest 90" picks the 82-day
    # expiry (what the first paper order did); "at_least 90" skips it.
    today = _date(2026, 12, 6)
    exps = ["20270226", "20270319", "20270416"]
    assert ibr.candidate_expiries(exps, 90, n=1, rule="nearest", today=today) == ["20270226"]
    assert ibr.candidate_expiries(exps, 90, n=3, rule="at_least", today=today) == ["20270319", "20270416"]
    with pytest.raises(ValueError):
        ibr.candidate_expiries(exps, 90, rule="bogus", today=today)


def test_select_chain_row_names_class_and_prefers_exchange():
    frame = pd.DataFrame([
        {"exchange": "AMEX", "trading_class": "2SPY", "strikes": [700.0]},
        {"exchange": "AMEX", "trading_class": "SPY", "strikes": [1.0]},
        {"exchange": "SMART", "trading_class": "SPY", "strikes": [2.0]},
    ])
    assert ibr.select_chain_row(frame, "SPY", "SMART")["strikes"] == [2.0]
    assert ibr.select_chain_row(frame, "SPY", "CBOE")["exchange"] == "AMEX"
    with pytest.raises(LookupError):
        ibr.select_chain_row(frame, "SMH")


class StrikeListingApp(StubOptionApp):
    """Lists exactly one (expiry, strike); refuses every other spec with error 200."""

    def __init__(self, listed_expiry, listed_strike):
        super().__init__()
        self.listed = (listed_expiry, float(listed_strike))

    def reqContractDetails(self, reqId, contract_obj):
        self.sent.append(("details", contract_obj))
        if (contract_obj.lastTradeDateOrContractMonth, contract_obj.strike) != self.listed:
            self.error(reqId, 200, "No security definition has been found")
            return
        self.contractDetails(reqId, _details("SPY", 4242, "SPY"))
        self.contractDetailsEnd(reqId)


def test_find_listed_option_walks_candidates_until_one_lists(monkeypatch):
    # The chain's union lists 700 and 701, but only 700 exists for the expiry:
    # the search must try 701 first (closest to 700.6), then land on 700.
    monkeypatch.setattr(ibr, "date", type("D", (), {"today": staticmethod(lambda: _date(2026, 12, 6))}))
    app = StrikeListingApp("20270319", 700)
    row = pd.Series({"trading_class": "SPY", "expirations": ["20270319"], "strikes": [690.0, 700.0, 701.0]})
    found, tried = ibr.find_listed_option(app, "SPY", row, 700.6, 90, timeout=2)
    assert found.contract.conId == 4242
    assert tried == 2
    sent = [c for kind, c in app.sent if kind == "details"]
    assert [c.strike for c in sent] == [701.0, 700.0]
    assert all(c.right == "P" and c.tradingClass == "SPY" for c in sent)


def test_find_listed_option_none_when_nothing_lists():
    app = StrikeListingApp("20990101", 1)
    row = pd.Series({"trading_class": "SPY", "expirations": ["20270319"], "strikes": [700.0]})
    found, tried = ibr.find_listed_option(app, "SPY", row, 700, 90, timeout=2)
    assert found is None and tried == 1


def test_last_option_price_falls_back_to_trades(monkeypatch):
    calls = []

    def fake_bars(app, c, duration, bar_size, what_to_show="TRADES", **kw):
        calls.append((what_to_show, bar_size))
        return [] if what_to_show == "MIDPOINT" else [{"close": 1.0}, {"close": 2.5}]

    monkeypatch.setattr(ibr, "get_historical_bars", fake_bars)
    assert ibr.last_option_price(None, Contract()) == 2.5
    assert calls == [("MIDPOINT", "1 hour"), ("TRADES", "1 hour")]
    monkeypatch.setattr(ibr, "get_historical_bars", lambda *a, **k: [])
    assert ibr.last_option_price(None, Contract()) is None
