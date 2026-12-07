# %% 1. Imports, connection and paper-account guard
# 1. Imports, connection and paper-account guard
#
# ============================================================================
# PAPER ORDER HARNESS — buy one near-the-money put on SPY and on SMH.
# This script PLACES ORDERS. It is the order-side companion to
# research/data_inspection/ibkr_option_contracts_probe.py, which only reads:
# the probe shows a put can be RESOLVED (TWS returns its exact conId, expiry,
# strike and trading class), and this script shows that the resolved contract
# is directly orderable by sending a BUY limit order for it.
#
# Safety:
#   - PORT is the paper port 7497, and cell 1 refuses to continue unless every
#     managed account is a paper account (IBKR paper ids start with "DU").
#   - Orders are LIMIT, DAY, one contract each, priced at the option's last
#     hourly midpoint, so nothing can cross a wide weekend/open spread at market.
#   - Cell 5 cancels the orders this script placed; skip it to leave them working.
#
# Run this cell ONCE per kernel: re-running it opens a second connection on the
# same client id while the first is still open, and TWS then misroutes replies.
# ============================================================================
import time
import pandas as pd

from portutils.ingestion import ibkr_requests as ib

# Order harnesses are human-driven research runs, so they use the research
# client id 141, distinct from the live pipeline (151) and the debug harness (161).
CLIENT_ID = 141
# Paper trading port. 7496 is the live account and is never used here.
PORT = 7497

# Near-the-money put about three months out: the same expiry search as the
# probe, with the strike target at spot instead of 0.90x spot.
TARGET_MONEYNESS = 1.00
TARGET_DAYS = 90
# "at_least": the soonest expiry at least TARGET_DAYS out, so the hedge is never
# shorter than planned. "nearest" (the first run's rule) picked an 82-day SPY expiry.
EXPIRY_RULE = "at_least"
# One contract per underlying: 100 shares of exposure, enough to prove the path.
QUANTITY = 1

app = ib.IBApp()
ib.connect_ib(app, port=PORT, client_id=CLIENT_ID)
print("1. connected:", app.isConnected())

# managedAccounts arrives just after the handshake; give it a moment so the
# guard below checks real account ids rather than an empty list.
deadline = time.time() + 5
while not app.managed_accounts and time.time() < deadline:
    time.sleep(0.1)
print("1. accounts:", app.managed_accounts)
# Hard stop unless every account on this connection is a paper account. An
# empty list also fails: if we cannot see the account, we do not trade on it.
if not app.managed_accounts or not all(a.startswith("DU") for a in app.managed_accounts):
    ib.disconnect_ib(app)
    raise SystemExit("1. not a paper account (expected DU...), disconnected without ordering")


# %% 2. Helpers: spot, chain row and nearest listed put
# 2. Helpers: spot, chain row and nearest listed put
#
# Only the underlying's spot helper lives here. The chain-row pick, the
# candidate search and the option pricing moved into portutils on 2026-12-06
# (ib.select_chain_row, ib.find_listed_option, ib.last_option_price) so the
# console (10-03) can call them; their rationale comments moved with them.
# The chain lists are unions across listings, so candidates are tried fully
# specified, closest first. Running this cell sends nothing to TWS.
def last_close(contract_obj):
    """Most recent daily close (TRADES, then MIDPOINT if no trades printed)."""
    # Options and indices can have no printed trade on a quiet day, so fall
    # back to MIDPOINT before giving up.
    for what in ("TRADES", "MIDPOINT"):
        try:
            bars = ib.get_historical_bars(app, contract_obj, "5 D", "1 day", what_to_show=what)
        except Exception as exc:  # a refusal here should not stop the run
            print(f"  bars ({what}) failed: {exc}")
            continue
        if bars:
            return float(bars[-1]["close"])
    return None


# %% 3. Resolve the near-the-money SPY and SMH puts and price them
# 3. Resolve the near-the-money SPY and SMH puts and price them
#
# Per underlying: spot from the last daily close, the chain, then the nearest
# listed put. The limit price is the put's last hourly midpoint
# (ib.last_option_price), rounded to the option tick (0.01 for these premiums); with no price at
# all the order is skipped.
picked = {}
rows_out = []
for symbol in ("SPY", "SMH"):
    spot = last_close(ib.contract(symbol))
    if spot is None:
        print(f"3. {symbol}: no spot price, skipped")
        continue
    try:
        # SPY also lists the non-standard 2SPY and B1SPY classes; name the class
        # explicitly so the order goes on the standard series.
        row = ib.select_chain_row(ib.get_option_chain(app, symbol), symbol, "SMART")
    except Exception as exc:
        print(f"3. {symbol}: chain failed: {exc}")
        continue
    found, tried = ib.find_listed_option(app, symbol, row, TARGET_MONEYNESS * spot,
                                         TARGET_DAYS, right="P", expiry_rule=EXPIRY_RULE)
    if found is None:
        print(f"3. {symbol}: no listed put among {tried} candidates near "
              f"{TARGET_MONEYNESS:.2f}x / {TARGET_DAYS}d ({EXPIRY_RULE})")
        continue
    c = found.contract
    premium = ib.last_option_price(app, c)
    if premium is None or premium <= 0:
        print(f"3. {symbol}: no price history for {c.localSymbol}, skipped")
        continue
    # Round to a cent; options above $3 can carry a 0.05 tick on some venues,
    # but SMART routes these penny-pilot names at 0.01.
    limit = round(premium, 2)
    picked[symbol] = (c, limit)
    rows_out.append({
        "underlying": symbol, "spot": round(spot, 2), "expiry": c.lastTradeDateOrContractMonth,
        "strike": c.strike, "moneyness": round(c.strike / spot, 3),
        "localSymbol": c.localSymbol, "conId": c.conId, "limit": limit,
        "cost_usd": round(limit * float(c.multiplier or 100) * QUANTITY, 2),
    })

print("\n=== 3. Puts to buy ===")
print(pd.DataFrame(rows_out).to_string(index=False) if rows_out else "none resolved")


# %% 4. Place the BUY limit orders (paper)
# 4. Place the BUY limit orders (paper)
#
# Sends one BUY LMT DAY order per resolved put through OrderApp.place_order,
# using the resolved contract itself (conId set), so TWS cannot re-resolve the
# description to a different listing. Outside market hours TWS holds them as
# PreSubmitted until the open.
placed = {}
if not picked:
    print("4. nothing resolved in cell 3, so no orders placed")
else:
    trader = ib.OrderApp(app)
    for symbol, (c, limit) in picked.items():
        order = ib.limit_order("BUY", QUANTITY, limit)
        placed[symbol] = trader.place_order(c, order)
        print(f"4. {symbol}: BUY {QUANTITY} {c.localSymbol} LMT {limit} -> orderId {placed[symbol]}")
    # Give TWS a few seconds to answer with orderStatus / openOrder callbacks.
    time.sleep(5)
    print("\n=== 4. Order status ===")
    print(ib.get_open_orders_data(app, timeout=10).to_string(index=False))


# %% 5. Cancel the orders placed above (optional)
# 5. Cancel the orders placed above (optional)
#
# Skip this cell to leave the orders working at the open.
if not placed:
    print("5. no orders placed in cell 4, nothing to cancel")
else:
    for symbol, order_id in placed.items():
        ib.cancel_order(app, order_id)
        print(f"5. {symbol}: cancel sent for orderId {order_id}")


# %% 6. Disconnect
# 6. Disconnect
ib.disconnect_ib(app)
print("6. disconnected")
