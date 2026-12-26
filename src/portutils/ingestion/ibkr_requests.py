"""IBKR data request helpers built around a single reusable IBApp instance.

This module owns the WHOLE IBKR stack: the connection lifecycle at the top,
then the single ``IBApp`` class, then the concrete request workflows.

Why one combined object (EClient + EWrapper)
--------------------------------------------
The IB Python API (ibapi) uses a dual-class design:

  • EClient  — the *outgoing* side: methods you call to send requests
               (reqHistoricalData, reqAccountSummary, etc.).
  • EWrapper — the *incoming* side: callbacks IBKR fires when data arrives
               (historicalData, accountSummary, error, etc.).

You must combine both into a single object so that (a) you can *send* requests
and (b) the same object *receives* the asynchronous responses.  ``IBApp``
inherits from both and wires them together in ``__init__`` via
``EClient.__init__(self, self)`` — passing ``self`` as both the client and the
wrapper.  ``connect_ib`` / ``disconnect_ib`` (module-level helpers below) drive
the connection lifecycle so the request workflows stay decoupled from it.

Design intent
-------------
There are two separate concerns in this module:

1. ``IBApp`` is the one long-lived object that connects to TWS / Gateway,
   runs the background event loop, and stores the asynchronous callback state.
2. Separate functions / helper classes then issue concrete requests against an
   *instance* of ``IBApp`` by calling ``app.reqHistoricalData()``,
   ``app.reqAccountSummary()``, ``app.placeOrder()``, etc.

This separation keeps the connection plumbing independent from the actual
request workflows.  That was the original intention behind keeping
``get_equity_data()`` separate, and the structure below preserves that.
"""

from __future__ import annotations

import itertools
import math
import pathlib
import threading
import time
from datetime import date, datetime, timedelta, timezone  # timedelta builds the executions lookback window; timezone stamps it UTC; date dates option expiries
from threading import Thread  # connect_ib spins app.run() on a daemon reader thread

import pandas as pd
from ibapi.client import EClient    # outgoing request side of the IB API
from ibapi.wrapper import EWrapper  # incoming callback side of the IB API
from ibapi.contract import Contract
from ibapi.execution import ExecutionFilter  # narrows reqExecutions by time / symbol / side
from ibapi.order import Order


# ═══════════════════════════════════════════════════════════════════════════
# Connection lifecycle (host / port / handshake)
# ═══════════════════════════════════════════════════════════════════════════

def connect_ib(app, host='127.0.0.1', port=7497, client_id=123):
    """Open the IBKR socket on a daemon thread and block until the handshake
    completes.

    Why a background thread?
    ------------------------
    app.run() enters an infinite read-loop that processes incoming IBKR
    messages.  If we ran it on the main thread it would block forever, so we
    spin it off on a daemon thread.  T

    A deamon thread is just a thread that automatically dies when the main process
    exits, so we don't have to worry about cleaning it up manually.

    The main thread is then free to call
    request methods (reqHistoricalData, etc.) while the daemon thread routes
    the asynchronous responses to our EWrapper callbacks.

    Raises ``ConnectionError`` if TWS/Gateway doesn't respond within 10 s.
    """
    def _run():
        try:
            app.connect(host, port, client_id)  # open TCP socket
            app.run()  # blocks forever, dispatching incoming messages
        except Exception as e:
            print(f"Connection error: {e}")

    # daemon=True so the thread dies automatically when the main process exits
    Thread(target=_run, daemon=True).start()

    # Poll up to 10 s (100 × 0.1 s) for nextValidId() + valid server version.
    # We check serverVersion() as an extra guard that the handshake finished.
    for _ in range(100):
        if app.connected:
            try:
                if app.serverVersion() is not None and app.serverVersion() > 0:
                    break
            except Exception:
                pass
        time.sleep(0.1)

    if not app.connected:
        raise ConnectionError(
            f"Failed to connect to IBKR at {host}:{port} — is TWS/Gateway running?"
        )

    print(f"Connected to IBKR (Server Version: {app.serverVersion()})")


def disconnect_ib(app):
    """Close the TCP socket and stop the background event loop.

    Once disconnect() is called the daemon thread's app.run() returns,
    and because it's a daemon thread it is cleaned up automatically.
    """
    try:
        app.disconnect()
        print("Disconnected from IBKR")
    except Exception as e:
        print(f"Disconnect error: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# Helper functions
# ═══════════════════════════════════════════════════════════════════════════

def contract(
    symbol,
    sec_type='STK',  # stock (vs. OPT, FUT, FOP, IND, CASH, CRYPTO)
    exchange='SMART',  # IBKR's smart-routing engine
    currency='USD',
    primary_exchange=None,
    last_trade_date_or_contract_month=None,
    con_id=None,
    strike=None,
    right=None,
    multiplier=None,
    trading_class=None,
):
    """Build a Contract object for the requested instrument.

    One builder serves every instrument class the project trades or prices:

    =========  ===============================================================
    sec_type   what it describes, and which of the optional fields it needs
    =========  ===============================================================
    STK        a share or ETF (SPY, SMH). The defaults are exactly this.
    IND        a cash index (SPX, NDX). Quotable, NOT tradable: the index is
               priced here and traded through its options.
    FUT        a future (ES, NQ): ``last_trade_date_or_contract_month``.
    OPT        an option on a stock, ETF or index: expiry, ``strike``,
               ``right`` and usually ``multiplier``; index options also need
               ``trading_class`` to separate e.g. SPX (monthly) from SPXW
               (weeklies and dailies).
    FOP        an option on a future: as OPT, plus ``trading_class`` to pick
               the quarterly / monthly / weekly series.
    CASH       an FX pair; CRYPTO a crypto pair.
    =========  ===============================================================

    The option fields (``strike``, ``right``, ``multiplier``,
    ``trading_class``) were added for 12-02 and default to None, so every
    existing caller builds the identical Contract it always did. A partially
    specified option (no strike or expiry) is deliberately allowed: that is
    what ``resolve_contract`` sends to ask TWS which listings match.
    """
    c = Contract()
    c.symbol = symbol
    c.secType = sec_type
    c.exchange = exchange
    c.currency = currency

    # conId is IBKR's own primary key for a specific listing — it pins the exact
    # venue and currency line, which symbol+SMART+USD cannot.  A London-listed
    # ETF and a US ETF can share a ticker; asking TWS to re-resolve the bare
    # symbol gets "No security definition has been found" (error 200), whereas
    # the conId the broker already handed us in the position/portfolio snapshot
    # resolves first time.  Symbol is still set so logs stay readable.
    if con_id:
        c.conId = int(con_id)
    if primary_exchange:
        c.primaryExchange = primary_exchange
    if last_trade_date_or_contract_month:
        c.lastTradeDateOrContractMonth = last_trade_date_or_contract_month

    # --- Option and futures-option fields (12-02) ---------------------------
    # Each is set ONLY when supplied, mirroring the fields above: leaving an
    # ibapi default untouched is what keeps every pre-12-02 caller's Contract
    # byte-for-byte what it was.
    #
    # Strike is tested with `is not None`, not truthiness, so a strike of 0 —
    # meaningless for a listed option, but a value a caller might still pass
    # while probing — is not silently dropped and left for TWS to reject.
    if strike is not None:
        c.strike = float(strike)
    # Normalise the put/call flag to IB's one-letter form. TWS accepts both
    # "P" and "PUT", but one canonical form keeps keys, logs and test
    # expectations consistent, and an unknown value fails HERE with a clear
    # message rather than as an opaque error 200 from TWS later.
    if right is not None:
        c.right = _normalise_right(right)
    # ibapi types multiplier as a STRING ("100", "50"), not a number. Coercing
    # here means callers can pass 100 or "100" interchangeably.
    if multiplier is not None:
        c.multiplier = str(multiplier)
    # tradingClass separates listings that share a symbol, expiry and strike:
    # SPX (monthly, AM-settled) versus SPXW (weekly/daily, PM-settled), or ES's
    # quarterly versus weekly option series. Without it such a request matches
    # several contracts and resolve_contract refuses to guess.
    if trading_class:
        c.tradingClass = trading_class

    return c


# Accepted spellings of an option's right, mapped to IB's one-letter form.
# Upper-cased before lookup, so "put", "Put" and "P" are all accepted.
_RIGHT_ALIASES = {"P": "P", "PUT": "P", "C": "C", "CALL": "C"}


# tickOptionComputation tick types -> (label, delayed?). 10-13 are the live
# bid/ask/last/model computations; 80-83 are the same four on the delayed tier.
_OPTION_COMPUTATION_TICKS = {
    10: ('bid', False), 11: ('ask', False), 12: ('last', False), 13: ('model', False),
    80: ('bid', True), 81: ('ask', True), 82: ('last', True), 83: ('model', True),
}


def _clean_greek(value, non_negative=False, bounds=None, sentinel=None):
    """Return a greek as a float, or None when IB sent a not-computed sentinel."""
    # None or a non-number from a future ibapi change: treat as missing.
    if value is None:
        return None
    value = float(value)
    # Double.MAX_VALUE (1.7976931348623157e308) and NaN are IB's "unset"
    # markers in every field, whatever its range.
    if not math.isfinite(value) or abs(value) > 1e300:
        return None
    # An explicit sentinel for fields whose valid range includes negatives.
    if sentinel is not None and value == sentinel:
        return None
    # Fields that cannot be negative (vol, prices, gamma, vega): any negative
    # value is IB's -1 / -2 sentinel, never a real reading.
    if non_negative and value < 0:
        return None
    # Bounded fields (delta in [-1, 1]): a value outside is a sentinel.
    if bounds is not None and not (bounds[0] <= value <= bounds[1]):
        return None
    return value


def _normalise_right(right):
    """Map 'P'/'PUT'/'C'/'CALL' (any case) to 'P' or 'C'; raise on anything else."""
    # Strip and upper-case first so stray whitespace or lower case from a
    # config file or a notebook cell cannot produce a near-miss.
    key = str(right).strip().upper()
    # Refuse unknown values loudly: an unrecognised right would otherwise reach
    # TWS and come back as a generic "no security definition" error that hides
    # the real cause.
    if key not in _RIGHT_ALIASES:
        raise ValueError(f"right must be one of P/PUT/C/CALL, got {right!r}")
    return _RIGHT_ALIASES[key]


def contract_specs_from_portfolio(portfolio_df, symbol_col='symbol'):
    """Build per-symbol contract kwargs from an account snapshot.

    # ========================================================================
    # WHY THIS EXISTS — the broker already knows the contract.
    # get_account_updates() / get_positions_data() return conId, secType,
    # exchange and currency for every holding, because updatePortfolio() and
    # position() copy them off the Contract object IBKR sends.  Historical-data
    # helpers then threw all of that away and rebuilt a bare STK/SMART/USD
    # contract from the ticker alone, which fails for every non-US listing in
    # the account.  This maps the snapshot back into kwargs for contract(), so
    # a pull covers exactly the lines that are actually held.
    #
    # Pure: no connection, no I/O.  Feed it a DataFrame, get a dict.
    # ========================================================================

    Parameters
    ----------
    portfolio_df : pd.DataFrame
        Output of get_account_updates() (or get_positions_data()) — needs a
        symbol column plus any of conId / secType / exchange / currency.
    symbol_col : str
        Name of the ticker column.  Default 'symbol'.

    Returns
    -------
    dict[str, dict]
        Mapping symbol -> kwargs suitable for ``contract(sym, **kwargs)``.
        Empty dict when the frame is empty or has no symbol column.
    """
    if portfolio_df is None or len(portfolio_df) == 0 or symbol_col not in portfolio_df.columns:
        return {}

    specs = {}
    for _, row in portfolio_df.iterrows():
        sym = row.get(symbol_col)
        # Guard against blank/NaN tickers — a spec keyed on NaN can never match
        # a requested symbol and would silently do nothing.
        if not sym or (isinstance(sym, float) and pd.isna(sym)):
            continue

        spec = {}
        con_id = row.get('conId')
        if con_id and not pd.isna(con_id):
            spec['con_id'] = int(con_id)
        sec_type = row.get('secType')
        if sec_type and not pd.isna(sec_type):
            spec['sec_type'] = str(sec_type)
        currency = row.get('currency')
        if currency and not pd.isna(currency):
            spec['currency'] = str(currency)
        # ══════════════════════════════════════════════════════════════════════
        # THE ROW'S `exchange` IS THE LISTING VENUE, NOT A ROUTING INSTRUCTION.
        # Copying it into Contract.exchange (IBIS2 / LSEETF / LSE / NYSE) means
        # DIRECT ROUTING, which trips IB's precautionary warning 10311 —
        #   "This order will be directly routed to LSE. Direct routed orders may
        #    result in higher trade fees."
        # — and TWS then HOLDS the order for manual confirmation. Every foreign
        # leg of a live rebalance arrived in the Pending panel with a Transmit
        # button instead of working, which looks identical to a lost order.
        #
        # The listing venue belongs in primaryExchange, whose whole job is to
        # disambiguate a ticker WITHOUT dictating a route. With conId +
        # primaryExchange the contract is already unambiguous, so exchange is free
        # to be SMART and let IB pick the venue — no warning, no hold.
        # ══════════════════════════════════════════════════════════════════════
        spec['exchange'] = 'SMART'
        exchange = row.get('exchange')
        if exchange and not pd.isna(exchange) and str(exchange).upper() != 'SMART':
            spec['primary_exchange'] = str(exchange)

        specs[str(sym)] = spec

    return specs


def market_order(action, quantity, good_after=None):
    """
    Builds a basic market order, in the standard IBKR Order
    object format

    ``good_after`` (plan 10-08) is an optional IBKR goodAfterTime string,
    'YYYYMMDD-HH:MM:SS' in UTC (``console.targets.good_after_string``): the order
    is accepted now but stays inactive until then, so a rebalance computed in the
    evening fires one hour after the next open. None leaves the order as before.
    """
    order = Order()
    order.action = action.upper()
    order.orderType = 'MKT'
    order.totalQuantity = quantity
    # TIME IN FORCE IS NOT OPTIONAL. ibapi's Order() leaves `tif` as the empty string,
    # and TWS refuses the order outright with "Invalid time in force:Empty" — every
    # order in a batch, with no partial success and nothing appearing in the Orders
    # panel. DAY is the right default for a rebalance: the decision was made from
    # today's weights and today's marks, so an unfilled remainder should expire with
    # them rather than sit on the book overnight and fill against tomorrow's prices.
    # (crypto_marketable_limit_order sets "IOC" for its own reasons — that path always
    # worked, which is exactly why this gap went unnoticed.)
    order.tif = 'DAY'
    # eTradeOnly / firmQuoteOnly were REMOVED from the Order class in ibapi
    # >=10.19. On older builds they default to True and block routing for retail;
    # on newer builds setting them either raises AttributeError or makes TWS
    # reject with "Error validating request" (321). Guard with hasattr so the
    # same builder runs on both old and new ibapi.
    if hasattr(order, "eTradeOnly"):
        order.eTradeOnly = False
    if hasattr(order, "firmQuoteOnly"):
        order.firmQuoteOnly = False
    # Timed activation (plan 10-08). Set only when asked, so every existing caller sends
    # exactly the order it sent before.
    if good_after:
        order.goodAfterTime = good_after
    return order


def limit_order(action, quantity, limit_price):
    """
    Build a basic limit order:
    This starts with the market_order function defined above,
    because it already initialises the standard Order() object that IBKR
    expects, and already assigns some of the initial parameters, like 
    the action and quantity. We then modify the orderType to be a limit order,
    and set the lmtPrice to the limit_price provided as an input argument
    """
    order = market_order(action, quantity)
    order.orderType = 'LMT'
    order.lmtPrice = float(limit_price)
    return order


def crypto_marketable_limit_order(action, quantity, ref_price, tick=0.50, buf_bps=10):
    """Build a marketable IOC limit order for crypto (PAXOS).

    PAXOS (IB's crypto venue) DOES NOT accept MKT orders. It only supports LMT
    with tif="IOC" (immediate-or-cancel marketable limit). Submitting MKT is the
    most common cause of silent crypto-order rejection (error 201 /
    "Order rejected - reason:").

    Strategy: build a "marketable" limit by crossing the spread by a small buffer
    so the IOC fills against the resting opposite side. If the order doesn't fill
    within the IOC window, TWS cancels it rather than resting it on the book.

    Parameters
    ----------
    action : str       'BUY' or 'SELL'.
    quantity           Order size (Decimal preferred for fractional crypto so it
                       doesn't serialise as e.g. "0.0010000000000001").
    ref_price : float  Reference price to cross from — the caller passes the ask
                       for a BUY and the bid for a SELL (or last price as a
                       fallback). The None-check stays in the caller, which has
                       the UI context to surface an error; this builder assumes a
                       valid ref_price.
    tick : float       Min price increment for the symbol. PAXOS BTC/USD uses a
                       coarse minTick (currently $0.50, sometimes higher at very
                       high BTC prices). $0.50 is a conservative default that works
                       for all current PAXOS crypto symbols; for a more robust impl
                       query reqContractDetails and use details.minTick.
    buf_bps : float    Spread-crossing buffer in basis points. 10 bps (0.1%) is
                       tight enough to avoid bad fills, wide enough to clear normal
                       PAXOS spread (~5-20 bps on BTC/USD).
    """
    order = Order()
    order.action = action.upper()
    order.orderType = 'LMT'
    order.totalQuantity = quantity
    # Cross the spread by buf_bps: BUY slightly above ref, SELL slightly below, so
    # the marketable limit actually crosses and the IOC can fill immediately.
    buf = (1.0 + buf_bps / 10000.0) if order.action == "BUY" else (1.0 - buf_bps / 10000.0)
    raw_px = ref_price * buf
    # Submitting a price off the tick grid triggers Error 110 "price does not
    # conform to the minimum price variation". Snap to the next valid grid point
    # in the SAFE direction: round UP for BUY (so the marketable limit still
    # crosses), round DOWN for SELL.
    if order.action == "BUY":
        snapped = math.ceil(raw_px / tick) * tick
    else:
        snapped = math.floor(raw_px / tick) * tick
    order.lmtPrice = round(snapped, 2)
    order.tif = "IOC"
    # PAXOS quotes 24/7; without this flag, off-hours orders (which is most of the
    # time for crypto) get rejected as "outside RTH".
    order.outsideRth = True
    # Same eTradeOnly / firmQuoteOnly hasattr guard as market_order — see there.
    if hasattr(order, "eTradeOnly"):
        order.eTradeOnly = False
    if hasattr(order, "firmQuoteOnly"):
        order.firmQuoteOnly = False
    return order


def _wait_for(event, timeout, label):
    """Shared polling helper for async IBKR callbacks."""
    # IBKR's API is asynchronous, so we often need to wait for a 
    # callback to arrive before we can proceed.  This helper
    #  function takes a threading.Event object that the relevant 
    # callback will set when it arrives, and then waits for that
    #  event to be set, with a timeout to avoid waiting indefinitely.
    if not event.wait(timeout):
        raise TimeoutError(f'Timed out waiting for IBKR {label}.')


def _coerce_account_values(df):
    """Convert account-summary value strings to numerics where possible."""
    if df.empty or 'value' not in df.columns:
        return df
    df = df.copy()
    df['value'] = pd.to_numeric(df['value'], errors='coerce').fillna(df['value'])
    return df


def connection_status(app):
    """Print and return the connection state of an IBApp.

    Checks both the socket layer (EClient.isConnected) and our handshake flag
    (app.connected) so stale True values from a dropped TWS session are visible.
    Returns True only when both layers agree the connection is live.
    """
    socket_ok = app.isConnected()
    handshake_ok = app.connected
    accounts = ', '.join(app.managed_accounts) if app.managed_accounts else 'unknown'
    print(f"Socket   : {'open' if socket_ok else 'closed'}")
    print(f"Handshake: {'complete' if handshake_ok else 'not complete'}")
    print(f"Account(s): {accounts}")
    return socket_ok and handshake_ok


def reconnect(app, host='127.0.0.1', port=7497, client_id=123):
    """Close an existing IBApp connection and open a fresh one.

    Use this when TWS was restarted and error 326 (client ID already in use)
    appears.  Pass a different client_id if 123 is still held by TWS.
    Returns the same app instance, reconnected.
    """
    try:
        app.close()
    except Exception:
        pass
    app.connected = False
    app.next_order_id = None
    app.start(host=host, port=port, client_id=client_id)
    return app


def _ensure_connected_app(app=None, host='127.0.0.1', port=7497, client_id=123):
    """Return a connected IBApp plus a flag telling us whether we own it."""
    if app is not None:
        return app, False

    app = IBApp()
    app.start(host=host, port=port, client_id=client_id)
    return app, True


DEFAULT_SYMBOLS = ['STX', 'LNG', 'JPM', 'FRES', 'RTX']


# The tags parameter for reqAccountSummary() must be a single comma-separated
# STRING — not a list.  This is explicitly typed as `tags: str` in the ibapi
# source (ibapi/client.py) and documented as:
#   "tags:str - A comma-separated list of account tags."
# Passing a Python list would cause a serialisation error.  We pre-join here
# so the default is ready to use directly.
DEFAULT_TAGS = ','.join([
    'NetLiquidation',        # total account value if liquidated
    'TotalCashValue',        # cash including futures P&L
    'GrossPositionValue',    # sum of abs(position values)
    'BuyingPower',           # max marginable US stock purchase
    'AvailableFunds',        # equity with loan value - initial margin
    'ExcessLiquidity',       # equity with loan value - maintenance margin
    'FullMaintMarginReq',    # maintenance margin across all positions
    'FullInitMarginReq',     # initial margin across all positions
    'RealizedPnL',
    'UnrealizedPnL',
])

_TERMINAL_ORDER_STATES = {
    'Filled',
    'Cancelled',
    'ApiCancelled',
    'Inactive',
}

# Order states meaning "this order is alive at IB". An order in one of these was NOT
# rejected, whatever advisory message arrived alongside it — see wait_for_order_ack,
# where a live status demotes a recorded error to a notice.
_LIVE_ORDER_STATES = {
    'PendingSubmit',
    'PreSubmitted',
    'Submitted',
    'ApiPending',
    'PartiallyFilled',
    'Filled',
}

# Sub-2100 codes that are WARNINGS about an accepted order rather than failures.
# 399 is IB's "Order Message", e.g. "Warning: Your order will not be placed at the
# exchange until 2026-07-27 09:00" for a market order sent while the venue is shut.
# The 2100+ band is advisory by convention; these are the exceptions below it.
_ADVISORY_ORDER_CODES = {399}


# ═══════════════════════════════════════════════════════════════════════════
# Shared IB app class
# ═══════════════════════════════════════════════════════════════════════════

class IBApp(EWrapper, EClient):
    """Single TWS/Gateway app that stores callback state for many request types.

    This class is intentionally *not* the place where we define the higher-level
    data-fetching workflows.  Its job is narrower:

    - connect to TWS / Gateway
    - keep the background event loop alive on a separate thread
    - receive EWrapper callbacks
    - store the latest state so separate functions / helpers can use it
    """

    def __init__(self, on_tick=None):
        # IBApp is BOTH the EClient (outgoing: it SENDS requests) and the
        # EWrapper (incoming: it RECEIVES the asynchronous callbacks).  The IB
        # API requires the client to be constructed with a reference to the
        # wrapper that will receive its callbacks.  Because this one object plays
        # both roles, we pass `self` as that wrapper — hence
        # EClient.__init__(self, self): the first `self` is the client being
        # initialised, the second `self` is the wrapper it will route incoming
        # messages to.
        #
        # How this could instead have been done with super():
        #   Previously IBApp inherited from an intermediate base (IBKRApp) and
        #   called super().__init__() here.  That base's __init__ in turn ran
        #   EClient.__init__(self, self) for us, so a single super() call set up
        #   all the shared client/wrapper plumbing before we added our own state
        #   containers below.  The appeal of super() is that it follows the MRO
        #   (Method Resolution Order — the fixed order Python searches base
        #   classes for a method/attribute), so if another base were inserted
        #   later, super() would initialise it without us naming the class.
        # Why we DON'T use super() here:
        #   We have collapsed that intermediate base away — IBApp now inherits
        #   EWrapper and EClient directly — so there is a single, fixed base to
        #   initialise.  Naming EClient.__init__ explicitly is clearer about what
        #   is being set up, and avoids any ambiguity over which base super()
        #   would resolve to first across the two-parent MRO.
        EClient.__init__(self, self)

        # Flipped to True by nextValidId() — the first callback IBKR fires after a
        # successful TCP + handshake connection — and back to False by
        # connectionClosed().  connect_ib() polls this before letting callers send
        # requests, and reserve_order_id() also gates on it for a quick local check.
        self.connected = False

        self.on_tick = on_tick

        # For the below, it is key to understand threads and locks

        # == What a thread is and why we use it ==
        # A thread is a separate flow of execution 
        # Within the IB API, the socket connection to TWS/Gateway runs on a background thread 
        # that listens for incoming messages and dispatches them to the appropriate EWrapper callbacks.
        # On the other hand, the main thread is where we issue requests and run our application logic.
        # The fact that we have at least 2 threads (main thread + IB API thread) is why we need to be
        #  careful about shared state and use locks

        # === What a lock is and why we use it ===
        #  note that all a lock is is a synchronization primitive that can be used
        #  to protect access to shared resources in a multi-threaded environment.

        # Operationally, it is used a 'with self.lock' guard around any code 
        # that reads or writes shared state, to make sure that only one thread 
        # can execute that code at a time, which prevents race conditions and
        #  keeps the internal state consistent even when multiple callbacks arrive concurrently.

        # In object terms, what this is specifically is an instance of a threading.RLock()
        #  object,  which is a type of lock that can be acquired multiple times by the
        #  same thread without causing a deadlock.
        self.lock = threading.RLock()

        # These counters hand out unique request IDs and order IDs.  Keeping
        # them on the app ensures every helper function uses the same shared
        # connection-safe sequence.
        # set to be an itertools.count() object that generates an infinite 
        # sequence of integers starting from 1.
        self._req_id_source = itertools.count(1)
        # Next valid order id, populated by the nextValidId() EWrapper callback
        # right after connect. Required by placeOrder; we increment per order
        # (locally, via reserve_order_id) rather than re-querying IBKR each time.
        self.next_order_id = None

        # Store transient events per request so caller-side helper functions can
        # block until the matching callback stream is complete.
        self._hist_events = {}
        self._account_events = {}
        self._pnl_events = {}

        # --- Option contract state (12-02) ----------------------------------
        # Option chains from reqSecDefOptParams, keyed by reqId -> list of one
        # dict per (exchange, tradingClass) row that securityDefinitionOption-
        # Parameter delivers. A list, not a single dict, because ONE request
        # answers once per exchange the underlying's options list on.
        self.option_chains = {}
        # Completion events for those chain requests, set by
        # securityDefinitionOptionParameterEnd (or by error() on a refusal).
        self._chain_events = {}
        # ContractDetails from reqContractDetails, keyed by reqId -> list. A
        # partially specified contract can match MANY listings, so every match
        # is kept; resolve_contract decides whether exactly one came back.
        self.contract_details = {}
        # Completion events for contract-details requests, set by
        # contractDetailsEnd (or by error() on a refusal).
        self._details_events = {}
        # Implied vol and greeks from tickOptionComputation, keyed by
        # reqId -> {tick label -> fields}. Filled while a reqMktData
        # subscription on an option is open; see tickOptionComputation.
        self.option_greeks = {}

        # Terminal request errors, keyed by reqId -> (errorCode, errorString),
        # written by error().  TWS answers a REJECTED request with an error and
        # then nothing else — no historicalDataEnd, no accountSummaryEnd — so the
        # error callback is the ONLY place a waiter can learn the request died.
        # Callers read this after their event unblocks to distinguish "the data
        # arrived" from "the request was refused" (see get_equity_data).
        self.req_errors = {}

        # NON-terminal messages, keyed the same way. TWS says plenty that does not
        # end a request but does explain its behaviour — warning 10311 ("directly
        # routed", which makes TWS hold the order for manual confirmation) being the
        # case that matters most here. Recording it separately keeps the terminal
        # test honest while preserving the only evidence that an order was seen at
        # all: without this, five orders sitting visibly in the TWS Pending panel
        # were reported as "never received".
        self.req_notices = {}

        # ══════════════════════════════════════════════════════════════════════
        # APPEND-ONLY MESSAGE LOGS — the two dicts above are only a SUMMARY.
        # req_errors / req_notices hold ONE tuple per reqId, so a second message
        # about the same order OVERWRITES the first. That is fine for a waiter
        # asking "did this request die?", and useless for a trader asking "what
        # did TWS say about order 15?" — an order can draw several messages (a
        # 399 warning about the open, then a 201 refusal), and only the last of
        # each kind survived.
        #
        # These three keep everything. Errors and notices are kept SEPARATELY
        # because the question is usually asked one kind at a time ("was it
        # refused?" vs "why is it held?"), and req_messages keeps both in
        # ARRIVAL ORDER for the times when the sequence is the point.
        #
        # LIFETIME: they grow for the life of this IBApp instance. Nothing is
        # pruned and there is no time window — which is exactly why a rejection
        # is still readable long after the cell that submitted the order has
        # finished (its print, made on the reader thread, is not). Tens of
        # orders per session makes the unbounded growth academic.
        # ══════════════════════════════════════════════════════════════════════
        # reqId -> [(errorCode, errorString), ...], terminal messages only.
        self.req_error_log = {}
        # reqId -> [(errorCode, errorString), ...], advisory messages only.
        self.req_notice_log = {}
        # reqId -> [{'code', 'text', 'kind', 'ts'}, ...], both kinds interleaved.
        #
        # DELIBERATELY WITHOUT A CONSUMER, and kept anyway. Nothing reads 'code',
        # 'text', 'kind' or 'ts'; the only production reader counts len() of it for
        # the quiet-period exit in wait_for_order_ack, and could just as well add the
        # two logs above. It exists as a RAW AUDIT TRAIL: the arrival order across
        # both kinds, which the split logs flatten away, for the debugging session
        # where the sequence of a warning and a refusal is the thing in question.
        # Do not go looking for the reader — there isn't one, and that is the design.
        self.req_messages = {}

        # Market-data style state.
        self.managed_accounts = []
        # Error codes whose console line is suppressed (13-04, 2026-12-06). Empty by default, so
        # every existing caller prints exactly as before. A research script sets e.g.
        # {200, 2188, 366} when a strike search triggers dozens of expected refusals (200) and
        # option bars arrive with the harmless 2188 / 366 advisories. error() still records and
        # unblocks every code; only the print is skipped.
        self.quiet_error_codes = set()
        # Latest trade price, written by tickPrice() when tickType is LAST (4/68).
        # note that tickPrice is the built-in EWrapper callback that IBKR fires 
        # when a new price tick arrives, and it passes the price and tickType as arguments.
        self.last_price = None
        # Latest top-of-book quote, written by tickPrice() for BID (1/66) /
        # ASK (2/67). Used to synthesize a mid when LAST is stale (FX/CRYPTO).
        self.bid = None
        self.ask = None
        # Active secType (set by the GUI right before reqMktData). Gates
        # _maybe_emit_mid: FX/CRYPTO ("CASH"/"CRYPTO") keep emitting mids even
        # after a LAST has been seen because their LAST stream is sparse/stale;
        # equities (STK) suppress mids in favour of genuine LAST prints.
        self.sectype = "STK"
        # Dedup guard so identical consecutive synthesized mids don't spam on_tick.
        self._last_emitted_mid = None
        # Provenance tag set right before each on_tick call so the consumer/log can
        # see where the price came from (a real LAST tick vs a synthesized mid).
        self._last_tick_source = "?"
        # Net liquidation value, written by accountSummary() on the NetLiquidation
        # tag. A convenience for UIs that want a single account-value number
        # without re-deriving it from account_summary_by_tag.
        self.account_value = None

        # Historical bars keyed by reqId so multiple symbols can be in flight
        # without colliding in the same list.
        self.historical_data = {}

        # Account summary rows are naturally flat records; we also keep a tag
        # lookup keyed by (account, tag) for quick inspection if needed.
        self.account_summary_rows = []
        self.account_summary_by_tag = {}

        # Positions / portfolio / order state are keyed by account + contract
        # identity (or orderId) so updates overwrite cleanly over time.
        self.positions = {}
        self.portfolio = {}
        self.open_orders = {}
        self.order_status = {}
        self.executions = []
        # Commissions arrive on their OWN callback (commissionReport), separately from the
        # fill itself and possibly after it, keyed by execId. Kept in a dict so
        # get_executions_data can join them back onto the executions once both have landed —
        # without this every fill looks free and any cost analysis is silently wrong.
        self.commissions = {}
        self.account_pnl = {}
        self.contract_pnl = {}

        # Shared completion events for request types that IBKR finishes with an
        # "...End" callback.
        self.positions_event = threading.Event()
        self.open_orders_event = threading.Event()
        self.account_updates_event = threading.Event()
        self.executions_event = threading.Event()

    # --- Connection lifecycle ---------------------------------------------

    def start(self, host='127.0.0.1', port=7497, client_id=123):
        """Connect this app instance to TWS / Gateway.

        If a client ID is already in use (error 326), retries automatically
        with client_id+1 and client_id+2 before giving up.
        """
        tried = []
        for attempt_id in (client_id, client_id + 1, client_id + 2):
            try:
                self.close()
            except Exception:
                pass
            self.connected = False
            self.next_order_id = None
            tried.append(attempt_id)
            try:
                # try a slightly different id
                connect_ib(self, host=host, port=port, client_id=attempt_id)
                return self
            except ConnectionError:
                continue
        raise ConnectionError(
            f'Failed to connect with client IDs {tried}. '
            'Check that TWS/Gateway is running and the API port is enabled.'
        )

    def close(self):
        """Disconnect this app instance from TWS / Gateway."""
        disconnect_ib(self)

    # --- Small app-level utilities ----------------------------------------

    def next_req_id(self):
        """Return the next unique request ID for a helper function."""
        with self.lock:
            # the next() call advances the counter, so the next caller will 
            # get a different ID
            # the counter being referred to is the _req_id_source, which is 
            # as per initialisation of this IBApp class, set to be an 
            # itertools.count() object that generates an infinite sequence of
            #  integers starting from 1. Each time next() is called on it,
            #  it returns the next integer in the sequence. 
            # By using a lock around this, we ensure that even if multiple
            #  threads call next_req_id() at the same time, they won't get
            #  the same ID because the lock will serialize access to the counter.
            return next(self._req_id_source)

    def reserve_order_id(self, timeout=10):
        """Wait for TWS to provide the next valid order ID, then reserve it.

                IBKR sends the next valid order ID via the `nextValidId` callback.
                Once we have an initial value, we can safely increment locally per
                order (IBKR recommends this pattern).

                Why this exists (and why we increment locally)
                ---------------------------------------------
                - IBKR's guidance says the `nextValidId` value *may* be queried on each
                    request.
                - However, it is often recommended to request it once at the beginning
                    of the session (via the `nextValidId` callback), and then locally
                    increment the value for each subsequent order.
                - This method implements that approach.

        Notes
        -----
        - If `timeout` is 0, this method does not wait; it will raise if
          `nextValidId` has not arrived yet.
        - This method increments `self.next_order_id` under a lock so multiple
          callers cannot reserve the same ID.
        """
        # first, check that we're connected at all before trying to reserve an
        #  order ID, because if we're not connected, we won't receive the 
        # nextValidId callback and the logic below will just wait until it times out.
        if not self.connected:
            raise ConnectionError('IBApp is not connected to TWS/Gateway.')

        # `next_order_id` is populated by the `nextValidId` callback. Because
        # the socket/event loop is running on a background thread, the main
        # thread may reach this method before that callback fires.
        #
        # If a timeout is provided, we poll briefly to give TWS/Gateway time
        # to deliver the callback. If timeout==0, we skip waiting and fail fast.
        # we only wait for a callback because upon connection, we should receive a
        # self.next_order_id from the nextValidId callback, automatically


        if self.next_order_id is None and timeout:
            # Compute an absolute deadline so our polling loop cannot run
            # indefinitely if IBKR never responds.
            deadline = time.time() + timeout
            while self.next_order_id is None and time.time() < deadline:
                # Small sleep keeps CPU usage low while we wait for the
                # callback thread to update `self.next_order_id`.
                time.sleep(0.1)

        # if after the above loop, we still don't have a next_order_id, 
        # it means we timed out waiting for the callback
        if self.next_order_id is None:
            raise RuntimeError('No nextValidId received yet.')

        # Reserve the current ID and increment it so the next caller gets a
        # fresh one. This is protected by `self.lock` to prevent two callers
        # from reserving the same order ID if they place orders concurrently.
        with self.lock:
            order_id = self.next_order_id
            # this time, as per recommendations from IBKR, we don't wait for the
            # connection's own callback to update self.next_order_id, but we just
            #  increment it locally for each new order we place,
            self.next_order_id += 1

        return order_id

    # --- EWrapper callbacks: connection / handshake -----------------------

    def nextValidId(self, orderId):
        # IBKR fires this as its FIRST message after a successful handshake, so it
        # doubles as our "connection ready" signal (connect_ib() polls connected).
        # Set next_order_id BEFORE flipping connected so the connect_ib() poll loop
        # cannot observe connected=True while next_order_id is still None (race
        # window between the two lines).  We set connected here directly now that
        # IBApp has no IBKRApp parent to delegate to.
        self.next_order_id = orderId
        self.connected = True

    def connectionClosed(self):
        # Called by IBKR when the socket is closed (TWS restart, network drop).
        # Reset connected so callers and reserve_order_id() see an accurate flag
        # rather than a stale True left over from the last successful handshake.
        self.connected = False

    def error(self, reqId, *args):
        # ibapi 10.30+ widened this callback: legacy signature was
        #   (reqId, errorCode, errorString, advancedOrderRejectJson="")
        # newer builds (10.47+) pass an additional `errorTime` (epoch ms) and may
        # reorder/extend further. Accept *args and locate fields by type to stay
        # forward-compatible.
        # note that this fires separately for each reqId, and for each error message
        # corresponding to that reqId
        #
        # ══════════════════════════════════════════════════════════════════════
        # THE errorTime TRAP. On ibapi 10.47 the real signature is
        #     error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson)
        # so errorTime comes FIRST and is also an int. Taking "the first int" as the
        # error code therefore reads an epoch-millisecond timestamp as the code, and
        # everything downstream that switches on the code silently stops working:
        # the routine 2104/2106/2158/2176 farm-status pings were printed as errors
        # (`IB Error -1: 1785082784783 - Market data farm connection is OK`), and the
        # terminal-error handling below never fired because an epoch value is always
        # >= 2100 — so a rejected order was recorded as "no answer from TWS" when TWS
        # had in fact answered plainly.
        #
        # An epoch-ms timestamp is ~1.7e12; no IB error code is above five digits, so
        # magnitude separates them unambiguously and keeps working if the argument
        # order changes again.
        # ══════════════════════════════════════════════════════════════════════
        errorTime = None
        errorCode = None
        errorString = ""
        for a in args:
            if isinstance(a, int) and not isinstance(a, bool):
                if a > 10 ** 11:          # epoch milliseconds, not an error code
                    errorTime = a
                elif errorCode is None:
                    errorCode = a
            elif isinstance(a, str) and not errorString:
                errorString = a
        # Codes 2104 ("Market data farm connection is OK"), 2106 ("HMDS data farm
        # connection is OK"), 2158 ("Sec-def data farm connection is OK") and 2176
        # are routine connection-status pings, not errors — swallow them so they
        # don't clutter the console.
        if errorCode in (2104, 2106, 2158, 2176):
            return
        # Codes a caller has chosen not to see (quiet_error_codes, 13-04): ONLY the print is
        # skipped. The bookkeeping below still runs, because a muted 200 must still unblock the
        # waiter at once, or the candidate search would sit out a full timeout per strike.
        if errorCode not in self.quiet_error_codes:
            print(f"IB Error {reqId}: {errorCode} - {errorString}")

        # --- Unblock whoever is waiting on this request ----------------------
        # TWS sends NO terminating callback for a request it refused: a rejected
        # reqHistoricalData never produces historicalDataEnd, so the Event that
        # _wait_for() is blocked on would stay unset until the timeout expires
        # and then raise.  That turns a 1-second "no such contract" into a 30s
        # stall that aborts an entire multi-symbol pull.  Record the failure and
        # set the event here so the waiter returns immediately and can report
        # WHY rather than guessing "timed out".
        #
        # Which codes are terminal: reqId < 0 means the message is connection-level
        # (data-farm status, TWS notices) and belongs to no request at all.  Codes
        # >= 2100 are the advisory band — delayed-data substitutions, farm
        # connect/disconnect churn — which arrive alongside a request that is still
        # very much alive.  Everything below 2100 with a real reqId (200 "no
        # security definition", 162 "historical data request failed", 321 "error
        # validating request", ...) genuinely ends that request.
        #
        # Note the 10000+ band (10311 "directly routed", and its neighbours) is also
        # advisory: the order lives on, though TWS may hold it for confirmation. So it
        # is recorded as a NOTICE rather than dropped — "not terminal" and "not worth
        # keeping" are different claims, and treating them as one made held orders
        # indistinguishable from lost ones.
        if reqId is None or reqId < 0 or errorCode is None:
            return
        # Not every sub-2100 code is a failure. 399 is IB's "Order Message" — a warning
        # attached to an order that was ACCEPTED, e.g.
        #   "Warning: Your order will not be placed at the exchange until 2026-07-27 09:00"
        # for a market order submitted while the venue is shut. Classifying that as
        # terminal made five PreSubmitted orders print as "REJECTED" while they sat
        # perfectly healthy in the book, queued for the open.
        #
        # ONE classification, computed once and reused by both the append-only logs
        # and the summary dicts below. Writing the same condition out twice is how
        # the log and the summary drift apart, and a message filed as an error in
        # one and a notice in the other is worse than either alone.
        is_advisory = errorCode >= 2100 or errorCode in _ADVISORY_ORDER_CODES

        # Append to the append-only logs FIRST, so nothing is lost even for the
        # kinds the summary dicts are about to overwrite. See the block comment in
        # __init__ for why a single-slot dict was not enough.
        with self.lock:
            self.req_messages.setdefault(reqId, []).append({
                'code': errorCode,
                'text': errorString,
                'kind': 'notice' if is_advisory else 'error',
                # Wall-clock arrival, so a frame can order messages that share a
                # reqId and show how far after the submit a refusal came back.
                'ts': time.time(),
            })
            log = self.req_notice_log if is_advisory else self.req_error_log
            log.setdefault(reqId, []).append((errorCode, errorString))
        # after we have covered the append-only logs, we can then move onto the
        # summary dicts, which only hold the last message of each kind per reqId.
        # these summary dicts are the built-in objects populated by IBKRs error() callback
        # note that these only store one tuple per reqId, so a second message about the
        #  same order OVERWRITES the first.
        if is_advisory:
            with self.lock:
                self.req_notices[reqId] = (errorCode, errorString)
            return
        with self.lock:
            self.req_errors[reqId] = (errorCode, errorString)
        # The reqId space is shared across request types, so at most one of these
        # dicts holds the id; setting all three that match is safe and saves the
        # caller from having to tell error() which kind of request it issued.
        # 12-02 added the option-chain and contract-details events to the same
        # sweep (now five dicts): reqSecDefOptParams and reqContractDetails are
        # refused exactly like reqHistoricalData — error 200 and then silence —
        # so without them here a bad conId or strike would stall for the full
        # timeout instead of returning the reason at once.
        for pending in (self._hist_events, self._account_events, self._pnl_events,
                        self._chain_events, self._details_events):
            event = pending.get(reqId)
            if event:
                event.set()

    def managedAccounts(self, accountsList):
        self.managed_accounts = [acct for acct in accountsList.split(',') if acct]

    # --- EWrapper callbacks: market data ----------------------------------

    def tickPrice(self, reqId, tickType, price, attrib):
        # IB delivers different tickType IDs depending on the data tier:
        #   LIVE  (entitlement / paid sub):  1=BID, 2=ASK, 4=LAST
        #   DELAYED (free, ~15min lag):     66=BID, 67=ASK, 68=LAST
        #   FROZEN/DELAYED-FROZEN: same IDs as their non-frozen counterparts.
        # The tier is selected by reqMarketDataType(...) before reqMktData. If we
        # only listened on 4 we would miss every delayed feed entirely (e.g. crypto
        # on a Sunday arrives as type 68 — ignored, so on_tick never fires and any
        # downstream model sits frozen).
        if price <= 0:
            return
        if tickType in (4, 68):          # LAST (live) or LAST (delayed)
            self.last_price = price
            # Guard: on_tick may be None when IBApp is used without a consumer
            # (historical-only pulls, REPL, account/position scripts). Calling
            # None(...) would raise TypeError on the reader thread and can
            # destabilise the EReader loop, so we skip rather than blow up.
            if self.on_tick:
                self._last_tick_source = f"LAST({tickType})"
                # Pass a timestamp so consumers can bar-aggregate. ts is optional
                # in the signature for callers that don't need it.
                self.on_tick(price, datetime.now())
        elif tickType in (1, 66):        # BID (live) or BID (delayed)
            self.bid = price
            # New bid — try to synthesize a mid if we also have an ask but LAST is
            # stale/missing (common for FX/crypto).
            self._maybe_emit_mid()
        elif tickType in (2, 67):        # ASK (live) or ASK (delayed)
            self.ask = price
            self._maybe_emit_mid()

    def _maybe_emit_mid(self):
        # FX (and frequently crypto on PAXOS) never sends LAST ticks — only
        # BID/ASK. Without this, on_tick would never fire and any downstream model
        # would freeze even though quotes are streaming. Synthesize a "last" from
        # the mid of the most recent bid/ask pair and route it through on_tick.
        # Equities (STK) prefer real LAST prints; if one has arrived, suppress mid
        # synth so on_tick is driven by genuine trades. FX/CRYPTO have no
        # meaningful LAST stream — bid/ask is the continuous signal there, so we
        # keep emitting mids regardless of any stale LAST cached for a price label.
        if self.last_price is not None and self.sectype not in ("CASH", "CRYPTO"):
            return
        if self.bid is None or self.ask is None or self.ask <= self.bid:
            return
        mid = 0.5 * (self.bid + self.ask)
        # Skip duplicate emits when neither side moved.
        if self._last_emitted_mid == mid:
            return
        self._last_emitted_mid = mid
        # Same on_tick None-guard as tickPrice: IBApp may have no consumer wired in.
        if self.on_tick:
            self._last_tick_source = "MID"
            self.on_tick(mid, datetime.now())

    # --- EWrapper callbacks: historical data ------------------------------

    def historicalData(self, reqId, bar):
        """Collect OHLCV bars from reqHistoricalData(), keyed by reqId.

        We use a dict keyed by reqId because one app instance may have several
        historical requests in flight at once, and we need to keep each
        symbol's bars separate until the outer helper function assembles the
        final DataFrames.
        """
        # first, use a self.lock guard to ensure that only one thread can 
        # execute this block at a time, which prevents race conditions 
        # when multiple historicalData callbacks arrive concurrently 
        # and try to update the same app.historical_data dict.
        with self.lock:
            self.historical_data.setdefault(reqId, []).append({
                'datetime': bar.date,
                'open': bar.open,
                'high': bar.high,
                'low': bar.low,
                'close': bar.close,
                'volume': bar.volume,
            })

    def historicalDataEnd(self, reqId, start, end):
        """Signal that all historical bars for this reqId have arrived."""
        event = self._hist_events.get(reqId)
        if event:
            event.set()

    # --- EWrapper callbacks: account summary ------------------------------

    def accountSummary(self, reqId, account, tag, value, currency):
        """Collect tag/value rows from reqAccountSummary()."""

        # as per the API docus, this could include things like:
        # NetLiquidation, TotalCashValue, AvailableFunds
        # as we have right now by default, but can also include things like:
        # EquityWithLoanValue

        # It is returned to us through the EWrapper class in a callback that 
        # takes the form of a dict with keys:
        # 'reqId', 'account', 'tag', 'value', and 'currency'.


        # ----i.e., from the API docs: 
        # def accountSummary(self, reqId: int, account: str, tag: str, value: str,currency: str):
        # print("AccountSummary. ReqId:", reqId, "Account:", account,"Tag: ", tag, "Value:", value, "Currency:", currency)

        row = {
            'reqId': reqId,
            'account': account,
            'tag': tag,
            'value': value,
            'currency': currency,
        }
        print("AccountSummary. ReqId:", reqId,
               "Account:", account,
               "Tag: ", tag,
               "Value:", value,
               "Currency:", currency)
        # self.lock is a reentrant lock that ensures thread-safe access 
        # to shared state like account_summary_rows and account_summary
        # so if we only execute the following logic after a with self.lock,
        # it means that even if multiple callbacks are trying to update 
        # the account summary at the same time, they won't step on each other's
        # updates and the internal state will remain consistent.
        with self.lock:
            self.account_summary_rows.append(row)
            self.account_summary_by_tag[(account, tag)] = row
            # Convenience: surface the single most-asked-for number (net
            # liquidation) as a flat attribute so UIs can read app.account_value
            # without re-scanning account_summary_by_tag. Best-effort float coerce.
            if tag == "NetLiquidation":
                try:
                    self.account_value = float(value)
                except (TypeError, ValueError):
                    pass

    def accountSummaryEnd(self, reqId):
        """Signal that all requested account-summary rows have arrived."""
        event = self._account_events.get(reqId)
        if event:
            print(f"AccountSummaryEnd. ReqId: {reqId}")
            event.set()

    # --- EWrapper callbacks: positions / portfolio ------------------------

    def position(self, account, contract_obj, position, avgCost):
        """Collect current positions from reqPositions()."""
        key = (account, contract_obj.conId or contract_obj.symbol)

        with self.lock:
            self.positions[key] = {
                'account': account,
                'symbol': contract_obj.symbol,
                'conId': contract_obj.conId,
                'secType': contract_obj.secType,
                'exchange': contract_obj.exchange,
                'currency': contract_obj.currency,
                'position': position,
                'avgCost': avgCost,
            }

    def positionEnd(self):
        """Signal that the current positions snapshot is complete."""
        self.positions_event.set()

    def updatePortfolio(
        self,
        contract_obj,
        position,
        marketPrice,
        marketValue,
        averageCost,
        unrealizedPNL,
        realizedPNL,
        accountName,
    ):
        """Collect per-contract portfolio values from reqAccountUpdates()."""
        key = (accountName, contract_obj.conId or contract_obj.symbol)

        with self.lock:
            self.portfolio[key] = {
                'account': accountName,
                'symbol': contract_obj.symbol,
                'conId': contract_obj.conId,
                'secType': contract_obj.secType,
                'exchange': contract_obj.exchange,
                'currency': contract_obj.currency,
                'position': position,
                'marketPrice': marketPrice,
                'marketValue': marketValue,
                'averageCost': averageCost,
                'unrealizedPnL': unrealizedPNL,
                'realizedPnL': realizedPNL,
                # Option identity (plan 10-08). An option row's `symbol` is its UNDERLYING's
                # ticker, so without these a SPY put is indistinguishable from SPY stock, and
                # its averageCost (per contract) cannot be put on a per-unit basis.
                'localSymbol': contract_obj.localSymbol,
                'lastTradeDateOrContractMonth': contract_obj.lastTradeDateOrContractMonth,
                'right': contract_obj.right,
                'strike': contract_obj.strike,
                'multiplier': contract_obj.multiplier,
            }

    def accountDownloadEnd(self, accountName):
        """Signal that reqAccountUpdates() has finished its initial snapshot."""
        self.account_updates_event.set()

    # --- EWrapper callbacks: orders / executions --------------------------

    def openOrder(self, orderId, contract_obj, order, orderState):
        """Collect open-order details from reqOpenOrders()."""
        with self.lock:
            self.open_orders[orderId] = {
                'orderId': orderId,
                'symbol': contract_obj.symbol,
                'conId': contract_obj.conId,
                'secType': contract_obj.secType,
                'exchange': contract_obj.exchange,
                'currency': contract_obj.currency,
                'action': order.action,
                'orderType': order.orderType,
                'totalQuantity': order.totalQuantity,
                'lmtPrice': getattr(order, 'lmtPrice', None),
                'auxPrice': getattr(order, 'auxPrice', None),
                'tif': order.tif,
                'status': getattr(orderState, 'status', None),
            }

    def openOrderEnd(self):
        """Signal that the open-order snapshot is complete."""
        self.open_orders_event.set()

    def orderStatus(
        self,
        orderId,
        status,
        filled,
        remaining,
        avgFillPrice,
        permId,
        parentId,
        lastFillPrice,
        clientId,
        whyHeld,
        mktCapPrice,
    ):
        """Keep the latest order status keyed by order ID."""
        with self.lock:
            status_row = self.order_status.setdefault(orderId, {})
            status_row.update({
                'orderId': orderId,
                'status': status,
                'filled': filled,
                'remaining': remaining,
                'avgFillPrice': avgFillPrice,
                'permId': permId,
                'parentId': parentId,
                'lastFillPrice': lastFillPrice,
                'clientId': clientId,
                'whyHeld': whyHeld,
                'mktCapPrice': mktCapPrice,
            })

            if orderId in self.open_orders:
                self.open_orders[orderId].update(status_row)
                if status in _TERMINAL_ORDER_STATES:
                    self.open_orders[orderId]['isTerminal'] = True

    def execDetails(self, reqId, contract_obj, execution):
        """Collect execution fills as they arrive."""
        with self.lock:
            self.executions.append({
                'reqId': reqId,
                # execId is the join key for commissionReport, which arrives separately.
                # Without it a fill can never be matched to what it cost.
                'execId': execution.execId,
                'symbol': contract_obj.symbol,
                'conId': contract_obj.conId,
                # secType/currency are needed to rebuild the Contract for any follow-up
                # request, and to know whether a multiplier applies to the price.
                'secType': contract_obj.secType,
                'currency': contract_obj.currency,
                # The listing's own name (an option's full description), plan 10-08.
                'localSymbol': contract_obj.localSymbol,
                'side': execution.side,
                'shares': execution.shares,
                'price': execution.price,
                # cumQty/avgPrice describe the PARENT order's progress at this fill, which
                # is how a partially-filled order is distinguished from a complete one.
                'cumQty': execution.cumQty,
                'avgPrice': execution.avgPrice,
                'time': execution.time,
                'orderId': execution.orderId,
                'permId': execution.permId,
            })

    def execDetailsEnd(self, reqId):
        """Signal that reqExecutions() has delivered every matching fill.

        Without this the caller has no completion signal and would have to guess at a
        sleep duration — the same pattern positionEnd / accountDownloadEnd already use.
        """
        self.executions_event.set()

    def commissionReport(self, commissionReport):
        """Collect per-execution commission/realised figures.

        IB sends this on a SEPARATE callback from execDetails and does not guarantee
        ordering between the two, so it is stored by execId and joined later rather than
        being attached to a fill in flight.

        Note `realizedPNL` here is IB's OWN average-cost calculation for the closing
        portion of the fill. We keep it for comparison but never treat it as authoritative:
        our realised P&L comes from Position.apply_fill, so the two can be reconciled
        against each other instead of one silently overwriting the other.
        """
        with self.lock:
            self.commissions[commissionReport.execId] = {
                'execId': commissionReport.execId,
                'commission': commissionReport.commission,
                'currency': commissionReport.currency,
                'realizedPNL': commissionReport.realizedPNL,
            }

    # --- EWrapper callbacks: PnL ------------------------------------------

    def pnl(self, reqId, dailyPnL, unrealizedPnL, realizedPnL):
        """Store account-level PnL snapshots from reqPnL()."""
        with self.lock:
            self.account_pnl[reqId] = {
                'reqId': reqId,
                'dailyPnL': dailyPnL,
                'unrealizedPnL': unrealizedPnL,
                'realizedPnL': realizedPnL,
            }

        event = self._pnl_events.get(reqId)
        if event:
            event.set()

    def pnlSingle(self, reqId, pos, dailyPnL, unrealizedPnL, realizedPnL, value):
        """Store contract-level PnL snapshots from reqPnLSingle()."""
        with self.lock:
            self.contract_pnl[reqId] = {
                'reqId': reqId,
                'position': pos,
                'dailyPnL': dailyPnL,
                'unrealizedPnL': unrealizedPnL,
                'realizedPnL': realizedPnL,
                'value': value,
            }

        event = self._pnl_events.get(reqId)
        if event:
            event.set()

    # --- EWrapper callbacks: option chains and contract details (12-02) ---

    def securityDefinitionOptionParameter(self, reqId, exchange, underlyingConId,
                                          tradingClass, multiplier, expirations, strikes):
        # ========================================================================
        # OPTION CHAIN ROW — one per (exchange, tradingClass) for the underlying.
        # Fired on the reader thread in answer to reqSecDefOptParams, once for
        # every exchange the options list on (SMART, CBOE, PHLX, ... for SPY), and
        # once per trading class where an underlying has several (SPX and SPXW).
        # The stream ends with securityDefinitionOptionParameterEnd.
        # ========================================================================

        # IB hands expirations and strikes as SETS, which are unordered; sort them
        # here so every consumer sees ascending expiries and strikes without having
        # to remember to. Expiries are 'YYYYMMDD' strings, so a string sort is a
        # date sort.
        row = {
            'exchange': exchange,
            'trading_class': tradingClass,
            'multiplier': multiplier,
            'expirations': sorted(expirations),
            'strikes': sorted(float(k) for k in strikes),
            'underlying_con_id': underlyingConId,
        }
        # Append under the lock: the caller thread reads this list as soon as the
        # End callback fires, and the reader thread is still writing until then.
        with self.lock:
            self.option_chains.setdefault(reqId, []).append(row)

    def securityDefinitionOptionParameterEnd(self, reqId):
        # Every exchange row has arrived: release the waiting get_option_chain.
        event = self._chain_events.get(reqId)
        if event:
            event.set()

    def contractDetails(self, reqId, contractDetails):
        # ========================================================================
        # CONTRACT DETAILS — one per listing that matches the requested Contract.
        # A fully specified option matches one listing; a partial one (no strike,
        # no class) can match hundreds. All are kept and resolve_contract judges
        # whether the answer is unambiguous. The stream ends with
        # contractDetailsEnd.
        # ========================================================================
        with self.lock:
            self.contract_details.setdefault(reqId, []).append(contractDetails)

    def contractDetailsEnd(self, reqId):
        # Every matching listing has arrived: release the waiting resolve_contract.
        event = self._details_events.get(reqId)
        if event:
            event.set()

    # --- EWrapper callbacks: option greeks (12-02) ------------------------

    def tickOptionComputation(self, reqId, tickType, tickAttrib, impliedVol, delta,
                              optPrice, pvDividend, gamma, vega, theta, undPrice):
        # ========================================================================
        # OPTION GREEKS — implied vol, greeks and the underlying price for one
        # option subscription. Fired on the reader thread while a reqMktData
        # subscription on an OPT/FOP contract is open, once per tick type:
        #   10 bid / 11 ask / 12 last computation, 13 IB's model computation
        #   80-83 the same four on the DELAYED tier (reqMarketDataType(3))
        # Mirrors tickPrice's live/delayed handling, so a delayed-only account
        # still populates the store instead of looking silent.
        #
        # Signature matches ibapi 10.47.1 (checked 2026-12-06). If IB widens it
        # again, as it did error()'s (see the errorTime trap there), this is the
        # method to revisit.
        #
        # Live greeks need market-data entitlements for BOTH the option and its
        # underlying (TWS API docs); without them nothing arrives here at all.
        # ========================================================================

        # Map the tick type to a label and a delayed flag. Unknown types are
        # ignored rather than stored under a number nobody will look up.
        label, delayed = _OPTION_COMPUTATION_TICKS.get(tickType, (None, False))
        if label is None:
            return

        # IB marks a field it could not compute with a sentinel (-1 / -2 or
        # Double.MAX_VALUE), not with None. Stored as a number, a sentinel
        # poisons every downstream sum or plot (a delta of -2 on a put, an IV of
        # 1.8e308), so each field is cleaned by its own valid range.
        row = {
            'impliedVol': _clean_greek(impliedVol, non_negative=True),
            'delta': _clean_greek(delta, bounds=(-1.0, 1.0)),
            'optPrice': _clean_greek(optPrice, non_negative=True),
            'pvDividend': _clean_greek(pvDividend, non_negative=True),
            'gamma': _clean_greek(gamma, non_negative=True),
            'vega': _clean_greek(vega, non_negative=True),
            # Theta is legitimately negative and can exceed -2 per day on an
            # index option, so only the exact -2 sentinel is treated as missing.
            'theta': _clean_greek(theta, sentinel=-2.0),
            'undPrice': _clean_greek(undPrice, non_negative=True),
            'delayed': delayed,
            'tickAttrib': tickAttrib,
            # Arrival time, so a consumer can tell a fresh model tick from a
            # stale one left over from before the market closed.
            'ts': time.time(),
        }
        # Write under the lock: the caller thread (a probe cell, the dashboard)
        # reads this dict while the reader thread keeps updating it.
        with self.lock:
            self.option_greeks.setdefault(reqId, {})[label] = row


# ═══════════════════════════════════════════════════════════════════════════
# Historical equity data
# ═══════════════════════════════════════════════════════════════════════════

def get_equity_data(
    symbols=None,
    host='127.0.0.1',
    port=7497,
    duration='1 Y',
    bar_size='1 day',
    end_date='',
    output_dir=None,
    skip_existing=False,
    client_id=123,
    app=None,
    output_format='dict',
    merged_filename='portfolio_prices.csv',
    contract_specs=None,
    what_to_show='TRADES',
):
    """Fetch historical OHLCV data for one or more symbols.

    Parameters
    ----------
    symbols : str or list[str]
        Ticker(s) to fetch.  Defaults to DEFAULT_SYMBOLS.
    duration : str
        How far back from *end_date* (e.g. '1 Y', '6 M', '30 D').
    bar_size : str
        Bar granularity (e.g. '1 day', '1 hour', '5 mins').
    end_date : str
        End date in 'YYYYMMDD HH:MM:SS' UTC format.  '' = now.
    output_dir : str or Path, optional
        Directory in which to persist output files.  If None, nothing is
        written to disk regardless of output_format.
    skip_existing : bool
        When True, skip any ticker whose CSV already exists in *output_dir*.
        Ignored when output_dir is None (nothing to check against).
    app : IBApp, optional
        Existing connected app instance.  If omitted, this function will create
        its own temporary IBApp connection and close it on exit.
    output_format : str
        Controls the return type and what is saved to output_dir:
          'dict'     (default) — return dict[str, DataFrame], one entry per
                     symbol; if output_dir given, write stock_data_{sym}.csv
                     for each symbol.
          'combined' — merge all symbol close series into one wide DataFrame
                     (columns: Date + one per symbol); if output_dir given,
                     write a single merged_filename CSV instead of per-symbol
                     files.
    merged_filename : str
        Filename for the combined CSV when output_format='combined'.
        Ignored for output_format='dict'.  Default: 'portfolio_prices.csv'.
    contract_specs : dict[str, dict], optional
        Per-symbol keyword overrides passed to contract() — e.g.
        {'5MVL': {'con_id': 123456, 'exchange': 'LSE', 'currency': 'GBP'}}.
        Symbols absent from the mapping keep contract()'s STK/SMART/USD
        defaults, so existing US-only callers are unaffected.  Build one
        straight from an account snapshot with contract_specs_from_portfolio().
    what_to_show : str
        Price basis for reqHistoricalData ('TRADES', 'MIDPOINT', 'BID', ...).
        Some non-US listings carry no trade-data entitlement and return nothing
        for 'TRADES' while 'MIDPOINT' works.  Deliberately NOT auto-retried:
        a silent basis switch would change what the numbers mean.

    Returns
    -------
    dict[str, DataFrame] when output_format='dict'
        Mapping of symbol -> OHLCV DataFrame (with a 'return' column).
    pd.DataFrame when output_format='combined'
        Columns: 'Date' + one close-price column per fetched symbol.
        Empty DataFrame if no data was returned.
    """
    # --- Normalise input ---------------------------------------------------
    if symbols is None:
        symbols = DEFAULT_SYMBOLS
    if isinstance(symbols, str):
        symbols = [symbols]  # accept a single ticker string

    # --- Resolve save directory only when output_dir was given --------------
    # When output_dir is None we never touch the filesystem — no mkdir, no CSV.
    save_dir = pathlib.Path(output_dir) if output_dir is not None else None
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)

    # --- Skip tickers that already have saved CSVs -------------------------
    # skip_existing only makes sense when we have a directory to check; skip
    # the whole block when output_dir is None to avoid a spurious scan.
    if skip_existing and save_dir is not None:
        needed = []
        for sym in symbols:
            prefixed = save_dir / f'stock_data_{sym}.csv'
            bare = save_dir / f'{sym}.csv'
            if prefixed.exists() or bare.exists():
                print(f"Skipping {sym}: CSV already exists in {save_dir}")
            else:
                needed.append(sym)
        symbols = needed

    # if we have no symbols left to fetch after the above skipping logic, we 
    # can return early with an empty result, since there's nothing to fetch from IBKR.
    if not symbols:
        print("All tickers already have saved data — nothing to fetch.")
        # Return the appropriate empty sentinel for the requested output type.
        return {} if output_format == 'dict' else pd.DataFrame()

    # --- Ensure we have an app / connection -------------------------------
    # The important architecture point is that the request workflow lives here,
    # outside IBApp.  We may either reuse a caller-supplied app instance or
    # create a temporary one for this standalone fetch.
    # Calling app.start(host=host, port=port, client_id=client_id) is
    # effectively saying "use the IBApp convenience method that, in turn,
    # calls connect_ib(app, host, port, client_id) for me."
    app, owns_app = _ensure_connected_app(app, host=host, port=port, client_id=client_id)

    try:
        # --- Set up the request window / bookkeeping -----------------------
        # Default to "now" in UTC if no end_date was supplied.
        end_time = end_date or time.strftime('%Y%m%d-%H:%M:%S', time.gmtime())

        # Map reqId -> symbol so we can label DataFrames after collection.
        id_to_symbol = {}
        events = {}

        # Normalise the per-symbol contract overrides once so the request loop
        # can do a plain .get() without a None check on every iteration.
        contract_specs = contract_specs or {}

        # --- Fire one request per symbol ----------------------------------
        # Each symbol gets its own reqId and completion Event.  IBKR will
        # respond asynchronously via historicalData() / historicalDataEnd().
        for i, sym in enumerate(symbols):
            req_id = app.next_req_id()
            id_to_symbol[req_id] = sym
            events[req_id] = threading.Event()

            with app.lock:
                app.historical_data[req_id] = []
                app._hist_events[req_id] = events[req_id]
                # Drop any stale failure recorded against a recycled reqId, so a
                # previous run's rejection cannot be misread as this one's.
                app.req_errors.pop(req_id, None)

            # Build a Contract object — IBKR's way of specifying an instrument.
            # contract_specs lets the caller pin the exact listing (conId /
            # exchange / currency) for symbols that are not US-SMART lines;
            # anything not listed keeps the STK/SMART/USD defaults.
            req_contract = contract(sym, **contract_specs.get(sym, {}))

            # Send the request.  The app's callback methods do the collection;
            # this outer function just coordinates the workflow and assembles
            # the final DataFrames.
            app.reqHistoricalData(
                reqId=req_id,
                contract=req_contract,
                endDateTime=end_time,      # end of the window
                durationStr=duration,      # how far back from endDateTime
                barSizeSetting=bar_size,   # bar granularity
                whatToShow=what_to_show,   # price basis (see the kwarg's docstring)
                useRTH=1,                  # 1 = regular trading hours only
                formatDate=1,              # 1 = human-readable dates
                keepUpToDate=0,            # 0 = one-shot, no streaming
                chartOptions=[],           # reserved by IBKR, pass empty
            )

            # Respect IBKR pacing: a small delay helps avoid throttling.
            if i < len(symbols) - 1:
                time.sleep(0.25)

        # --- Wait for all symbols to finish -------------------------------
        # We wait per request rather than using one global flag, which makes
        # the logic cleaner when several symbols are in flight at once.
        #
        # A failed symbol is a WARNING, not an abort.  One unresolvable ticker
        # used to raise TimeoutError out of this loop and throw away the bars of
        # every other symbol that had already arrived; that is the opposite of
        # useful when the pull covers a whole account.  Collect the failures, name
        # them at the end, and let the caller decide.
        timeout_per_symbol = 30
        failed = {}
        for req_id, event in events.items():
            sym = id_to_symbol[req_id]
            try:
                _wait_for(event, timeout_per_symbol, f'historical data for {sym}')
            except TimeoutError:
                # Nothing at all came back within the window — TWS is unhealthy,
                # throttling us, or the request silently vanished.
                failed[sym] = 'timed out'
                print(f"Skipped {sym}: timed out after {timeout_per_symbol}s.")
                continue

            # The event can be set by EITHER historicalDataEnd (success) or by
            # error() recording a terminal rejection.  req_errors is what tells
            # the two apart — without this check a refused symbol looks like a
            # symbol that legitimately has no bars.
            with app.lock:
                err = app.req_errors.get(req_id)
            if err:
                failed[sym] = f'{err[0]} {err[1]}'
                print(f"Skipped {sym}: IB error {err[0]} - {err[1]}")

        # --- Build one DataFrame per symbol -------------------------------
        results = {}
        for req_id, sym in id_to_symbol.items():
            with app.lock:
                # here, the variable bars is a list of dicts, where each dict
                #  represents a historical bar with keys like:
                #   'datetime', 'open', 'high', 'low', 'close', and 'volume'. 
                # This list was populated by the historicalData() callback as 
                # the data arrived from IBKR, and collected in the app.historical_data 
                # dict under the key of this req_id.
                bars = list(app.historical_data.get(req_id, []))

            if not bars:
                # Already-reported failures don't need a second, vaguer line —
                # "Skipped X: IB error 200" above says strictly more than this.
                if sym not in failed:
                    print(f"Warning: no data returned for {sym}")
                    failed[sym] = 'no bars returned'
                results[sym] = pd.DataFrame()
                # Still drop the pending event: the request is over either way,
                # and a leftover entry would let a recycled reqId be set by a
                # stale callback.  No cancelHistoricalData — TWS already ended
                # (or refused) this request, so cancelling it invents an error.
                with app.lock:
                    app._hist_events.pop(req_id, None)
                continue

            df = pd.DataFrame(bars)
            df['return'] = df['close'].pct_change()  # simple bar-on-bar return
            df = df.dropna(subset=['return'])        # drop first row (NaN)
            df = df['datetime,open,high,low,close,volume,return'.split(',')]

            # Persist per-symbol CSV only in 'dict' mode and only when a save
            # directory was supplied — 'combined' mode writes one merged file
            # later, and output_dir=None means the caller wants no disk output.
            if save_dir is not None and output_format == 'dict':
                df.to_csv(save_dir / f'stock_data_{sym}.csv', index=False)

            # Store the completed DataFrame in the results dict under the symbol key.
            # results is a dict[str, DataFrame] — the same structure as `frames` in
            # sandbox/ibkr_data.py, where `frames[symbol] = df` does the identical
            # thing.  The difference is that ibkr_data.py collects into `frames`
            # sequentially (one symbol at a time, resetting app.data between requests),
            # whereas here all requests were fired first and we are now assembling
            # results after all have returned, mapping back from req_id → sym via
            # id_to_symbol.
            results[sym] = df

            # Clean up this request's temporary state now that we are done.
            #
            # NO cancelHistoricalData HERE. We only reach this line because
            # historicalDataEnd already fired, i.e. the request is FINISHED —
            # and cancelling a finished request makes TWS answer
            # "No historical data query found for ticker id:N" through the error
            # callback. Harmless, but it prints an alarming-looking IB Error in the
            # middle of an order printout, which is the last place to be crying wolf.
            # (Cancel is only correct for a request still streaming, e.g. one opened
            # with keepUpToDate=1.)
            with app.lock:
                app._hist_events.pop(req_id, None)

        # --- Say plainly what we got ---------------------------------------
        # Partial data that looks complete is the dangerous outcome: a backcast
        # or a weight calc silently drops the missing names and still prints a
        # confident number.  One summary line makes the gap impossible to miss.
        fetched = len(symbols) - len(failed)
        print(f"Fetched {fetched}/{len(symbols)} symbols.")
        if failed:
            print("Missing: " + ", ".join(f"{s} ({why})" for s, why in failed.items()))

        # ── Combined output path ───────────────────────────────────────────
        # When output_format='combined' we merge all per-symbol close series
        # into one wide DataFrame (one date column + one price column per
        # symbol) — the same shape as portfolio_prices.csv.  This replicates
        # merge_closes_by_date() from sandbox/ibkr_data.py but operates on
        # the 'datetime' column that get_equity_data() produces (ibkr_data.py
        # uses 'date').
        if output_format == 'combined':
            merged = None
            for sym, df in results.items():
                if df.empty:
                    # Symbol returned no bars — skip so it doesn't corrupt merge.
                    continue
                # Keep only the timestamp and close columns; rename close → symbol
                # so the merged frame has one unambiguous column per ticker.
                piece = df[['datetime', 'close']].rename(columns={'close': sym})
                # Outer join so all dates are retained even when symbols have
                # different listing histories (new ETF will carry NaN earlier dates).
                merged = piece if merged is None else merged.merge(piece, on='datetime', how='outer')

            if merged is None:
                # Every symbol was empty — return an empty frame so callers can check .empty.
                return pd.DataFrame()

            # Sort chronologically; rename 'datetime' → 'Date' to match the
            # portfolio_prices.csv convention and PanelBuilder's expected index name.
            merged = (
                merged
                .sort_values('datetime')
                .rename(columns={'datetime': 'Date'})
                .reset_index(drop=True)
            )

            # convert the datetime column to datetime and sort by date
            merged['Date'] = pd.to_datetime(merged['Date'])
            merged = merged.sort_values('Date').reset_index(drop=True)

            # Persist the merged CSV only when a directory was provided.
            if save_dir is not None:
                out_path = save_dir / merged_filename
                merged.to_csv(out_path, index=False)
                print(f"Wrote merged price panel ({len(merged)} rows, {len(merged.columns)} cols) -> {out_path}")

            return merged

        return results

    finally:
        if owns_app:
            app.close()



def get_historical_bars(
    app,
    contract_obj,
    duration,
    bar_size,
    what_to_show='TRADES',
    use_rth=1,
    end='',
    timeout=20,
):
    """Fetch historical OHLCV bars for ONE contract as a list of dicts.

    This is the intraday-friendly sibling of get_equity_data(): it uses the same
    per-reqId Event handshake, but it neither writes a CSV nor builds a DataFrame,
    so a live UI can pull a short calibration window and feed the bars straight
    into a model.

    Requires an already-connected app (the caller owns the connection lifecycle).
    Returns list[dict] with keys datetime/open/high/low/close/volume, oldest first
    (the same shape historicalData() stores).
    """
    # Allocate a unique reqId from the shared counter so this pull cannot collide
    # with a market-data subscription or any other in-flight request.
    req_id = app.next_req_id()
    event = threading.Event()
    with app.lock:
        app.historical_data[req_id] = []
        app._hist_events[req_id] = event

    # Default endDateTime to "now" (UTC) when not supplied.
    end_time = end or time.strftime('%Y%m%d-%H:%M:%S', time.gmtime())
    # IBKR's dividend-adjusted closes always run to the latest bar, and a request that names an end
    # date is refused (error 321), so for them the field stays empty (2026-12-26).
    if what_to_show == 'ADJUSTED_LAST':
        end_time = ''
    try:
        # Fire the async request. historicalData() collects bars into
        # app.historical_data[req_id]; historicalDataEnd() sets our event.
        #   what_to_show: TRADES for equities; MIDPOINT/BID_ASK for FX/crypto
        #     (which have no "trade" prints, so TRADES would return no bars).
        #   use_rth: 1 = regular trading hours only; 0 = include 24h / extended
        #     sessions (needed for crypto, FX, futures out of hours).
        app.reqHistoricalData(
            reqId=req_id,
            contract=contract_obj,
            endDateTime=end_time,
            durationStr=duration,
            barSizeSetting=bar_size,
            whatToShow=what_to_show,
            useRTH=use_rth,
            formatDate=1,
            keepUpToDate=0,            # one-shot, not a streaming subscription
            chartOptions=[],
        )
        # Block until historicalDataEnd fires (or we time out) — see _wait_for.
        _wait_for(event, timeout, 'historical bars')
        with app.lock:
            # list(...) copies before the finally clause clears the store.
            return list(app.historical_data.get(req_id, []))
    finally:
        # Clean up this request's transient state whether or not it succeeded, so
        # a later reuse of the same reqId can't see stale bars.
        try:
            app.cancelHistoricalData(req_id)
        except Exception:
            pass
        with app.lock:
            app._hist_events.pop(req_id, None)
            app.historical_data.pop(req_id, None)


# ═══════════════════════════════════════════════════════════════════════════
# Account summary
# ═══════════════════════════════════════════════════════════════════════════

# note that the below are self defined methods that adust for IBKR's infrastructure:
# They first make a request through an instance, app, of the IBApp
# (e.g. through app.reqAllOpenOrders() [just like EClient.reqAllOpenOrders()],
# and then wait for the relevant callback to .set() a per-request threading.Event
# (stored in app._hist_events / _account_events / _pnl_events keyed by reqId, or
# one of the shared events like app.positions_event), at which point the data the
# callbacks deposited (app.historical_data, app.account_summary_rows, etc.) is
# read back and assembled into the return value.


def get_account_data(
    app=None,
    tags=DEFAULT_TAGS,
    group='All',
    host='127.0.0.1',
    port=7497,
    client_id=124
):
    """Fetch account summary for *tags* and return a DataFrame.

    Parameters
    ----------
    tags : str
        A **comma-separated string** of account tag names (NOT a list).
        The IBKR API explicitly requires ``tags: str``.
    group : str
        Account group.  'All' returns data for every linked account.
    app : IBApp, optional
        Existing connected app instance.  If omitted, this function creates a
        temporary app, runs the request, and closes it before returning.
    """
    # Create or reuse a connected app.  Using a separate client_id from the
    # historical-data default remains useful when the caller wants concurrent
    # sessions.
    app, owns_app = _ensure_connected_app(app, host=host, port=port, client_id=client_id)

    try:
        # --- Prepare this request's state ---------------------------------
        # Each account-summary request gets its own reqId and completion Event
        # so multiple summaries can be coordinated cleanly if needed later.
        req_id = app.next_req_id()
        event = threading.Event()

        # the below syntax is effectively saying "store this event in the app's
        #  _account_events dict, keyed by req_id, so that when the accountSummaryEnd
        #  callback is received with this req_id, it can look up the corresponding
        #  event and set it to signal completion of this request."
        with app.lock:
            app._account_events[req_id] = event

        # --- Send the request ---------------------------------------------
        # IBKR will stream one callback per tag, followed by accountSummaryEnd().
        print("Requesting account summary with reqId:", req_id)
        # finally calls the fundamental reqAccountSummary() method from the EClient class, 
        # which sends the request to TWS/Gateway, and then we wait for the callbacks to arrive
        #  and update our app's state accordingly.
        app.reqAccountSummary(
            reqId=req_id,
            groupName=group,
            tags=tags,
        )
        print("Account summary request sent. Waiting for response...")

        # --- Wait for completion ------------------------------------------
        _wait_for(event, 30, 'account summary')
        print("Account summary response received.")

        # --- Build the DataFrame ------------------------------------------
        #
        with app.lock:
            rows = [row for row in app.account_summary_rows if row['reqId'] == req_id]

        df = pd.DataFrame(rows)
        df = _coerce_account_values(df)
        return df

    finally:
        # Cancel / clear request-specific state even if the request fails.
        try:
            app.cancelAccountSummary(req_id)
        except Exception:
            pass

        with app.lock:
            app._account_events.pop(req_id, None)

        if owns_app:
            app.close()


def get_exchange_rates(app, group='All'):
    """FX rates from every currency the account holds into its BASE currency.

    ═══════════════════════════════════════════════════════════════════════════
    WHY THIS IS NEEDED — updatePortfolio DOES NOT CONVERT.
    `marketPrice`, `marketValue`, `averageCost` and `unrealizedPnL` on a portfolio
    row are all in the POSITION'S OWN currency. Only NetLiquidation from the
    account summary is in the base currency. So a book holding EUR, GBP and USD
    lines cannot have its weights computed by dividing position values by NetLiq
    — that silently adds euros to pounds. Every non-base position must be
    converted first, and this is where the rate comes from.

    The rate is IBKR'S OWN, taken from the account ledger, so the converted
    values agree with the NetLiquidation they will be divided by. An FX rate
    pulled from a market-data request would be a second opinion on a number the
    broker has already decided.
    ═══════════════════════════════════════════════════════════════════════════

    Implementation note: `$LEDGER:ALL` is a special account-summary "tag" that
    makes TWS return one block per currency instead of one row per tag, including
    an `ExchangeRate` row per currency. The base currency itself appears under
    the pseudo-currency `BASE` with a rate of 1.

    Returns
    -------
    dict[str, float] — currency code -> multiplier into the base currency, so
    ``value_in_base = value_in_ccy * rates[ccy]``. Empty if TWS returned no
    ledger (callers must treat that as "cannot convert", never as "rate 1").
    """
    # Reuses the ordinary account-summary path — same reqId handshake, same
    # accountSummary callbacks — with the ledger pseudo-tag instead of a tag list.
    ledger = get_account_data(app=app, tags='$LEDGER:ALL', group=group)
    if ledger is None or len(ledger) == 0 or 'tag' not in ledger.columns:
        return {}

    rates = {}
    for _, row in ledger.iterrows():
        if str(row.get('tag')) != 'ExchangeRate':
            continue
        ccy = str(row.get('currency') or '').upper()
        try:
            rate = float(row.get('value'))
        except (TypeError, ValueError):
            continue
        if ccy and math.isfinite(rate) and rate > 0:
            rates[ccy] = rate
    return rates


def get_positions_data(app, timeout=15):
    """Fetch current positions using an existing connected IBApp."""
    # --- Reset the destination store --------------------------------------
    # reqPositions() returns a fresh snapshot, so we clear the previous one.
    app.positions_event.clear()
    with app.lock:
        app.positions = {}

    # --- Fire the request / wait for callbacks ----------------------------
    app.reqPositions()
    _wait_for(app.positions_event, timeout, 'positions')
    # if the callback event has occurred or not, we still want to cancel the positions
    #  subscription to avoid any future updates from coming in and overwriting our data,
    #  since we only want a snapshot of the current positions at the time of the request,
    #  and not a live stream of updates.
    app.cancelPositions()

    # note that with the built-in methods in the EWrapper class,
    # the responses to our request will 'automatically' change the state of our app instance, app, 
    # by invoking the relevant callback methods (e.g. position() and positionEnd()) that we have defined
    #  in our IBApp class, which will in turn update the relevant variables stored inapp.positions and
    #  app.positions_event respectively.

    # --- Convert the collected rows to a DataFrame ------------------------
    with app.lock:
        return pd.DataFrame(list(app.positions.values()))


def get_account_updates(app, account = "DUP102412", timeout=15):
    """Fetch portfolio rows for one account via reqAccountUpdates()."""
    # --- Reset the destination store --------------------------------------
    # updatePortfolio() callbacks will repopulate app.portfolio until
    # accountDownloadEnd() signals the initial snapshot is complete.
    app.account_updates_event.clear()
    with app.lock:
        app.portfolio = {}

    # --- Subscribe long enough to receive the initial snapshot ------------
    app.reqAccountUpdates(True, account)
    _wait_for(app.account_updates_event, timeout, f'account updates for {account}')
    app.reqAccountUpdates(False, account)

    # --- Build the result DataFrame ---------------------------------------
    with app.lock:
        return pd.DataFrame(list(app.portfolio.values()))


def submit_rebalance_orders(
    order_app,
    target_positions_df,
    *,
    symbol_col='symbol',
    currency_col='currency',
    units_col='units_diff',
    dry_run=True,
    contract_specs=None,
    good_after=None,
):
    """Submit a batch of market orders implied by a rebalance table.

    ``good_after`` (plan 10-08): None (send active now, as before), one goodAfterTime string
    for every order, or a callable ``good_after(symbol, spec) -> str | None`` so each order
    can wait for its OWN market's open (London ETFs and US options open at different times).

    Lives here, in the library, rather than in a runnable script. It was originally defined
    in ``orders/rebalance_port.py`` (now ``rebalance_port_basic.py``) — but that file is a
    CELL SCRIPT with module-level side effects: importing it opens an IBKR connection and
    executes its bottom cells, which include a live ``dry_run=False`` rebalance and a stray
    market order. Any pipeline that imported the function from there would have transmitted
    those orders as an import side effect, before a single one of its own safety checks ran.
    That is precisely the failure the repo rule about import-clean library code exists to
    prevent, and it is why this function now has a home that can be imported safely.

    How order IDs are handled
    -------------------------
    You do NOT need to manually increment order IDs.

    Each call to `order_app.submit_market_order(...)` funnels into
    `OrderApp.place_order(...)`, which calls `ib_app.reserve_order_id()`.
    That method returns the next available orderId (from the last `nextValidId`
    callback) and increments it under a lock.

    Parameters
    ----------
    order_app : OrderApp
        An instance of `portutils.ingestion.ibkr_requests.OrderApp` that wraps
        a connected `IBApp`. This is the object that actually sends orders via
        `order_app.submit_market_order(...)`.
    target_positions_df : pd.DataFrame
        The rebalance table (typically the output of `calculate_target_positions`).
        Must contain at least:
        - a symbol column (default `symbol`)
        - a currency column (default `currency`, optional)
        - a units delta column (default `units_diff`), where:
            * positive = BUY that many units
            * negative = SELL that many units
            * zero     = no trade
    symbol_col : str
        Column name in `target_positions_df` containing the ticker/symbol.
    currency_col : str
        Column name in `target_positions_df` containing the currency. If
        missing/NaN for a row, we default to 'USD'.
    units_col : str
        Column name in `target_positions_df` containing the unit difference
        (signed). This is typically computed as value_diff / marketPrice.
    dry_run : bool
        When True, prints the intended orders but does not send them.
        This is a safety switch while iterating on the rebalance logic.
    contract_specs : dict[str, dict] | None
        Per-symbol contract overrides, same shape as ``get_equity_data`` takes:
        ``{'BARC': {'con_id': 123456, 'exchange': 'LSE', 'currency': 'GBP'}}``.
        Build one from an account snapshot with ``contract_specs_from_portfolio``.

        WHY THIS EXISTS. Without it every order is a bare symbol on STK/SMART/USD,
        because that is what ``submit_market_order`` defaults to. For a US ETF that
        is correct; for a London line it is a different instrument in a different
        currency, or an outright rejection. A symbol absent from the mapping keeps
        the old behaviour (defaults, with ``currency_col`` applied), so existing
        callers are unaffected.
    """
    # Initialize a list to keep track of submitted orders for logging
    submitted = []
    # Normalise once so the row loop can .get() without a None check each time.
    contract_specs = contract_specs or {}

    # Iterate row-by-row so the action and quantity can be derived from the
    # signed `units_diff`. This keeps the logic explicit and debuggable.
    # an itterows object is two values, the index and the row, we can ignore
    # the index with _ and just use the row
    for _, row in target_positions_df.iterrows():
        symbol = row.get(symbol_col)
        currency = row.get(currency_col, 'USD')
        units = row.get(units_col)

        # Guard against missing/NaN rows.
        # - If the rebalance logic produced NaNs (e.g., missing marketPrice)
        #   then we simply skip those lines here rather than submitting
        #   incorrect orders.
        if pd.isna(symbol) or pd.isna(units):
            continue

        # `units_diff` often comes out as numpy scalars (e.g., np.float64) or
        # as a float because of division/rounding earlier. We normalize to an
        # int so order quantities are valid.
        units_int = int(units)
        if units_int == 0:
            # Nothing to do for this symbol.
            continue

        # Convert the signed delta into (action, quantity).
        # - Positive means we need to increase the position => BUY
        # - Negative means we need to reduce the position   => SELL
        action = 'BUY' if units_int > 0 else 'SELL'
        quantity = abs(units_int)

        # Resolve the contract for this leg. The spec wins over currency_col where both
        # speak about currency: the spec came from the broker's own record of the position,
        # the column is whatever the caller's table happened to carry.
        spec = dict(contract_specs.get(symbol, {}))
        spec.setdefault('currency', currency if not pd.isna(currency) else 'USD')
        # A one-line human description of what is actually being sent. This string is the
        # whole point of the dry run: the old version printed only symbol + currency, which
        # is exactly the pair that looked right while the contract underneath was wrong.
        detail = (f"{spec.get('sec_type', 'STK')} {spec.get('exchange', 'SMART')} "
                  f"{spec['currency']}"
                  + (f" conId={spec['con_id']}" if spec.get('con_id') else " conId=- (by symbol)"))

        if dry_run:
            # Print exactly what would be sent. Keeping this as a single line
            # makes it easy to scan the proposed rebalance in the console.
            print(f"DRY RUN: {action} {quantity} {symbol} [{detail}]")
            submitted.append({'symbol': symbol, 'currency': spec['currency'],
                              'exchange': spec.get('exchange', 'SMART'),
                              'con_id': spec.get('con_id'), 'action': action,
                              'quantity': quantity, 'orderId': None})
            continue

        # This call reserves and increments `orderId` internally.
        # Internally:
        # - submit_market_order() creates a contract object with the specifications of the asset we are buying/selling
        # e.g. symbol, currency, exchange, etc., and then calls place_order() with that contract object
        # - in turn, it calls market_order to OrderApp.place_order() which creates the specifications of that order,
        # under ibkr's 'order' object class, importantly specifying buy, market and of what quantity,
        # - in tuurn, it calls ou own OrderApp's place_order() method with the contract object and order object
        # - in turn, the place_order() method calls calls ib_app.reserve_order_id()ci
        # - in turn, reserve_order_id() returns the next valid orderId and increments it so that
        # - the next time we send an order and do the same thing, we have a valid id to use
        # - in turn, once it has the valid id, it calls the IBAPi's built-in app.placeOrder() method,
        # (or rather, Eclient.placeOrder(), since our app object will be an instance of ECLient)
        # which sends the order to IBKR with the contract, order specifications and orderId.
        # through the TWS gateway
        # this naturally returns an order_id that ibkr assigns to the order,
        # This means you can submit multiple orders in a loop without manually
        # managing order IDs.
        # **spec carries currency and, where known, con_id / exchange / sec_type — so the
        # order names the same contract the dry run printed, not a re-resolution of the bare
        # ticker. The keys match submit_market_order's parameter names exactly.
        # Each order's activation time: per symbol when a callable is given (plan 10-08).
        when = good_after(symbol, spec) if callable(good_after) else good_after
        order_id = order_app.submit_market_order(symbol, action, quantity, good_after=when,
                                                 **spec)

        # confirms that the order was submitted with the given specifications and the order ID that
        #  IBKR assigned to it. This is useful for tracking and debugging.
        print(f"Submitted: orderId={order_id} {action} {quantity} {symbol} [{detail}]")

        # we append this to a self-created list of submitted orders, which we can then convert to a
        # dataframe at the end. This is useful for tracking what we intended to submit, especially
        #  in dry run mode where we don't have actual order IDs from IBKR.
        submitted.append({'symbol': symbol, 'currency': spec['currency'],
                          'exchange': spec.get('exchange', 'SMART'),
                          'con_id': spec.get('con_id'), 'action': action,
                          'quantity': quantity, 'orderId': order_id})

    return pd.DataFrame(submitted)


def wait_for_order_ack(app, order_ids, timeout=15, settle=1.0, poll=0.25):
    """Block until TWS has acknowledged each submitted order — or report that it did not.

    ═══════════════════════════════════════════════════════════════════════════
    WHY THIS EXISTS — "Submitted" WAS NEVER EVIDENCE OF ANYTHING.
    ``EClient.placeOrder`` writes a message to the socket and returns. It does not
    wait, it does not confirm, and it does not raise when TWS ignores the order.
    Acceptance arrives LATER, asynchronously, through the ``openOrder`` and
    ``orderStatus`` callbacks on the reader thread.

    A caller that submits and then disconnects therefore destroys its own evidence:
    ``EClient.disconnect()`` closes the socket and stops the reader, so anything
    still buffered is discarded and any callback in flight is never read. That is
    exactly how seven orders were "Submitted" to an empty TWS Orders panel — the
    print statements only proved the calls had not raised.

    This function closes that gap. It reads the state the callbacks were already
    filling in (``app.order_status``, ``app.open_orders``) and, critically, marks
    every id TWS never mentioned as ``acknowledged=False`` so an unreceived order
    is REPORTED rather than assumed successful.
    ═══════════════════════════════════════════════════════════════════════════

    Parameters
    ----------
    app : IBApp
        The connected app the orders were placed through.
    order_ids : iterable[int]
        Order ids returned by ``place_order`` / ``submit_rebalance_orders``.
    timeout : float
        Seconds to wait for the last outstanding acknowledgement.
    settle : float
        Initial pause before the first check. The reader thread needs a scheduling
        slot to process what was just written; polling instantly would report a
        false negative on a perfectly healthy submission.
    poll : float
        Interval between checks.

    Returns
    -------
    pd.DataFrame
        One row per order id: orderId, status, filled, remaining, avgFillPrice,
        whyHeld, error, acknowledged. Never raises on a missing acknowledgement —
        the caller is expected to report it, which is the entire point.

        Plus the VERDICT columns, which answer the question a trader actually has
        ("did it work, and if not why?") rather than the weaker one this function
        started out answering ("did TWS mention it?"):
          verdict    FILLED / WORKING / PENDING_OPEN / HELD / REJECTED / NO_ANSWER
          reason     the message that drove the verdict, in full
          n_errors   how many terminal messages this order drew
          n_notices  how many advisory messages this order drew

        And one column PER MESSAGE — error_1 … error_N, notice_1 … notice_N —
        widened from the append-only logs. The column count is set by the busiest
        order; a run in which nothing drew a message of a kind gains no columns of
        that kind at all. See _message_columns.
    """
    ids = [int(i) for i in order_ids if i is not None and not pd.isna(i)]
    if not ids:
        return pd.DataFrame()

    # Give the reader thread a moment before the first look.
    time.sleep(settle)

    deadline = time.time() + timeout
    # ════════════════════════════════════════════════════════════════════════
    # WHY THE LOOP DOES NOT STOP AT "EVERY ID SEEN".
    # It used to. An order is normally mentioned within a second (PreSubmitted
    # from orderStatus), so the loop exited at ~1s — and a rejection arriving at
    # 1.4s was absent from the returned frame even though it had landed in the
    # logs a moment later. The 15s timeout was a ceiling that was never reached.
    #
    # The exit condition is now "every id seen AND nothing new has arrived for
    # two consecutive polls". TWS sends an order's messages in a burst, so a
    # short quiet period is good evidence the burst is over. Typical return is
    # ~1.5-2s; the timeout still caps the worst case.
    #
    # Note this is EVIDENCE, not a guarantee: IB never signals "that is all the
    # messages for order 15", and reqOpenOrders does not replay error() messages.
    # Anything arriving later is still recorded, and re-running this function
    # picks it up — which is why the logs are append-only.
    # ════════════════════════════════════════════════════════════════════════
    quiet_polls = 0          # consecutive polls in which no new message arrived
    last_total = -1          # message count at the previous poll; -1 forces a first compare
    while True:
        with app.lock:
            # for each of the order ids we submitted, check if it has been seen in any of the relevant
            #  dictionaries that track the state of orders in the IBApp instance.
            # order_status: tracks the status of orders (e.g., filled, cancelled, etc.)
            # open_orders: tracks orders that are currently open and not yet filled or cancelled
            # req_errors: tracks any errors that occurred during order submission or processing
            # req_notices: tracks any notices or warnings related to the orders
            seen = {i for i in ids
                    if i in app.order_status or i in app.open_orders
                    or i in app.req_errors or i in app.req_notices}
            # Total messages logged against OUR ids only — a message about some
            # unrelated request must not keep this loop awake.
            messages = getattr(app, 'req_messages', {})
            total = sum(len(messages.get(i, ())) for i in ids)
        # A rising count means TWS is still talking; reset the quiet counter.
        quiet_polls = quiet_polls + 1 if total == last_total else 0
        last_total = total
        if (len(seen) == len(ids) and quiet_polls >= 2) or time.time() >= deadline:
            break
        # wait another small increment of time before an additional check
        time.sleep(poll)

    rows = []
    with app.lock:
        for order_id in ids:
            status = dict(app.order_status.get(order_id, {}))
            openo = dict(app.open_orders.get(order_id, {}))
            # IB delivers an order REJECTION through error(), with the ORDER ID in the
            # reqId slot — so req_errors is where a refusal shows up, not order_status.
            #
            # CAVEAT: order ids and request ids are separate counters that share one
            # numeric space and DO collide (a single run has held historical reqIds 2-4
            # alongside orderIds 1-7). Reading req_errors here is safe because we only
            # ask about ids we just submitted, in a window where no other request is in
            # flight. Never use it in the other direction to conclude a data request failed.
            err = app.req_errors.get(order_id)
            # A non-terminal message is still proof TWS saw the order. 10311 in
            # particular means "accepted, but held for manual confirmation" — an order
            # sitting in the Pending panel with a Transmit button, which is neither
            # working nor lost and must not be reported as either.
            notice = app.req_notices.get(order_id)

            # BELT AND BRACES: an order TWS reports as live was not rejected, whatever
            # message came with it. Code lists go stale — IB adds warnings faster than
            # anyone updates a constant — but the order's own status is authoritative
            # and needs no maintenance. If the two disagree, believe the status and
            # demote the message to a notice.
            live_status = str(status.get('status') or openo.get('status') or '')
            if err and live_status in _LIVE_ORDER_STATES:
                notice = notice or err
                err = None

            # The COMPLETE message sets, from the append-only logs. err/notice above
            # are the last of each kind and drive the existing columns; these are
            # everything, because an order that drew a warning AND a refusal has a
            # story that neither message tells on its own.
            all_errors = list(getattr(app, 'req_error_log', {}).get(order_id, ()))
            all_notices = list(getattr(app, 'req_notice_log', {}).get(order_id, ()))

            verdict, reason = _order_verdict(status, openo, err, notice, all_notices)

            rows.append({
                'orderId': order_id,
                'symbol': openo.get('symbol'),
                'action': openo.get('action'),
                'quantity': openo.get('totalQuantity'),
                # The one-word answer, and the message behind it. Everything below
                # this pair is the evidence it was derived from.
                'verdict': verdict,
                'reason': reason,
                'status': status.get('status') or openo.get('status'),
                'filled': status.get('filled'),
                'remaining': status.get('remaining'),
                'avgFillPrice': status.get('avgFillPrice'),
                'whyHeld': status.get('whyHeld'),
                'error': f"{err[0]} {err[1]}" if err else None,
                'notice': f"{notice[0]} {notice[1]}" if notice else None,
                # Counts, so "did this order draw anything?" is one comparison. The
                # messages themselves arrive as error_1..error_N / notice_1..notice_N
                # columns, appended after this loop — see _message_columns.
                'n_errors': len(all_errors),
                'n_notices': len(all_notices),
                # The column that matters. False = TWS never said a word about this
                # order, so assume it did not arrive. A notice counts: it is TWS
                # talking about this order id, which silence is not.
                'acknowledged': bool(status or openo or err or notice),
            })

    ack = pd.DataFrame(rows)
    # One column per message, rather than one cell holding all of them. A blob had to
    # be parsed back apart to answer "what was the SECOND error?", which is a question
    # the logs can answer directly.
    with app.lock:
        widened = [
            ack,
            _message_columns(getattr(app, 'req_error_log', {}), ids, 'error'),
            _message_columns(getattr(app, 'req_notice_log', {}), ids, 'notice'),
        ]
    # concat on axis=1 glues columns side by side; every frame here was built from the
    # same `ids` in the same order, so positional alignment is exact.
    return pd.concat([f for f in widened if not f.empty], axis=1)


def _message_columns(log, ids, prefix):
    """Widen a per-order message log into prefix_1 … prefix_N columns.

    # ========================================================================
    # WHY THIS IS THE WHOLE IMPLEMENTATION.
    # req_error_log / req_notice_log already hold, per order id, a LIST of
    # (code, text) — which is exactly one row of the wide frame. Handing pandas
    # those lists, padded with None to one length, is all it takes, so there is no
    # explode (that reshapes rows, not columns) and no json_normalize (that is
    # for nested dicts, and these are flat tuples).
    #
    # WHY THE TWO SPLIT LOGS AND NOT req_messages. The wide layout needs, per
    # order, a list of errors and a list of notices — the partition the two logs
    # already are. req_messages interleaves both kinds, so it would have to be
    # filtered by 'kind' to rebuild these same two lists, and its one distinctive
    # feature (arrival order ACROSS kinds) is meaningless once each kind has its
    # own columns. Do not "simplify" this to read the single log.
    #
    # Returns an EMPTY frame when no order drew a message of this kind, so a
    # clean run gains no columns at all rather than a column of None.
    #
    # Pure: dict in, DataFrame out. The caller holds the lock.
    # ========================================================================
    """
    cells = [[f"{code} {text}" for code, text in log.get(i, ())] for i in ids]
    if not any(cells):
        return pd.DataFrame(index=range(len(ids)))
    # Pad the short rows ourselves. pandas 2 filled them with None, pandas 3 fills with NaN, and
    # NaN is truthy, so "is there a second error?" would answer yes on an order that had one.
    width = max(len(row) for row in cells)
    wide = pd.DataFrame([row + [None] * (width - len(row)) for row in cells], dtype=object)
    # Columns come back as 0..N-1; name them 1-based, since "error_1" reads as the
    # first error and "error_0" reads as a mistake.
    wide.columns = [f"{prefix}_{n + 1}" for n in range(wide.shape[1])]
    return wide


# Text IB uses in its 399 "Order Message" when an order is accepted but parked until
# the venue opens ("Warning: Your order will not be placed at the exchange until
# 2026-07-31 09:00:00 MET."). Matched on the phrase rather than the code because 399
# covers every kind of order message, only some of which mean "queued for the open".
_PENDING_OPEN_MARKER = 'will not be placed at the exchange until'


def _order_verdict(status, openo, err, notice, all_notices):
    """Reduce one order's collected state to (verdict, reason).

    # ========================================================================
    # WHY A VERDICT EXISTS AT ALL.
    # The frame already carried status, error and notice, and reading it still
    # required knowing that 201 means refused, that 399 usually does not, and
    # that a live status outranks both. One armed run produced a 201 KID refusal
    # and five 399 "queued until 09:00" warnings side by side; they look alike in
    # a dump and mean opposite things. This turns that reading into a column.
    #
    # ORDER OF EVIDENCE: status first, messages second. IB adds warning codes
    # faster than anyone updates a constant, but an order's own status is
    # authoritative and needs no maintenance — the same reasoning as the
    # belt-and-braces demotion in wait_for_order_ack above.
    #
    # Pure: takes dicts, returns a tuple. No app, no lock, no I/O.
    # ========================================================================
    """
    state = str(status.get('status') or openo.get('status') or '')

    # Nothing at all. Not "fine" — this is the empty-TWS-panel failure the whole
    # harness was written for, so it gets its own verdict rather than a blank.
    if not state and not err and not notice:
        return 'NO_ANSWER', None

    # A terminal error with no live status is a refusal: the KID rejection, a
    # margin refusal, an unknown contract. The reason is the message verbatim —
    # truncating it would drop precisely the part that says what to fix.
    # note that _LIVE_ORDER_STATES is a set of order states that are considered
    #  "live" or "active" in the IBKR system. For reference, these are:
    # {'PreSubmitted', 'PendingSubmit', 'Submitted', 'ApiCancelled', 
    # 'Cancelled', 'Filled', 'Inactive'}
    if err and state not in _LIVE_ORDER_STATES:
        return 'REJECTED', f"{err[0]} {err[1]}"

    if state == 'Filled':
        return 'FILLED', None

    if state in _LIVE_ORDER_STATES:
        # Accepted but parked until the venue opens. Checked BEFORE whyHeld
        # because such an order is perfectly healthy and must never be reported
        # as a problem — five of them were, once.
        for code, text in all_notices:
            # we check if the notice text contains the _PENDING_OPEN_MARKER string,
            # for reference, this string is defined as 'will not be placed at the
            #  exchange until', 
            if _PENDING_OPEN_MARKER in str(text):
                return 'PENDING_OPEN', f"{code} {text}"
        # Held by TWS and waiting on a human: whyHeld set, or the 10311
        # direct-routing warning that puts a Transmit button on the order.
        why = str(status.get('whyHeld') or '')
        if why:
            return 'HELD', why
        for code, text in all_notices:
            if code == 10311:
                return 'HELD', f"{code} {text}"
        return 'WORKING', None

    # A terminal non-live state that is not a rejection: Cancelled, ApiCancelled,
    # or an Inactive with no error recorded. Report the state itself rather than
    # inventing a category for it.
    return state.upper(), f"{notice[0]} {notice[1]}" if notice else None


def _cancel_kwargs(func):
    """Build the trailing argument ibapi's cancel calls expect on THIS build.

    ibapi changed these signatures: 10.47 takes an ``OrderCancel`` object
    (``cancelOrder(orderId, orderCancel)`` / ``reqGlobalCancel(orderCancel)``),
    older builds took a bare id, or an id plus a ``manualOrderCancelTime`` string.
    Chosen by inspecting the actual signature rather than comparing a version
    string — the version is a proxy for the thing we can just look at directly,
    and a proxy is what breaks on the next release.
    """
    import inspect
    try:
        params = list(inspect.signature(func).parameters.values())
    except (TypeError, ValueError):
        return []
    # Drop `self` when present (unbound) — bound methods already exclude it.
    extras = [p for p in params if p.name not in ('self', 'orderId')]
    if not extras:
        return []
    if extras[0].name == 'orderCancel':
        from ibapi.order_cancel import OrderCancel
        return [OrderCancel()]
    # Legacy `manualOrderCancelTime`: empty string means "cancel now".
    return ['']


def cancel_order(app, order_id):
    """Cancel one working order by id.

    The other half of placing an order, and the half this repo did not have: there
    was no ``cancelOrder`` call anywhere, so a mistaken live order could be watched
    but not stopped.
    """
    args = _cancel_kwargs(app.cancelOrder)
    app.cancelOrder(int(order_id), *args)
    print(f"Cancel requested for orderId={order_id}")
    return int(order_id)


def cancel_all_orders(app):
    """THE PANIC BUTTON — cancel every open order on the account.

    ``reqGlobalCancel`` covers orders placed by ANY client id, not just this
    session's, which is what you want when something has gone wrong and you are not
    certain what is working. Cancellation is a request like any other: confirm the
    result with ``get_open_orders_data`` rather than assuming it took effect.
    """
    args = _cancel_kwargs(app.reqGlobalCancel)
    app.reqGlobalCancel(*args)
    print("Global cancel requested for ALL open orders on this account.")


def get_executions_data(app, days_back=7, symbols=None, sec_type='', side='',
                        client_id=0, timeout=15):
    """Fetch recent executions (fills) with their commissions, as a DataFrame.

    ⚠ THE MIDNIGHT CEILING — read this before trusting an empty result.
    IB is explicit: "by default, only those executions occurring since midnight for that
    particular account will be delivered". Not 24 rolling hours, not a week — **since midnight
    today**. Yesterday's fills are already gone by this route.

    The window is widened from the GUI, never from here. TWS's Trade Log setting
    *"Show trades for ..."* must be changed to reach further back (up to 7 days); until it is,
    no argument to this function can help, because ExecutionFilter.time only NARROWS what TWS
    has already decided to serve — "only those executions reported after the specified time
    will be returned". Asking for 7 days sets a floor, not a reach. And under **IB Gateway**
    there is no lever at all: Gateway cannot change the Trade Log's settings, so it is
    permanently limited to executions since midnight.

    This is a TWS limitation, not a bug here. An empty frame therefore means "no fills in the
    window TWS will serve", NOT "no trades ever" — do not build a P&L history on the
    assumption that it is the latter.

    For genuine full history you need IBKR's Flex Web Service (a query + token created in
    Account Management) or a manually downloaded activity statement. Neither is available
    through this API connection.

    Parameters
    ----------
    app : IBApp
        A connected app instance.
    days_back : int
        A FLOOR on the filter, not a reach. It sets ExecutionFilter.time to midnight this many
        days ago, and TWS then returns whatever it was already willing to serve that falls
        after that instant — by default only today's fills (see the ceiling note above). Any
        value is accepted and the request never fails; a larger one simply lowers a floor that
        TWS has usually already cleared. To genuinely see more, change the Trade Log setting
        in TWS.
    symbols : str | list[str] | None
        Optional symbol filter. A list is applied client-side after the request, because
        ExecutionFilter carries only ONE symbol — asking for several server-side would
        need one request per symbol.
    sec_type, side : str
        Passed straight through to ExecutionFilter ('STK', 'BUY'/'SELL'); '' means no filter.
    client_id : int
        0 = executions from every client id on the account. Any other value narrows to
        orders placed by that client, which is rarely what you want when auditing a book.

    Returns
    -------
    pd.DataFrame
        One row per fill, with the commission columns joined on execId. Empty (with no
        columns) when TWS returns nothing for the window.
    """
    # --- Reset the destination stores -------------------------------------
    # Both executions and commissions are cleared: a stale commission row from a previous
    # call would otherwise join onto this call's fills and misstate their cost.
    app.executions_event.clear()
    with app.lock:
        app.executions = []
        app.commissions = {}

    # --- Build the filter -------------------------------------------------
    exec_filter = ExecutionFilter()
    # The filter's start time goes out in UTC dash notation: "yyyymmdd-HH:MM:SS".
    #
    # TWS accepts TWO forms and we deliberately pick the second. Its own error 10314 spells
    # them out: "The correct format is yyyymmdd hh:mm:ss xx/xxxx ... E.g.: 20031126 15:59:00
    # US/Eastern ... You can also provide yyyymmddd-hh:mm:ss time is in UTC. Note that there
    # is a dash between the date and time in UTC notation." So a SPACE takes an explicit
    # timezone suffix, and a DASH means UTC and must carry NO suffix — appending " UTC" to
    # the dash form is rejected outright.
    #
    # The third case is the one to avoid: a space with no timezone at all. That is what this
    # code used to send, and TWS answers it with error 2174 — "You submitted request with
    # date-time attributes without explicit time zone ... Implied time zone functionality
    # will be removed in the next API release". It still works today, but it is deprecated
    # and dated. Converting to UTC and using the dash form needs no timezone-database name,
    # so it cannot drift with the machine's locale either.
    #
    # Note the conversion is real, not cosmetic: astimezone() shifts the instant off local
    # time. Merely relabelling local time as UTC would move the floor by the offset.
    #
    # Note also that this bound is nearly inert. Per the ExecutionFilter reference, "only
    # those executions reported after the specified time will be returned" — it NARROWS an
    # already-capped set and can never widen it (see the ceiling note in the docstring). A
    # `days_back` of 7 therefore asks for a floor TWS has usually already cleared.
    #
    # We anchor the window at midnight `days_back` days ago so a request made mid-afternoon
    # still covers whole days rather than a ragged part-day at the far end.
    start = (datetime.now() - timedelta(days=days_back)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    exec_filter.time = start.astimezone(timezone.utc).strftime('%Y%m%d-%H:%M:%S')
    exec_filter.clientId = client_id
    if sec_type:
        exec_filter.secType = sec_type
    if side:
        exec_filter.side = side
    # ExecutionFilter holds a single symbol; only push it server-side when exactly one was
    # asked for, otherwise filter client-side below.
    if isinstance(symbols, str):
        exec_filter.symbol = symbols

    # --- Fire the request / wait for execDetailsEnd -----------------------
    app.reqExecutions(app.next_req_id(), exec_filter)
    _wait_for(app.executions_event, timeout, f'executions since {exec_filter.time}')

    # --- Join fills to their commissions ----------------------------------
    with app.lock:
        rows = [dict(r) for r in app.executions]
        commissions = dict(app.commissions)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    # Left-join so a fill whose commissionReport has not arrived still appears, with a NaN
    # commission rather than being dropped — a missing cost must be visible, not silent.
    if commissions:
        df = df.merge(pd.DataFrame(list(commissions.values())), on='execId',
                      how='left', suffixes=('', '_comm'))

    # Multi-symbol filtering happens here, since ExecutionFilter could not carry the list.
    if symbols is not None and not isinstance(symbols, str):
        df = df[df['symbol'].isin(list(symbols))]

    # IB stamps execution times as "yyyymmdd HH:MM:SS" (sometimes with a trailing timezone).
    # Parse to real timestamps so downstream code can sort and index by them; anything
    # unparseable becomes NaT rather than raising, and stays visible in the frame.
    if 'time' in df.columns:
        df['ts'] = pd.to_datetime(df['time'].str.split(' ').str[:2].str.join(' '),
                                  format='%Y%m%d %H:%M:%S', errors='coerce')
        df = df.sort_values('ts').reset_index(drop=True)

    return df


def get_open_orders_data(app, timeout=15, all_clients=False):
    """Fetch current open orders using an existing connected IBApp."""
    # --- Reset the destination store --------------------------------------
    # We clear only the open-order snapshot itself; order_status is left intact
    # because it is also useful as the rolling live status store.
    app.open_orders_event.clear()
    # note that the above syntax clears the open_orders_event, which is 
    # a threading.Event object that is used to signal when the open
    #  orders data has been received from TWS, and before clearing, might
    # have taken a value such as set() or clear(), and we want to reset it to 
    # clear() so that we can wait for the new data to arrive. This is 
    # important because if we don't clear it, we might end up waiting 
    # for an event that has already been set
    with app.lock:
        # recall, the app.lock is a threading.Lock object that is used to
        # synchronize access to shared data, i.e., it ensures that only
        #  one thread can access the open_orders dictionary at a time,
        # i.e., one of the reader thread or the main thread, 
        app.open_orders = {}

    # --- Fire the request / wait for callbacks ----------------------------
    # check if all_clients is True: if so, it means we want to request open orders
    #  for all clients, not just the current one.
    if all_clients:
        app.reqAllOpenOrders()
    else:
        app.reqOpenOrders()

    _wait_for(app.open_orders_event, timeout, 'open orders')

    # --- Merge order definitions with latest statuses ---------------------
    # note that app.open_orders is a dictionary that stores the open orders
    #  received from TWS, through the openOrder callback
    rows = []
    with app.lock:
        for order_id, order_row in app.open_orders.items():
            # we initialise the first part of the completed row with the order_row
            # that came from the openOrder callback, which contains
            # the order definition
            merged = dict(order_row)
            # we then update the merged dictionary with the latest status
            # that came from the orderStatus callback, which contains
            # the latest status of the order, such as filled, cancelled, etc.
            merged.update(app.order_status.get(order_id, {}))
            rows.append(merged)

    return pd.DataFrame(rows)


def _pair_columns(df, suffix='_broker'):
    """Reorder a merged frame so each column sits next to the other side's copy.

    # ========================================================================
    # WHY NOT JUST LEAVE THE MERGE ALONE.
    # pd.merge appends the right frame's columns to the FAR RIGHT in their own
    # order, so `status` ends up a dozen columns away from `status_broker` and
    # the two values you actually want to compare cannot be seen at once. The
    # whole point of joining the broker's view onto ours is to spot DISAGREEMENT
    # — a status we recorded that the broker does not confirm — and a layout
    # that hides disagreement defeats the join.
    #
    # WHY NOT ALPHABETICAL. Sorting would pair `status` with `status_broker`
    # only by luck of spelling, and would scatter the reading order that matters
    # (orderId, symbol, verdict, reason first). This keeps the ack frame's own
    # order — which was chosen for reading — and slots each broker copy in right
    # after its twin. Broker-only columns (conId, tif, lmtPrice …) follow at the
    # end, since they have nothing to be compared against.
    #
    # Pure: takes a frame, returns a reindexed view. No I/O.
    # ========================================================================
    """
    ordered = []
    for col in df.columns:
        if col.endswith(suffix):
            continue                       # placed next to its twin, below
        ordered.append(col)
        twin = f"{col}{suffix}"
        if twin in df.columns:
            ordered.append(twin)
    # Anything the loop did not place: broker columns with no counterpart on our
    # side. Appended in their original order rather than dropped — the broker
    # knowing something we do not is exactly the kind of thing worth seeing.
    ordered += [c for c in df.columns if c not in ordered]
    return df[ordered]


def check_orders(app, order_ids, timeout=15, settle=1.0, poll=0.25,
                 all_clients=False, show=True, sent=None):
    """Run the whole post-submit sequence and return one merged frame.

    ═══════════════════════════════════════════════════════════════════════════
    THE ONE CALL TO MAKE AFTER SUBMITTING. It holds NO logic of its own — the
    verdicts live in wait_for_order_ack, the broker snapshot in
    get_open_orders_data. What it adds is (a) running them in the right order,
    (b) saying out loud which stage is running, so a slow one is visibly slow
    rather than an unexplained pause, and (c) joining the two views so a single
    table answers both "what did TWS say" and "is it live".

    THE ORDER IS MANDATORY, NOT STYLISTIC. get_open_orders_data CLEARS
    app.open_orders before re-requesting, and wait_for_order_ack reads that dict
    for symbol / action / quantity. Swap the two calls and those columns come
    back empty for every row — with no error to explain why. Do not "tidy" this.

    WHAT WE SENT IS THE SPINE (pass `sent`). symbol / action / quantity /
    currency are INPUTS to placeOrder — TWS only ever echoes them back, through
    the openOrder callback. It sends no openOrder for an order it REFUSES, so
    that echo never arrives and app.open_orders never learns the symbol; then
    get_open_orders_data clears that dict and refills it with only what is still
    working, blanking the broker copy too. Order 18 came back REJECTED, carrying
    the KID reason and no ticker, while the frame that named it sat unused in the
    caller's namespace. Building outwards from our own record makes every row
    named BY CONSTRUCTION rather than named when a callback happened to arrive.
    ═══════════════════════════════════════════════════════════════════════════

    Parameters
    ----------
    app : IBApp
        The connected app the orders were placed through.
    order_ids : iterable[int]
        Order ids returned by submit_rebalance_orders / place_order.
    sent : pd.DataFrame | None
        What submit_rebalance_orders returned. When given it becomes the spine of
        the result — one row per order sent, in submission order — and the ack's
        own echoed symbol / action / quantity are DROPPED rather than suffixed,
        so each identity column appears exactly twice: ours bare, IB's current
        view as `*_broker`. When None the ack frame is the spine, which is the
        older behaviour and leaves existing callers unaffected.
    timeout, settle, poll : float
        Passed straight to wait_for_order_ack.
    all_clients : bool
        Passed to get_open_orders_data — True also lists orders placed by other
        client ids, which is what you want when something has gone wrong and you
        are not sure what is out there.
    show : bool
        Print the stage banners and display each intermediate frame. Set False to
        use this as a plain function inside a pipeline.

    Returns
    -------
    pd.DataFrame
        The acknowledgement frame (one row per requested id, verdicts included)
        left-joined with the broker's open-order snapshot on orderId. Left, so an
        id TWS never mentioned survives as a NO_ANSWER row instead of vanishing —
        which is the single most important row the frame can carry.

        Columns are INTERLEAVED, not appended: where both frames carry a name,
        ``status`` sits immediately beside ``status_broker``. See _pair_columns.
    """
    # Lazy, optional import: display() renders frames properly in a notebook, but
    # portutils must not depend on IPython being installed. Falling back to print
    # keeps this usable from a plain script.
    def _show(obj):
        if not show:
            return
        try:
            from IPython.display import display as _display
            _display(obj)
        except ImportError:
            print(obj)

    # THE STAGES ARE NUMBERED FOR THE READER, so a slow one is visibly slow rather
    # than an unexplained pause. With `sent` there are four, because what we
    # TRANSMITTED is a stage in its own right — the question the whole table answers
    # is "what did we ask for, and what became of it", and that reads backwards if
    # the first thing on screen is TWS's reply to an order you have not seen stated.
    n = 4 if sent is not None and len(sent) else 3
    step = 0

    if n == 4:
        step += 1
        if show:
            print(f"{step}/{n} what we sent (our own record — authoritative for "
                  f"symbol / action / quantity):")
        _show(sent)

    step += 1
    if show:
        print(f"{step}/{n} waiting for order acknowledgement (TWS answers asynchronously)…")
    ack = wait_for_order_ack(app, order_ids, timeout=timeout, settle=settle, poll=poll)
    # Displayed only when it is the spine. Once `sent` is the spine, every column of
    # this frame reappears in the combined table below, so showing it here is the same
    # data twice — and the intermediate "was it acknowledged" step is not the question
    # being asked. The banner stays, because the WAIT still happens and should be
    # visible while it does.
    if n == 3:
        _show(ack)

    step += 1
    if show:
        print(f"{step}/{n} the broker's own view (reqOpenOrders — independent of this session)…")
    # MUST come after the ack: this call clears app.open_orders. See the header.
    open_orders = get_open_orders_data(app, timeout=timeout, all_clients=all_clients)
    _show(open_orders)

    step += 1
    if show:
        print(f"{step}/{n} combined — what we sent, what became of it:")

    # ── THE SPINE ────────────────────────────────────────────────────────────
    # With `sent`, the table is built outwards from what WE transmitted: one row
    # per order, in submission order, named whatever TWS did or did not say. The
    # ack's echoed identity columns are dropped rather than suffixed — they hold
    # the same values as the spine except on precisely the rows (rejections)
    # where they are empty, so keeping them would add a third symbol column whose
    # only distinction is being blank when it matters.
    if sent is not None and len(sent) and 'orderId' in getattr(sent, 'columns', ()):
        spine = sent.copy()
        spine['orderId'] = spine['orderId'].astype('Int64')
        # orderId first: it is the key every other frame joins on and the id you quote
        # when cancelling, so it should not be buried mid-table by the sent frame's own
        # column order.
        spine = spine[['orderId'] + [c for c in spine.columns if c != 'orderId']]
        if len(ack):
            echoed = [c for c in ('symbol', 'action', 'quantity', 'currency')
                      if c in ack.columns and c in spine.columns]
            ack_side = ack.drop(columns=echoed)
            ack_side['orderId'] = ack_side['orderId'].astype('Int64')
            spine = spine.merge(ack_side, on='orderId', how='left', suffixes=('', '_ack'))
        ack = spine

    if len(ack) and len(open_orders) and 'orderId' in open_orders.columns:
        # suffixes: keep the ack column names bare so existing readers are
        # unaffected, and mark the broker's copy of a colliding name explicitly.
        # typically, the reason why the broker's view would disagree with the
        #  ack is that the order was initially submitted, probably came up for a few
        # moments in TWS, and then was rejected, so the ack's status is the one that matters.
        # Normalise the join key on both sides: the spine may carry Int64 (nullable,
        # because a dry-run row has no id) while the broker frame carries plain int64,
        # and pandas will not join those without complaint.
        broker = open_orders.copy()
        broker['orderId'] = broker['orderId'].astype('Int64')
        combined = ack.assign(orderId=ack['orderId'].astype('Int64')).merge(
            broker, on='orderId', how='left', suffixes=('', '_broker'))
        # …then put each pair side by side, so a disagreement between our record
        # and the broker's is visible without scrolling.
        combined = _pair_columns(combined)
    else:
        # Nothing to join against — an empty open-orders frame is normal once every
        # order has filled or been rejected, and must not blank the ack frame.
        combined = ack
    _show(combined)
    return combined


def get_pnl_data(app, account, model_code='', timeout=10, keep_subscription=False):
    """Fetch one account-level PnL snapshot using an existing connected IBApp."""
    # --- Allocate request-specific state ----------------------------------
    req_id = app.next_req_id()
    event = threading.Event()

    with app.lock:
        app._pnl_events[req_id] = event

    try:
        # --- Subscribe / wait for the first snapshot ----------------------
        app.reqPnL(req_id, account, model_code)
        _wait_for(event, timeout, 'PnL')

        # --- Return the collected snapshot --------------------------------
        with app.lock:
            snapshot = dict(app.account_pnl.get(req_id, {}))
        return snapshot

    finally:
        # PnL requests are subscriptions, so cancel unless the caller
        # explicitly wants to keep the stream alive.
        if not keep_subscription:
            try:
                app.cancelPnL(req_id)
            except Exception:
                pass

        with app.lock:
            if not keep_subscription:
                app._pnl_events.pop(req_id, None)


def get_pnl_single_data(
    app,
    account,
    con_id,
    model_code='',
    timeout=10,
    keep_subscription=False,
):
    """Fetch one contract-level PnL snapshot using an existing connected IBApp."""
    # --- Allocate request-specific state ----------------------------------
    req_id = app.next_req_id()
    event = threading.Event()

    with app.lock:
        app._pnl_events[req_id] = event

    try:
        # --- Subscribe / wait for the first snapshot ----------------------
        app.reqPnLSingle(req_id, account, model_code, con_id)
        _wait_for(event, timeout, f'PnL for conId {con_id}')

        # --- Return the collected snapshot --------------------------------
        with app.lock:
            snapshot = dict(app.contract_pnl.get(req_id, {}))
        return snapshot

    finally:
        if not keep_subscription:
            try:
                app.cancelPnLSingle(req_id)
            except Exception:
                pass

        with app.lock:
            if not keep_subscription:
                app._pnl_events.pop(req_id, None)


# ═══════════════════════════════════════════════════════════════════════════
# Listed options: resolve a contract, discover a chain (12-02)
# ═══════════════════════════════════════════════════════════════════════════
#
# The two-step flow for addressing a real option:
#   1. get_option_chain  -> which expiries, strikes and trading classes exist
#   2. resolve_contract  -> confirm ONE chosen (expiry, strike, right, class) is
#                           a real listing, and get its conId
# Step 2 matters because the chain is a cross product: IB's own docs warn that
# not every (expiry, strike) pair it lists is a valid contract.
#
# Both follow section 0 of ibkr_requests.md: reserve a reqId, register a store
# and an Event, send, _wait_for, check req_errors, and clean up in `finally`.

def get_contract_details(app, contract_obj, timeout=15):
    # ============================================================================
    # ALL MATCHING LISTINGS — reqContractDetails, returning every match.
    # Split out of resolve_contract during 12-02's checkpoint (2026-12-06): the
    # chain's strike list is the UNION across all expiries, so picking a strike
    # for one expiry needs that expiry's own listed strikes. A partial spec
    # (symbol, OPT, expiry, right, class, no strike) sent here returns exactly
    # those, one ContractDetails per listed strike.
    #
    # reqContractDetails is THROTTLED by IB and must not be looped over a whole
    # option chain; use get_option_chain for discovery and resolve only the
    # contracts actually chosen.
    #
    # Returns a list of ibapi ContractDetails (possibly empty). Raises
    # RuntimeError when TWS refuses the request, TimeoutError when nothing comes
    # back at all.
    # ============================================================================

    # Reserve a reqId from the shared counter: request and order ids share one
    # numeric space at IB, so a private counter would collide with order ids.
    req_id = app.next_req_id()
    # One Event per request, so several resolutions in flight cannot release
    # each other.
    event = threading.Event()
    # Register the store and the Event BEFORE sending: the first callback can
    # arrive on the reader thread before reqContractDetails even returns.
    with app.lock:
        app.contract_details[req_id] = []
        app._details_events[req_id] = event

    try:
        # Send the request and block until contractDetailsEnd, or until error()
        # sets the same Event on a refusal.
        app.reqContractDetails(req_id, contract_obj)
        _wait_for(event, timeout, 'contract details')

        # Read both outcomes under the lock: matches and any terminal error.
        with app.lock:
            matches = list(app.contract_details.get(req_id, []))
            refusal = app.req_errors.get(req_id)

        # A refusal (e.g. 200 "No security definition has been found") unblocks
        # the Event with no matches. Report TWS's own reason rather than "no
        # match", because the reason is usually the fix (wrong exchange, class).
        if refusal and not matches:
            code, text = refusal
            raise RuntimeError(f'TWS refused contract details for {_describe(contract_obj)}: '
                               f'{code} {text}')
        return matches

    finally:
        # Drop the per-request state whatever happened, so a long-lived app
        # (the dashboard) does not accumulate dead entries.
        with app.lock:
            app.contract_details.pop(req_id, None)
            app._details_events.pop(req_id, None)


def resolve_contract(app, contract_obj, timeout=15):
    # ============================================================================
    # RESOLVE ONE CONTRACT — reqContractDetails, demanding exactly one match.
    # Called before quoting or ordering a listed instrument, and by
    # get_option_chain to find an underlying's conId. Blocks the caller thread
    # until contractDetailsEnd (or a refusal) arrives on the reader thread; the
    # request plumbing itself lives in get_contract_details.
    #
    # reqContractDetails is THROTTLED by IB and must not be looped over a whole
    # option chain; use get_option_chain for discovery and resolve only the
    # contracts actually chosen.
    #
    # Returns the single ibapi ContractDetails. Raises LookupError when zero or
    # several listings match (never picks one silently), RuntimeError when TWS
    # refuses the request, TimeoutError when nothing comes back at all.
    # ============================================================================

    # Every match (or the refusal / timeout) from the shared request helper.
    matches = get_contract_details(app, contract_obj, timeout=timeout)

    # Zero matches without an error is possible for an over-tight spec.
    if not matches:
        raise LookupError(f'No listing matches {_describe(contract_obj)}.')
    # Several matches means the spec is ambiguous (typically a missing
    # tradingClass or exchange). List them so the caller can tighten it.
    if len(matches) > 1:
        listed = '; '.join(
            f'{d.contract.localSymbol or d.contract.symbol} '
            f'class={d.contract.tradingClass} exch={d.contract.exchange} '
            f'conId={d.contract.conId}'
            for d in matches[:10]
        )
        more = f' (+{len(matches) - 10} more)' if len(matches) > 10 else ''
        raise LookupError(f'{len(matches)} listings match {_describe(contract_obj)}: '
                          f'{listed}{more}')
    # Exactly one: the unambiguous answer.
    return matches[0]


def get_option_chain(app, symbol, sec_type='STK', con_id=None, fut_fop_exchange='',
                     exchange='SMART', currency='USD', timeout=15):
    # ============================================================================
    # OPTION CHAIN — reqSecDefOptParams for one underlying.
    # Called to discover which expiries, strikes and trading classes exist
    # before choosing a contract. Blocks the caller thread until
    # securityDefinitionOptionParameterEnd (or a refusal) arrives.
    #
    # Arguments follow IB's request: the UNDERLYING's symbol, its secType
    # ('STK' for SPY/SMH, 'IND' for SPX/NDX, 'FUT' for ES/NQ) and its conId.
    # fut_fop_exchange is '' for stock and index options and the futures
    # exchange ('CME') for futures options.
    #
    # Returns a DataFrame with one row per (exchange, trading_class): exchange,
    # trading_class, multiplier, expirations (sorted 'YYYYMMDD' strings),
    # strikes (sorted floats), underlying_con_id. Unlike reqContractDetails this
    # request is NOT throttled (IB, API 9.72+).
    # ============================================================================

    # reqSecDefOptParams REQUIRES the underlying's conId. If the caller has not
    # got one, resolve the underlying first: one throttled call, made once.
    if con_id is None:
        underlying = contract(symbol, sec_type=sec_type, exchange=exchange, currency=currency)
        con_id = resolve_contract(app, underlying, timeout=timeout).contract.conId

    # Reserve a reqId and register store + Event before sending, as above.
    req_id = app.next_req_id()
    event = threading.Event()
    with app.lock:
        app.option_chains[req_id] = []
        app._chain_events[req_id] = event

    try:
        # Send and block until the End callback, or until error() sets the Event.
        app.reqSecDefOptParams(req_id, symbol, fut_fop_exchange, sec_type, int(con_id))
        _wait_for(event, timeout, 'option chain')

        # Read the collected rows and any refusal together under the lock.
        with app.lock:
            rows = list(app.option_chains.get(req_id, []))
            refusal = app.req_errors.get(req_id)

        # A refusal with nothing collected is a failed request: report TWS's
        # reason (bad conId, wrong secType) rather than an empty frame that looks
        # like "this underlying has no options".
        if refusal and not rows:
            code, text = refusal
            raise RuntimeError(f'TWS refused the option chain for {symbol}: {code} {text}')

        # One row per (exchange, trading_class), in a stable order so printed
        # chains and test expectations do not depend on callback arrival order.
        columns = ['exchange', 'trading_class', 'multiplier', 'expirations',
                   'strikes', 'underlying_con_id']
        frame = pd.DataFrame(rows, columns=columns)
        if not frame.empty:
            frame = frame.sort_values(['exchange', 'trading_class']).reset_index(drop=True)
        return frame

    finally:
        # Clean up the per-request state in every outcome.
        with app.lock:
            app.option_chains.pop(req_id, None)
            app._chain_events.pop(req_id, None)


def select_chain_row(frame, trading_class, exchange='SMART'):
    """The chain row for one trading class, preferring the given exchange.

    Extracted from the 12-02 probe and order harness so the console (10-03) can
    reuse it. Pure: reads a get_option_chain() frame, sends nothing to TWS.
    """
    # The chain lists every exchange separately and, for SPY, three classes:
    # the standard SPY plus the non-standard 2SPY and B1SPY series, which carry
    # only a handful of expiries. Taking "the first row" picked 2SPY on the
    # first run, so the class is named explicitly.
    rows = frame[frame['trading_class'] == trading_class]
    if rows.empty:
        raise LookupError(f'no {trading_class} rows; classes seen: '
                          f'{sorted(set(frame["trading_class"]))}')
    # Every exchange carries the same expiry/strike lists for a class, so the
    # preferred exchange only matters for readability; fall back to any row.
    preferred = rows[rows['exchange'] == exchange]
    return (preferred if not preferred.empty else rows).iloc[0]


def candidate_expiries(expirations, target_days, n=3, rule='nearest', today=None):
    """Up to n chain expiries ('YYYYMMDD') ordered by how well they fit target_days.

    rule='nearest'  : closest to target_days calendar days out, either side.
    rule='at_least' : only expiries at least target_days out, soonest first, so a
                      hedge is never shorter than planned (the 12-02 follow-up:
                      "nearest 90 days" picked a February SPY expiry, 82 days out).
    Pure: no TWS call. `today` is injectable for tests.
    """
    # Day counts are calendar days from today, the same basis as TARGET_DAYS in
    # the scripts and the 63-bar (~90 calendar day) roll the research uses.
    today = today or date.today()
    dated = [(e, (datetime.strptime(e, '%Y%m%d').date() - today).days) for e in expirations]
    if rule == 'nearest':
        # Closest either side; ties resolve to the earlier expiry via the stable sort.
        ordered = sorted(dated, key=lambda pair: abs(pair[1] - target_days))
    elif rule == 'at_least':
        # Drop anything shorter than the target, then take the soonest remaining.
        ordered = sorted([p for p in dated if p[1] >= target_days], key=lambda pair: pair[1])
    else:
        raise ValueError(f"rule must be 'nearest' or 'at_least', got {rule!r}")
    return [e for e, _ in ordered[:n]]


def find_listed_option(app, symbol, chain_row, target_strike, target_days, right='P',
                       sec_type='OPT', exchange='SMART', trading_class=None,
                       expiry_rule='nearest', n_expiries=3, n_strikes=6, timeout=10):
    # ============================================================================
    # NEAREST LISTED OPTION — candidate search over one chain row.
    # Called after get_option_chain() + select_chain_row() to turn a target
    # (strike, days to expiry) into a REAL listed contract. Blocks the caller
    # thread for at most n_expiries x n_strikes resolve_contract() calls.
    #
    # Why a search: the chain's expiry list is exact, but its strike list is a
    # UNION across every expiry, so an (expiry, strike) pair taken from it need
    # not exist. Measured 2026-12-06: a partial-spec lookup (no strike) is
    # unreliable on this account, refused in 0.3 s for an SPY expiry the chain
    # lists and silent for 120 s on SPX, while a FULLY specified lookup answers
    # within a second either way. So candidates are tried fully specified,
    # closest first, and the first that lists wins: usually one or two calls.
    #
    # Returns (ContractDetails or None, number of candidates tried).
    # ============================================================================

    # Strikes nearest the target first; the expiry order comes from the rule.
    strikes = sorted(chain_row['strikes'], key=lambda k: abs(k - target_strike))[:n_strikes]
    expiries = candidate_expiries(chain_row['expirations'], target_days,
                                  n=n_expiries, rule=expiry_rule)
    # The chain row knows its own class; an explicit argument overrides it.
    cls = trading_class or chain_row.get('trading_class') or None
    tried = 0
    # Expiry is the outer loop: staying on the best-fitting expiry and moving
    # outward in strike beats jumping to a worse expiry at the exact strike.
    for expiry in expiries:
        for strike in strikes:
            tried += 1
            spec = contract(symbol, sec_type=sec_type, exchange=exchange,
                            last_trade_date_or_contract_month=expiry, strike=strike,
                            right=right, trading_class=cls)
            try:
                return resolve_contract(app, spec, timeout=timeout), tried
            except (LookupError, RuntimeError, TimeoutError):
                # Not listed (or ambiguous / silent): try the next candidate.
                continue
    return None, tried


def last_option_price(app, contract_obj, duration='3 D', bar_size='1 hour'):
    """Most recent option price from intraday bars (MIDPOINT, then TRADES), or None.

    Measured 2026-12-06: TWS refuses DAILY bars for options ("No data of type
    EODChart is available ... security type 'Option' ... '1 day'"), and serves
    hourly / 4-hour bars only back to roughly six weeks before today, whatever
    duration is asked for. Expired options have no history at all.
    """
    # MIDPOINT first: a thin option may not have printed a trade in the final
    # hour, while its quote midpoint always moves. TRADES is the fallback.
    for what in ('MIDPOINT', 'TRADES'):
        try:
            bars = get_historical_bars(app, contract_obj, duration, bar_size, what_to_show=what)
        except Exception:  # a refusal for one basis should not stop the other
            continue
        if bars:
            return float(bars[-1]['close'])
    return None


def _describe(contract_obj):
    """One-line, human-readable rendering of a Contract for error messages."""
    # Only the fields that were actually set, so a partial spec reads as partial.
    parts = [contract_obj.symbol, contract_obj.secType, contract_obj.exchange]
    if contract_obj.lastTradeDateOrContractMonth:
        parts.append(contract_obj.lastTradeDateOrContractMonth)
    # ibapi's unset strike is UNSET_DOUBLE (Double.MAX_VALUE), not 0, so a plain
    # truthiness test printed "1.79769e+308" for every non-option contract.
    # Only a real, finite strike is shown.
    if contract_obj.strike and abs(contract_obj.strike) < 1e300:
        parts.append(f'{contract_obj.strike:g}')
    if contract_obj.right:
        parts.append(contract_obj.right)
    if contract_obj.tradingClass:
        parts.append(f'class={contract_obj.tradingClass}')
    return ' '.join(str(p) for p in parts if p)


# ═══════════════════════════════════════════════════════════════════════════
# Submit and manage orders and trades
# ═══════════════════════════════════════════════════════════════════════════

class OrderApp:
    """Trading helper that operates on an existing connected IBApp instance.

    This is intentionally *not* a subclass of IBApp.  It is a thin wrapper
    around a live app instance and issues order/account requests through that
    shared connection.
    """

    def __init__(self, app):
        if not app.connected:
            raise ConnectionError(
                'IBApp is not connected — call app.start() before passing it to OrderApp.'
            )
        self.app = app
        # Lift the order-id counter above every id already in use on the account
        # before the first order goes out (see raise_order_id_floor for why).
        self.raise_order_id_floor()
        print(f'OrderApp ready (account(s): {", ".join(app.managed_accounts) or "unknown"})')

    def raise_order_id_floor(self):
        # ============================================================================
        # ORDER-ID FLOOR — never hand TWS an id it has already seen.
        # Called once from __init__, i.e. once per connection that will place orders,
        # before reserve_order_id() is first used. Blocks for the two snapshot
        # requests below (normally well under a second each).
        #
        # Why: TWS rejects an order whose id it already holds with error 103
        # ("Duplicate order id") and places nothing. The id is meant to come from
        # the nextValidId callback, but measured 2026-12-07 on the paper account
        # that value could not be trusted: a fresh client-152 connection was handed
        # 3 while ids up to 66 were working, and a second session was handed 71
        # moments after 71 had been used. Both orders were rejected. So the
        # callback's value is treated as a lower bound, not the answer.
        #
        # How: the highest id visible anywhere on the account (working orders of
        # EVERY client, plus today's executions of every client, which cover
        # orders that filled and left the open-order book) + 1, if that is above
        # what nextValidId gave. Ids only need to be unique and increasing, so
        # skipping ahead is always safe; reusing one never is.
        # A failed snapshot must not stop trading: it prints and keeps the
        # callback's value, which is what every order used before this existed.
        # ============================================================================
        seen = []
        try:
            # All clients: an id used by another client id or session counts too.
            oo = get_open_orders_data(self.app, all_clients=True)
            if oo is not None and len(oo) and 'orderId' in oo.columns:
                seen += [int(x) for x in oo['orderId'].dropna()]
            # Filled orders are gone from the open-order book, so read them back
            # from today's executions (reqExecutions answers for every client).
            ex = get_executions_data(self.app, days_back=1)
            if ex is not None and len(ex) and 'orderId' in ex.columns:
                seen += [int(x) for x in ex['orderId'].dropna()]
        except Exception as exc:  # never block an order on the safety check itself
            print(f'OrderApp: order-id floor check failed ({exc}); using nextValidId as given')
            return
        # Orders entered by hand in TWS carry id 0 or a negative id: not ours to clash with.
        seen = [x for x in seen if x > 0]
        if not seen:
            return
        floor = max(seen) + 1
        # Make sure nextValidId has arrived, so the comparison below is real.
        current = self.app.reserve_order_id()
        with self.app.lock:
            # reserve_order_id() consumed `current`; put it back unless the floor is higher.
            self.app.next_order_id = max(current, floor)
        if floor > current:
            print(f'OrderApp: nextValidId {current} is at or below ids already used on the '
                  f'account (highest {floor - 1}); next order id raised to {floor}')

    def place_order(self, contract_obj, order):
        """Submit an order through the wrapped IBApp and return its order ID."""
        # Reserve the next valid order ID from the shared app so we remain in
        # sync with the TWS session across every order helper.
        order_id = self.app.reserve_order_id()
        # note that the above returns the next valid order ID but also increments
        # the app's internal counter and next_order_id to be this same order_id returned
        # to us just now +1:
        # this is so the next call to reserve_order_id() will return a different ID, 
        # which is important for keeping our orders in sync with TWS/Gateway.

        # Place the order on the live TWS connection, using the built-in 
        # EClient method.  
        # The app's callbacks will update its internal state as the order
        # is processed.
        self.app.placeOrder(order_id, contract_obj, order)
        return order_id

    def submit_market_order(
        self,
        symbol,
        action,
        quantity,
        sec_type='STK',
        exchange='SMART',
        currency='USD',
        primary_exchange=None,
        con_id=None,
        good_after=None,
        **contract_fields,
    ):
        """Place a market order for the specified contract.

        ``good_after``: optional goodAfterTime (see ``market_order``). ``contract_fields``
        passes option fields (strike, right, multiplier, trading_class,
        last_trade_date_or_contract_month) through to ``contract()``, so a resolved put can
        be sent through the same call as a stock (plan 10-08). Keys a spec carries for the
        caller's own use (long_name) are dropped before the contract is built.
        """
        allowed = {"strike", "right", "multiplier", "trading_class",
                   "last_trade_date_or_contract_month"}
        extra = {k: v for k, v in contract_fields.items() if k in allowed and v is not None}
        # Build the IB contract first so the order points at the right
        # instrument.
        #
        # con_id is the important one for anything not US-SMART. The defaults here
        # (STK/SMART/USD) describe a US listing, and a bare symbol is AMBIGUOUS across
        # venues — the same ticker can name a London line and a US one. On a historical
        # request that ambiguity costs an error 200; on an ORDER it can mean buying the
        # wrong instrument in the wrong currency. Callers holding a position already have
        # its conId from the account snapshot (contract_specs_from_portfolio) and should
        # pass it rather than let TWS re-resolve the name.
        contract_obj = contract(
            symbol=symbol,
            sec_type=sec_type,
            exchange=exchange,
            currency=currency,
            primary_exchange=primary_exchange,
            con_id=con_id,
            **extra,
        )

        # Build a market order and submit it through the shared app.
        order = market_order(action, quantity, good_after=good_after)
        return self.place_order(contract_obj, order)

    def submit_limit_order(
        self,
        symbol,
        action,
        quantity,
        limit_price,
        sec_type='STK',
        exchange='SMART',
        currency='USD',
        primary_exchange=None,
        con_id=None,
    ):
        """Place a limit order for the specified contract."""
        # Build the IB contract first so the order points at the right
        # instrument. See the con_id note in submit_market_order — it matters
        # identically here, and a limit price is quoted in the CONTRACT's currency,
        # so naming the wrong listing also silently changes what the price means.
        contract_obj = contract(
            symbol=symbol,
            sec_type=sec_type,
            exchange=exchange,
            currency=currency,
            primary_exchange=primary_exchange,
            con_id=con_id,
        )

        # Build a limit order and submit it through the shared app.
        order = limit_order(action, quantity, limit_price)
        return self.place_order(contract_obj, order)

    def trading_dashboard(self, account=None, tags=DEFAULT_TAGS, timeout=30):
        """Return a combined view of account, portfolio, orders, and PnL."""
        # --- Pull the core account snapshots -------------------------------
        account_df = get_account_data(tags=tags, group='All', app=self.app)
        positions_df = get_positions_data(self.app, timeout=timeout)
        open_orders_df = get_open_orders_data(self.app, timeout=timeout)

        # --- Decide which account to use for portfolio / PnL --------------
        chosen_account = account
        if chosen_account is None and not account_df.empty:
            chosen_account = str(account_df.iloc[0]['account'])

        # --- Pull account-specific portfolio / PnL if available -----------
        portfolio_df = pd.DataFrame()
        pnl_snapshot = None

        if chosen_account:
            try:
                portfolio_df = get_account_updates(self.app, chosen_account, timeout=min(timeout, 15))
            except TimeoutError:
                portfolio_df = pd.DataFrame()

            try:
                pnl_snapshot = get_pnl_data(self.app, chosen_account, timeout=min(timeout, 10))
            except TimeoutError:
                pnl_snapshot = None

        # --- Return the combined snapshot ---------------------------------
        return {
            'account_summary': account_df,
            'positions': positions_df,
            'portfolio': portfolio_df,
            'open_orders': open_orders_df,
            'pnl': pnl_snapshot,
        }
