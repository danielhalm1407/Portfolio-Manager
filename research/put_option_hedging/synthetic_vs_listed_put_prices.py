# %% 1. Imports, parameters and connection
# 1. Imports, parameters and connection
#
# ============================================================================
# SYNTHETIC VERSUS LISTED PUT PRICES — SPY, QQQ and SMH (plan 13-04, Task 3),
# plus ES and NQ futures options (added 2026-12-07).
# Run cell by cell against PAPER TWS on 127.0.0.1:7497 with the API enabled.
# This script places NO orders and publishes nothing: it reads cached prices
# and implied vol, lists put contracts and pulls their historical bars.
#
# The question: every hedge result on the published pages prices SYNTHETIC
# puts (IBKR's real 30-day ATM implied vol as the base of a synthetic smirk,
# then Black-Scholes-Merton). Real SPY and SMH puts at IBKR spiked through
# November 2026. Would ours have spiked as much, and if not, is the gap the
# vol LEVEL we feed in or the surface SHAPE on top of it?
#
# What IBKR serves (measured 2026-12-06): option bars only from 2026-10-27,
# hourly or 4-hourly, whatever duration is asked; no daily option bars; no
# history for expired contracts. So the real side covers CURRENTLY LISTED
# contracts over about six weeks, which spans the November spike. The
# synthetic side covers the last year for the same strike and expiry.
#
# ES and NQ (measured 2026-12-07, US market hours): the CME lookups that went
# unanswered on 12-06 now resolve in under a second. The March 2027 ES and NQ
# puts have hourly MIDPOINT bars from 28 May 2026 (TRADES from late April to
# July, strike by strike), about seven months against the ETFs' six weeks, so
# they are the contracts here whose REAL price runs from calm well into the
# November spike. A strike listed later starts later: NQ 22750 (0.85x on
# 7 Dec) had bars only from 1 December. See
# research/data_inspection/ibkr_options_probe.md.
#
# Run this cell ONCE per kernel. Re-running it opens a second connection on
# the same client id while the first is still open, and TWS then misroutes
# replies. Run the last cell (disconnect) or restart the kernel first.
# ============================================================================
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portutils.analysis import put_price_check as ppc
from portutils.ingestion import ibkr_requests as ib
from portutils.viz import theme

# Research scripts connect as client 141, distinct from the live pipeline (151)
# and the debug harness (161): TWS misbehaves silently when two connections
# share an id.
CLIENT_ID = 141
# Paper trading port. This script never needs the live account.
PORT = 7497

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRICES = PROJECT_ROOT / "data" / "processed" / "prices_long_history.parquet"
IV = PROJECT_ROOT / "data" / "processed" / "iv_long_history.parquet"
OUT_DIR = PROJECT_ROOT / "data" / "processed"

SYMBOLS = ("SPY", "QQQ", "SMH")
# Strikes as a multiple of spot on the first day of the real window, so the
# contracts are the ones a holder would have bought as the November fall began.
MONEYNESS = (1.00, 0.90)
# Expiry: the soonest at least 90 days out (the study's ~63-bar tenor). A second,
# longer expiry (180 days) doubled the contracts without changing the reading
# (2026-12-06 run), so one expiry per strike is kept: two puts per symbol.
TARGET_DAYS = (90,)
# First day of real option bars at IBKR (measured 2026-12-06).
REAL_START = "2026-10-27"
# The November window the comparison reports on: the AI sell-off from just
# before the midterms (3 Nov) to the trough on 20 November.
NOV_START, NOV_END = "2026-10-30", "2026-11-20"

# Rates. The published study prices at a flat 0.02. The Fed funds target range
# has been 3.75-4.00% since 16 September 2026 (FOMC), so 0.0385 is the market
# rate now; both are shown in cell 7 because the rate moves a put's price.
RATE_STUDY = 0.02
RATE_NOW = 0.0385
# Continuous dividend yields, approximate trailing yields (an assumption, stated
# rather than fetched): SPY about 1.2%, QQQ about 0.6%, SMH about 0.4%.
DIV_YIELD = {"SPY": 0.012, "QQQ": 0.006, "SMH": 0.004}

# Futures options (added 2026-12-07). The underlying is the FUTURE the option
# exercises into, here the March 2027 quarterly, on CME, in the standard
# quarterly trading class (the chain also lists weeklies and end-of-month
# classes: E1A.., EW.., Q3A..). Multipliers: ES 50, NQ 20 USD per index point.
# No IBKR implied-vol history exists for a future in our caches, so each one
# borrows the 30-day ATM vol of the ETF on the same index (ES <- SPY,
# NQ <- QQQ): a stated proxy, close but not identical (index vs ETF vol).
FUTURES = {
    "ES": {"month": "202703", "trading_class": "ES", "iv_proxy": "SPY"},
    "NQ": {"month": "202703", "trading_class": "NQ", "iv_proxy": "QQQ"},
}
# Every underlying the cells below loop over: ETFs first, then futures.
UNDERLYINGS = SYMBOLS + tuple(FUTURES)


def carry(sym, rate):
    # The continuous yield fed to the pricer as div_yield. For an ETF it is the
    # dividend yield. For a FUTURE it equals the rate: a future costs nothing to
    # hold, so its risk-neutral drift is zero, and Black-Scholes with q = r is
    # exactly Black-76, the standard model for options on futures. The binomial
    # tree with q = r is the American version of the same thing.
    return rate if sym in FUTURES else DIV_YIELD[sym]


app = ib.IBApp()
# Mute the console lines for three EXPECTED codes (the request bookkeeping still runs):
#   200  "No security definition": the strike search trying strikes that are not listed for
#        that expiry, the expected guess-and-check (cell 3)
#   2188 "Up-to-the-second historical data requires additional subscription": an advisory that
#        tick-accurate history needs a paid feed; the hourly bars still arrive
#   366  "No historical data query found": a cancel sent after a request already finished
app.quiet_error_codes = {200, 2188, 366}
ib.connect_ib(app, port=PORT, client_id=CLIENT_ID)
print("1. connected:", app.isConnected())


# %% 2. Spot and ATM implied vol from the long caches
# 2. Spot and ATM implied vol from the long caches
#
# Both caches are IBKR historical-data pulls on the ETF itself: TRADES for the
# price and OPTION_IMPLIED_VOLATILITY for IBKR's 30-day ATM implied vol, daily.
# pipelines.extend_long_history appends new days; run it first if the last date
# printed here is stale. Suspect IV prints are FLAGGED, not dropped.
spot_all = pd.read_parquet(PRICES)
iv_all = pd.read_parquet(IV)
rows = []
flags = {}
for sym in SYMBOLS:
    s, v = spot_all[sym].dropna(), iv_all[sym].dropna()
    f = ppc.flag_iv_prints(v.loc["2025-11-01":])
    flags[sym] = f[f].index
    rows.append({"symbol": sym, "spot_last": s.index.max().date(), "iv_last": v.index.max().date(),
                 "spot": round(float(s.iloc[-1]), 2), "atm_iv": round(float(v.iloc[-1]), 3),
                 "flagged_iv_days": ", ".join(str(d.date()) for d in flags[sym]) or "none"})

# ES and NQ: no cache holds the futures, so their daily closes come from IBKR
# now (TRADES, one bar a day, the contract the option exercises into). They are
# joined onto the cached frames as new columns, and each borrows its proxy
# ETF's ATM vol (cell 1). A future that fails to resolve is skipped, and cell 3
# then skips it too.
fut_contract = {}
for sym, f in FUTURES.items():
    try:
        fut = ib.resolve_contract(app, ib.contract(
            sym, sec_type="FUT", exchange="CME",
            last_trade_date_or_contract_month=f["month"])).contract
        bars = ib.get_historical_bars(app, fut, "1 Y", "1 day", what_to_show="TRADES", timeout=60)
    except Exception as exc:  # one future failing must not stop the others
        print(f"2. {sym}: future not resolved or no bars: {exc}")
        continue
    close = ppc.daily_close_from_bars(bars).rename(sym)
    if close.empty:
        print(f"2. {sym}: {fut.localSymbol} returned no daily bars, skipped")
        continue
    fut_contract[sym] = fut
    # Outer join: the futures trade on days the ETF caches may not reach yet.
    spot_all = spot_all.join(close, how="outer")
    iv_all[sym] = iv_all[f["iv_proxy"]]
    flags[sym] = flags[f["iv_proxy"]]
    s = close.dropna()
    rows.append({"symbol": f"{sym} ({fut.localSymbol})", "spot_last": s.index.max().date(),
                 "iv_last": iv_all[sym].dropna().index.max().date(),
                 "spot": round(float(s.iloc[-1]), 2),
                 "atm_iv": round(float(iv_all[sym].dropna().iloc[-1]), 3),
                 "flagged_iv_days": f"as {f['iv_proxy']}"})
print("=== 2. Spot and ATM implied vol (ETFs from the caches, futures from IBKR) ===")
print(pd.DataFrame(rows).to_string(index=False))


# %% 3. Pick the listed puts
# 3. Pick the listed puts
#
# Per symbol: chain, then the standard trading class, then the nearest LISTED
# put at each moneyness (of spot on REAL_START) and each expiry target. The
# chain's strike list is a union across expiries, so ib.find_listed_option tries
# fully specified candidates closest first (12-02).
# Futures options are looked up against the future's conId (cell 2), on CME,
# as secType FOP in the standard quarterly class; the ETFs as OPT on SMART.
active = [s for s in UNDERLYINGS if s in SYMBOLS or s in fut_contract]
for sym in UNDERLYINGS:
    if sym not in active:
        print(f"3. {sym}: future not resolved in cell 2, so no {sym} puts are picked")
spot_at_start = {sym: float(spot_all[sym].loc[:REAL_START].dropna().iloc[-1]) for sym in active}
contracts = []
for sym in active:
    is_fut = sym in FUTURES
    try:
        if is_fut:
            cls = FUTURES[sym]["trading_class"]
            chain = ib.get_option_chain(app, sym, sec_type="FUT", con_id=fut_contract[sym].conId,
                                        fut_fop_exchange="CME", timeout=30)
            row = ib.select_chain_row(chain, cls, "CME")
        else:
            row = ib.select_chain_row(ib.get_option_chain(app, sym), sym, "SMART")
    except Exception as exc:  # one symbol failing must not stop the others
        print(f"3. {sym}: chain failed: {exc}")
        continue
    # The lookup arguments that differ between an ETF option and a futures option.
    where = (dict(sec_type="FOP", exchange="CME", trading_class=FUTURES[sym]["trading_class"])
             if is_fut else {})
    for days in TARGET_DAYS:
        for m in MONEYNESS:
            found, tried = ib.find_listed_option(app, sym, row, m * spot_at_start[sym], days,
                                                 right="P", expiry_rule="at_least", **where)
            if found is None:
                print(f"3. {sym} {m:.2f}x / >= {days}d: nothing listed among {tried} candidates")
                continue
            c = found.contract
            # A plain-English name for titles and tables, instead of the OCC code
            # ("SPY   270319P00770000"): underlying, strike, moneyness and expiry.
            expiry_txt = pd.Timestamp(c.lastTradeDateOrContractMonth).strftime("%d %b %Y")
            kind = "futures put" if is_fut else "put"
            spec = (f"{sym} {kind}, strike {c.strike:g} ({m:.2f}x spot on "
                    f"{pd.Timestamp(REAL_START):%d %b}), expiring {expiry_txt}")
            contracts.append({"spec": spec, "symbol": sym, "moneyness": m, "target_days": days,
                              "expiry": c.lastTradeDateOrContractMonth, "strike": c.strike,
                              "localSymbol": c.localSymbol, "conId": c.conId, "contract": c})
print("\n=== 3. Listed puts used ===")
print(pd.DataFrame(contracts).drop(columns="contract").to_string(index=False)
      if contracts else "none resolved")


# %% 4. Real hourly bars per contract, reduced to daily closes
# 4. Real hourly bars per contract, reduced to daily closes
#
# MIDPOINT is the main series (a thin option may not trade every hour; its
# quote midpoint always moves); TRADES is pulled beside it as a check. "1 Y" is
# asked for so a change in IBKR's coverage would show in the first-bar dates.
real = {}
cover = []
for k in contracts:
    for what in ("MIDPOINT", "TRADES"):
        try:
            bars = ib.get_historical_bars(app, k["contract"], "1 Y", "1 hour", what_to_show=what,
                                          timeout=60)
        except Exception as exc:
            print(f"4. {k['localSymbol']} {what}: failed: {exc}")
            bars = []
        daily = ppc.daily_close_from_bars(bars)
        real[(k["conId"], what)] = daily
        cover.append({"contract": k["localSymbol"], "basis": what, "bars": len(bars),
                      "first_day": daily.index.min().date() if len(daily) else None,
                      "last_day": daily.index.max().date() if len(daily) else None})
print("=== 4. Real bar coverage ===")
print(pd.DataFrame(cover).to_string(index=False) if cover else "no contracts from cell 3")
# Cache the daily closes for 10-05 and later runs (data/processed, new stamped file).
if real:
    stamp = pd.Timestamp.today().strftime("%Y%m%d")
    frame = pd.DataFrame({f"{c}_{w}": s for (c, w), s in real.items()})
    frame.to_parquet(OUT_DIR / f"listed_put_bars_{stamp}.parquet")
    print(f"4. cached {frame.shape[1]} series to listed_put_bars_{stamp}.parquet")


# %% 5. Synthetic price path for the same contracts over the last year
# 5. Synthetic price path for the same contracts over the last year
#
# Fixed strike and expiry, priced every day with the v2 pricer (the study's
# own): base = that day's ATM implied vol, moneyness measured against that day's
# spot. Far from expiry this is simply a longer-dated put on the same strike.
# Priced at both rates so cell 7 can show how much of a gap the rate explains.
# The study's pricer is European; listed puts are American, so the same vol is
# also priced on a binomial tree ("american" column) to show what early
# exercise adds. On the real side, the vol each real price implies is backed out
# with the AMERICAN tree, the footing the market prices on.
synth = {}
for k in contracts:
    sym = k["symbol"]
    s = spot_all[sym].loc["2025-12-01":].dropna()
    v = iv_all[sym].reindex(s.index)
    for label, rate in (("study", RATE_STUDY), ("now", RATE_NOW)):
        path = ppc.synthetic_put_path(
            s, v, k["strike"], pd.Timestamp(k["expiry"]), rate=rate, div_yield=carry(sym, rate))
        # American price at the same fed vol: same inputs, early exercise allowed.
        path["american"] = [ppc.american_put(float(s.loc[t]), k["strike"], r.tau, r.iv_fed,
                                             rate=rate, div_yield=carry(sym, rate))
                            if np.isfinite(r.iv_fed) else np.nan for t, r in path.iterrows()]
        synth[(k["conId"], label)] = path
    # The real price's own implied vol, every day IBKR has a bar, on the American tree.
    r_mid = real.get((k["conId"], "MIDPOINT"), pd.Series(dtype=float))
    path = synth[(k["conId"], "now")]
    k["iv_real"] = pd.Series({
        t: ppc.implied_vol_from_put(float(px), float(s.loc[t]), k["strike"],
                                    float(path.loc[t, "tau"]), rate=RATE_NOW,
                                    div_yield=carry(sym, RATE_NOW), american=True)
        for t, px in r_mid.items() if t in path.index}, dtype=float)
print("=== 5. Synthetic paths ===")
for k in contracts:
    p = synth[(k["conId"], "now")]["price"].dropna()
    a = synth[(k["conId"], "now")]["american"].dropna()
    print(f"  {k['spec']}: {len(p)} days, last {p.index.max().date()}: European {p.iloc[-1]:.2f}, "
          f"American {a.iloc[-1]:.2f}")


# %% 6. Charts: last year and last 3 months, synthetic against real
# 6. Charts: last year and last 3 months, synthetic against real
#
# One figure per contract and horizon, two panels sharing the date axis.
# Top: the put's price. Synthetic European (the study's pricer) and synthetic
# American (same vol, early exercise allowed) run the whole period; the real
# daily midpoint and trade closes overlay them where IBKR has bars (from
# 27 October). Bottom: three vols. IBKR's 30-day ATM implied vol (what the study
# feeds in), the vol our surface fed the pricer AT THIS STRIKE AND TENOR, and the
# vol the real price implies on the American tree. The shaded band is the
# November window the cell 7 table measures; dash-dot lines are IV prints cell 2
# flagged as suspect (e.g. SPY on 17 August).
def fig_compare(k, start, title_span):
    sym = k["symbol"]
    path = synth[(k["conId"], "now")].loc[start:]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38],
                        vertical_spacing=0.06,
                        subplot_titles=("Put Price (USD per Share or Index Point)", "Implied Volatility"))
    fig.add_trace(go.Scatter(x=path.index, y=path["price"], name="Synthetic, European (study)",
                             line=dict(color=theme.CATEGORICAL[0], width=2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=path.index, y=path["american"], name="Synthetic, American",
                             line=dict(color=theme.CATEGORICAL[0], width=1.4, dash="dot")),
                  row=1, col=1)
    for what, colour in (("MIDPOINT", theme.CATEGORICAL[1]), ("TRADES", theme.CATEGORICAL[3])):
        r = real.get((k["conId"], what), pd.Series(dtype=float)).loc[start:]
        if len(r):
            fig.add_trace(go.Scatter(x=r.index, y=r, name=f"Real, daily {what.lower()} close",
                                     mode="lines+markers", line=dict(color=colour, width=1.5)),
                          row=1, col=1)
    # The vols: what IBKR reports, what we fed, what the real price implies.
    atm = iv_all[sym].loc[start:]
    fig.add_trace(go.Scatter(x=atm.index, y=atm, name="IBKR 30-day ATM IV (input)",
                             line=dict(color=theme.MUTED, width=1.4)), row=2, col=1)
    fig.add_trace(go.Scatter(x=path.index, y=path["iv_fed"], name="IV fed at this strike",
                             line=dict(color=theme.CATEGORICAL[0], width=1.6)), row=2, col=1)
    ivr = k["iv_real"].loc[start:]
    if len(ivr):
        fig.add_trace(go.Scatter(x=ivr.index, y=ivr, name="IV implied by real price (American)",
                                 mode="lines+markers", line=dict(color=theme.CATEGORICAL[1],
                                                                 width=1.5)), row=2, col=1)
    # The November window, labelled so the band explains itself.
    fig.add_vrect(x0=NOV_START, x1=NOV_END, fillcolor=theme.MUTED, opacity=0.15, line_width=0,
                  annotation_text="Nov window (cell 7)", annotation_position="top left",
                  annotation_font=dict(color="#ffffff", size=10))
    for d in flags[sym]:
        if d >= pd.Timestamp(start):
            # Line and label drawn separately: plotly's add_vline cannot place its own annotation
            # on a date axis (it averages the x values, which fails for Timestamps).
            fig.add_vline(x=d, line=dict(color=theme.MUTED, dash="dashdot"))
            fig.add_annotation(x=d, y=1.0, xref="x", yref="paper", text="flagged IV print",
                               showarrow=False, xanchor="left", yanchor="bottom",
                               font=dict(color="#ffffff", size=10))
    fig.update_layout(title=f"{k['spec']}: Synthetic against Real, {title_span}", height=720)
    theme.apply_export_theme(fig)
    return fig


three_months_ago = (pd.Timestamp.today() - pd.DateOffset(months=3)).strftime("%Y-%m-%d")
if not contracts:
    print("6. no contracts resolved in cell 3, so no charts")
for k in contracts:
    fig_compare(k, "2025-12-01", "Last Year").show()
    fig_compare(k, three_months_ago, "Last 3 Months").show()


# %% 7. Table: November change, level gap, and implied vol real against fed
# 7. Table: November change, level gap, and implied vol real against fed
#
# Per contract, over the November window: real and synthetic prices at both
# ends and their change; the ratio of synthetic to real at the end; and three
# vols at the end date: the raw ATM vol IBKR reports, the vol our surface fed the
# pricer at this strike, and the vol backed out of the REAL price. If backed-out
# vol is close to the ATM vol but far from the fed vol, the surface SHAPE is the
# gap; if it is far from both, the LEVEL is.
out = []
for k in contracts:
    sym = k["symbol"]
    r = real.get((k["conId"], "MIDPOINT"), pd.Series(dtype=float))
    for label in ("study", "now"):
        syn = synth[(k["conId"], label)]
        wr = ppc.window_change(r, NOV_START, NOV_END)
        ws = ppc.window_change(syn["price"], NOV_START, NOV_END)
        end = wr["end_date"] or ws["end_date"]
        rate = RATE_STUDY if label == "study" else RATE_NOW
        backed = backed_eu = np.nan
        if end is not None and end in r.index and end in syn.index:
            args = (float(r.loc[end]), float(spot_all[sym].loc[end]), k["strike"],
                    float(syn.loc[end, "tau"]))
            # American first: the footing the market prices on. The European figure is kept
            # beside it to show how far the exercise right moves an in-the-money put's vol.
            backed = ppc.implied_vol_from_put(*args, rate=rate, div_yield=carry(sym, rate),
                                              american=True)
            backed_eu = ppc.implied_vol_from_put(*args, rate=rate, div_yield=carry(sym, rate))
        out.append({
            "contract": k["spec"], "rate": label,
            "dates": f"{wr['start_date'].date() if wr['start_date'] is not None else '-'} -> "
                     f"{wr['end_date'].date() if wr['end_date'] is not None else '-'}",
            "real_start": round(wr["start"], 2), "real_end": round(wr["end"], 2),
            "real_chg": f"{wr['change']:+.0%}" if np.isfinite(wr["change"]) else "-",
            "syn_start": round(ws["start"], 2), "syn_end": round(ws["end"], 2),
            "syn_chg": f"{ws['change']:+.0%}" if np.isfinite(ws["change"]) else "-",
            "syn/real_end": round(ws["end"] / wr["end"], 2) if wr["end"] else np.nan,
            "atm_iv": round(float(iv_all[sym].get(end, np.nan)), 3) if end is not None else np.nan,
            "iv_fed": round(float(syn["iv_fed"].get(end, np.nan)), 3) if end is not None else np.nan,
            "iv_real": round(backed, 3) if np.isfinite(backed) else np.nan,
            "iv_real_eu": round(backed_eu, 3) if np.isfinite(backed_eu) else np.nan,
        })
print("=== 7. November window: real against synthetic ===")
print(pd.DataFrame(out).to_string(index=False) if out else "no contracts from cell 3")


# %% 8. Reading the result
# 8. Reading the result
#
# A plain printed summary per symbol, then the caveats that bound it.
if out:
    t = pd.DataFrame(out)
    t = t[t["rate"] == "now"]
    for _, r in t.iterrows():
        gap = r["iv_real"] - r["iv_fed"] if np.isfinite(r["iv_real"]) else np.nan
        print(f"8. {r['contract']}: real {r['real_chg']} against synthetic {r['syn_chg']} over "
              f"{r['dates']}; at the end synthetic/real = {r['syn/real_end']}, "
              f"backed-out real IV {r['iv_real']} against fed {r['iv_fed']} "
              f"(ATM {r['atm_iv']}, gap {gap:+.3f})")
else:
    print("8. nothing to read: no contracts resolved in cell 3")
print("\n8. Caveats: listed equity options are American and the study's pricer is European; "
      "iv_real is backed out on an American tree, so the vol comparison is like for like, while "
      "the price comparison shows both; rate and dividend yield are stated assumptions (cell 1); MIDPOINT is "
      "the quote midpoint, not a traded price; real ETF option bars start on 2026-10-27, so the "
      "last year is synthetic only before then (ES futures puts reach back to May 2026); ES and "
      "NQ are priced as Black-76 (carry = rate) on their proxy ETF's ATM vol, SPY and QQQ "
      "(cell 1), so their fed vol is the ETF's, not the index's own.")


# %% 9. Disconnect
# 9. Disconnect
ib.disconnect_ib(app)
print("9. disconnected")
