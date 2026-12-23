# %% 1. Imports and connection
# 1. Imports and connection
#
# ============================================================================
# LIVE PROBE — real listed options at IBKR (plan 12-02, AC-6).
# Run cell by cell against PAPER TWS on 127.0.0.1:7497 with the API enabled.
# This script places NO orders: it only reads chains, lists contracts and
# subscribes to quotes, so it is safe to run at any time.
#
# What it confirms, instrument by instrument, is the table in ROADMAP 12-02,
# whose SPX/NDX/ES/NQ details came from general knowledge, not the TWS docs.
# The running TWS outranks every written source (STATE decision 2026-08-02),
# so anything that differs here is a correction to carry back.
#
# Run this cell ONCE per kernel. Re-running it opens a second connection on
# the same client id while the first is still open, and TWS then misroutes
# replies (a symptom is a request that times out for no visible reason).
# Run cell 8 (disconnect) or restart the kernel before connecting again.
# ============================================================================
import time
from datetime import date, datetime

import pandas as pd

from portutils.ingestion import ibkr_requests as ib

# Research scripts connect as client 141, distinct from the live pipeline (151)
# and the debug harness (161): TWS misbehaves silently when two connections
# share an id (research/README.md).
CLIENT_ID = 141
# Paper trading port. 7496 would be the live account; this probe never needs it.
PORT = 7497

# Target hedge shape for the illustrative pick in cell 6: a put struck near 90%
# of spot, expiring about three months out (the 63-bar roll the research uses).
TARGET_MONEYNESS = 0.90
TARGET_DAYS = 90

# ES futures month to resolve. Quarterly contracts: H (Mar), M (Jun), U (Sep),
# Z (Dec). Edit to the current front quarter if this one has expired.
ES_MONTH = "202703"
# NQ (E-mini Nasdaq-100) runs on the same quarterly cycle; kept as its own
# constant so the two can be moved independently if one rolls first.
NQ_MONTH = "202703"
# The futures the probe resolves in cell 5: (symbol, month, standard
# quarterly options class). The chain also lists weekly and end-of-month
# classes (ES: E1A..E5C, EW, EW1..EW4; NQ: Q3A, Q4B, QN1..QN4, QNE), each
# with one or a few expiries; the quarterly class carries the 3-month put.
FUTURES = (("ES", ES_MONTH, "ES"), ("NQ", NQ_MONTH, "NQ"))

app = ib.IBApp()
ib.connect_ib(app, port=PORT, client_id=CLIENT_ID)
print("1. connected:", app.isConnected())


# %% 2. Helpers for printing a chain and picking a contract
# 2. Helpers for printing a chain and picking a contract
#
# Pure helpers used by the cells below; running this cell sends nothing to TWS.
def summarise_chain(frame, label):
    """Print one line per (exchange, trading class): expiry span and strike span."""
    # A chain frame holds full lists; print only their extent so it stays readable.
    rows = []
    for _, r in frame.iterrows():
        rows.append({
            "exchange": r["exchange"],
            "class": r["trading_class"],
            "mult": r["multiplier"],
            "n_exp": len(r["expirations"]),
            "first_exp": r["expirations"][0] if r["expirations"] else None,
            "last_exp": r["expirations"][-1] if r["expirations"] else None,
            "n_strikes": len(r["strikes"]),
            "min_k": r["strikes"][0] if r["strikes"] else None,
            "max_k": r["strikes"][-1] if r["strikes"] else None,
        })
    print(f"\n=== {label} ({len(rows)} exchange/class rows) ===")
    print(pd.DataFrame(rows).to_string(index=False))


def last_close(contract_obj):
    """Most recent daily close, used as spot for the illustrative strike pick."""
    # Indices quote but do not trade, so TRADES can come back empty for them;
    # fall back to MIDPOINT before giving up.
    for what in ("TRADES", "MIDPOINT"):
        try:
            bars = ib.get_historical_bars(app, contract_obj, "5 D", "1 day", what_to_show=what)
        except Exception as exc:  # a refusal here should not stop the probe
            print(f"  bars ({what}) failed: {exc}")
            continue
        if bars:
            return float(bars[-1]["close"])
    return None


def chain_row(frame, trading_class, exchange):
    """The chain row for one trading class, preferring the given exchange."""
    # The chain lists every exchange separately and, for SPY, three classes:
    # the standard SPY plus the non-standard 2SPY and B1SPY series, which carry
    # only a handful of expiries. Taking "the first row" picked 2SPY on the
    # first run, so the class is named explicitly.
    # Since 2026-12-06 this is ib.select_chain_row (library), kept here as a
    # named step so the cells below read the same.
    return ib.select_chain_row(frame, trading_class, exchange)


def candidate_expiries(row, n=3):
    """The n expiries in the chain row closest to TARGET_DAYS calendar days out."""
    # Since 2026-12-06 this is ib.candidate_expiries (library), rule "nearest".
    return ib.candidate_expiries(row["expirations"], TARGET_DAYS, n=n, rule="nearest")


def find_listed_put(label, sec_type, exchange, cls, row, spot, n_expiries=3, n_strikes=6):
    """First LISTED put nearest (TARGET_DAYS, TARGET_MONEYNESS * spot), or None.

    The chain's expiry and strike lists are unions across every listing, so a
    (expiry, strike) pair taken from them need not exist. Measured 2026-12-06:
    a partial-spec lookup (no strike) is unreliable here, refused in 0.3 s for
    an SPY expiry the chain lists and silent for 120 s on SPX, while a FULLY
    specified lookup answers within a second either way. So candidates are
    tried fully specified, closest first, and the first that lists wins: at
    most n_expiries x n_strikes fast calls, usually one or two.
    """
    # Since 2026-12-06 the search itself is ib.find_listed_option (library),
    # which carries this rationale in its header comment.
    return ib.find_listed_option(app, label, row, TARGET_MONEYNESS * spot, TARGET_DAYS,
                                 right="P", sec_type=sec_type, exchange=exchange,
                                 trading_class=cls, expiry_rule="nearest",
                                 n_expiries=n_expiries, n_strikes=n_strikes)


# %% 3. SPY and SMH (ETF options): chain discovery
# 3. SPY and SMH (ETF options): chain discovery
#
# One unthrottled reqSecDefOptParams per underlying. Expect one row per exchange
# for each trading class; SPY also lists the 2SPY and B1SPY series.
spy_chain = ib.get_option_chain(app, "SPY")
summarise_chain(spy_chain, "3. SPY options")
smh_chain = ib.get_option_chain(app, "SMH")
summarise_chain(smh_chain, "3. SMH options")


# %% 4. SPX (index options): both SPX and SPXW classes should appear
# 4. SPX (index options): both SPX and SPXW classes should appear
#
# The index itself is IND on CBOE (quotable, not tradable); its options are
# looked up against the index's conId.
spx_index = ib.resolve_contract(app, ib.contract("SPX", sec_type="IND", exchange="CBOE"))
print("4. SPX index conId:", spx_index.contract.conId)
spx_chain = ib.get_option_chain(app, "SPX", sec_type="IND", con_id=spx_index.contract.conId)
summarise_chain(spx_chain, "4. SPX options")
print("4. trading classes seen:", sorted(set(spx_chain["trading_class"])))


# %% 5. ES and NQ (futures and futures options on CME)
# 5. ES and NQ (futures and futures options on CME)
#
# Found 2026-12-06: on this paper account every CME futures lookup (ES, NQ,
# MES, by month or localSymbol) goes unanswered, with no error, while stock and
# index lookups return in seconds. GLOBEX is refused outright (error 200), so
# CME is the right exchange name and the silence is account-side (futures
# permissions or the CME security-definition feed). Wrapped so the remaining
# cells still run; ES rows are skipped in cell 6 if this fails.
# Re-measured 2026-12-07 during US market hours: ESH7, NQH7 and MESH7 each
# resolve in 0.3-1.7 s and their option chains return (ES 20 classes, NQ 8).
# Whether the 12-06 silence was the weekend (CME closed, security-definition
# feed idle) or a permission since granted is not known; the wrapper stays so
# a silent night does not stop the probe.
futures, fut_chains = {}, {}
for sym, month, _cls in FUTURES:
    try:
        futures[sym] = ib.resolve_contract(
            app, ib.contract(sym, sec_type="FUT", exchange="CME",
                             last_trade_date_or_contract_month=month))
        fc = futures[sym].contract
        print(f"5. {sym} future:", fc.localSymbol, "conId", fc.conId, "multiplier", fc.multiplier)
        # The chain request can be slower than a stock's: one row per class.
        fut_chains[sym] = ib.get_option_chain(app, sym, sec_type="FUT", con_id=fc.conId,
                                              fut_fop_exchange="CME", timeout=30)
        summarise_chain(fut_chains[sym], f"5. {sym} futures options")
    except (TimeoutError, LookupError, RuntimeError) as exc:
        futures.pop(sym, None)
        print(f"5. {sym} skipped:", exc)
# Kept under their old names: cell 6 and any notebook copy of it read these.
es_future, es_chain = futures.get("ES"), fut_chains.get("ES")


# %% 6. Resolve one ~0.90x, ~3-month put per underlying
# 6. Resolve one ~0.90x, ~3-month put per underlying
#
# Per underlying: spot from the last daily close, the STANDARD trading class's
# chain row, then find_listed_put (cell 2) tries fully specified candidates
# nearest ~3 months and ~0.90x spot until one is a real listing.
# On the first run (2026-12-06) picking straight from the chain gave SPY 696
# (class 2SPY), SMH 397.5 and SPX 6565, none listed for the chosen expiry.
resolved = {}
cases = [
    # (label, underlying contract for spot, chain, option secType, exchange, standard class)
    ("SPY", ib.contract("SPY"), spy_chain, "OPT", "SMART", "SPY"),
    ("SMH", ib.contract("SMH"), smh_chain, "OPT", "SMART", "SMH"),
    # SPX OPTIONS go through SMART: measured 2026-12-06, an SPX/SPXW option
    # spec on exchange CBOE gets no reply at all (the same silence as the CME
    # futures), while the identical spec on SMART resolves in under a second.
    # The index itself stays IND on CBOE.
    ("SPX", ib.contract("SPX", sec_type="IND", exchange="CBOE"), spx_chain, "OPT", "SMART", "SPX"),
]
# Only add ES or NQ when cell 5 actually resolved the future and its chain.
# Spot for a futures option is the FUTURE's own last close (the contract it
# exercises into), not the index.
for sym, _month, cls in FUTURES:
    if sym in futures and sym in fut_chains:
        cases.append((sym, futures[sym].contract, fut_chains[sym], "FOP", "CME", cls))
    else:
        print(f"6. {sym} not resolved in cell 5, so no {sym} put is picked")

rows_out = []
for label, underlying, chain, sec_type, exchange, cls in cases:
    spot = last_close(underlying)
    if spot is None:
        print(f"6. {label}: no spot price, skipped")
        continue
    try:
        row = chain_row(chain, cls, exchange)
    except LookupError as exc:
        print(f"6. {label}: {exc}")
        continue
    found, tried = find_listed_put(label, sec_type, exchange, cls, row, spot)
    if found is None:
        print(f"6. {label}: no listed put among {tried} candidates near "
              f"{TARGET_MONEYNESS:.2f}x / {TARGET_DAYS}d")
        continue
    c = found.contract
    resolved[label] = c
    rows_out.append({
        "underlying": label, "spot": round(spot, 2), "expiry": c.lastTradeDateOrContractMonth,
        "class": c.tradingClass, "strike": c.strike, "moneyness": round(c.strike / spot, 3),
        "tries": tried, "localSymbol": c.localSymbol, "conId": c.conId, "mult": c.multiplier,
    })

print("\n=== 6. Resolved puts ===")
print(pd.DataFrame(rows_out).to_string(index=False) if rows_out else "none resolved")


# %% 7. Greeks on the SPY put (live if entitled, otherwise delayed)
# 7. Greeks on the SPY put (live if entitled, otherwise delayed)
#
# 1 = live, 3 = delayed market data. Delayed needs no subscription and arrives
# on tick types 80-83, which tickOptionComputation maps to the same labels.
if "SPY" not in resolved:
    print("7. SPY put not resolved in cell 6, so no greeks requested")
else:
    app.reqMarketDataType(3)
    req_id = app.next_req_id()
    app.reqMktData(req_id, resolved["SPY"], "", False, False, [])
    # Greeks stream in over several seconds, and on the delayed tier the model
    # tick (13/83) can take longer than a fixed 8 s sleep allowed: one run got
    # it, the next did not. Poll up to 20 s and stop as soon as the model tick,
    # the one carrying IB's implied vol, has arrived.
    greeks = {}
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        with app.lock:
            greeks = dict(app.option_greeks.get(req_id, {}))
        if "model" in greeks:
            break
        time.sleep(0.5)
    app.cancelMktData(req_id)
    print(f"\n=== 7. Greeks for {resolved['SPY'].localSymbol} ===")
    if greeks:
        print(pd.DataFrame(greeks).T[["impliedVol", "delta", "gamma", "vega", "theta",
                                      "optPrice", "undPrice", "delayed"]].to_string())
    else:
        print("no greeks received; check TWS for an entitlement message (e.g. 354 or 10089)")
    print("7. messages for this reqId:", app.req_messages.get(req_id))


# %% 8. Disconnect
# 8. Disconnect
ib.disconnect_ib(app)
print("8. disconnected")
