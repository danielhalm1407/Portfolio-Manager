"""
BLOTTER — what a simulated option strategy held and traded, read back from its fills.

WHY THIS MODULE EXISTS (2026-12-23)
-----------------------------------
``PortfolioSimulator.blotter()`` lists fills, and ``scoring.classify_option_events`` names what each
day was (open, roll, step, monetise). Neither says what was still HELD afterwards, or puts the
trade beside the drawdown and the multiple that caused it. Each figure was left to work that out
for itself, so new pages kept shipping with less detail than old ones. Positions and the readable
trade log are therefore built here once, for the hovers, the published tables and the saved CSVs.

THE FILLS ARE THE SOURCE OF TRUTH, as in ``portfolio/run_records.py``: nothing here asks the rule
what it thinks it holds. The rule's per-day read-outs (drawdown, multiple, iv) are only joined on.

Pure: no IO, no simulator, no plotting.
"""

import re

import numpy as np
import pandas as pd

from ..portfolio.book import Position
from .scoring import classify_option_events, is_option_symbol

# "SPY P 625.94 @b63" -> right, strike, expiry bar. The format is OptionLeg.symbol's.
_LEG = re.compile(r" ([PC]) ([\d.]+) @b(\d+)$")


def leg_terms(symbol):
    """``(right, strike, expiry_bar)`` of an option symbol, or None for anything else."""
    hit = _LEG.search(symbol)
    return None if hit is None else (hit.group(1), float(hit.group(2)), int(hit.group(3)))


def positions(blotter, underlying, index=None):
    """Holdings AFTER each day's fills: ``units`` of the underlying, ``contracts`` of options net of
    any short legs, with ``units_traded`` and ``contracts_traded`` on the day. On ``index`` when given, else trade days only.
    """
    blot = blotter.assign(ts=pd.to_datetime(blotter["ts"]),
                          signed=blotter["side"] * blotter["qty"])
    option = blot["symbol"].apply(is_option_symbol, underlying=underlying)
    # Summed per day first: a roll sells one leg and buys another at the same timestamp.
    traded = pd.DataFrame({
        "units_traded": blot[blot["symbol"] == underlying].groupby("ts")["signed"].sum(),
        "contracts_traded": blot[option].groupby("ts")["signed"].sum()}).fillna(0.0).sort_index()
    out = pd.DataFrame({"units": traded["units_traded"].cumsum(),
                        "contracts": traded["contracts_traded"].cumsum(),
                        "units_traded": traded["units_traded"],
                        "contracts_traded": traded["contracts_traded"]})
    # Selling in slices leaves float dust, which would print as "-0.00 contracts held".
    out["contracts"] = out["contracts"].where(out["contracts"].abs() > 1e-9, 0.0)
    if index is not None:
        full = out.reindex(pd.DatetimeIndex(index))
        full[["units", "contracts"]] = full[["units", "contracts"]].ffill().fillna(0.0)
        both = ["units_traded", "contracts_traded"]
        full[both] = full[both].fillna(0.0)
        return full
    return out


def realised_gains(blotter, underlying):
    """Profit banked on each trade day at average cost, as columns ``underlying`` and ``options``.

    Through the same ``Position`` the simulator and the live book use. A sale for more than its
    replacement costs releases cash without necessarily making a profit: the profit is the sale
    against what THAT option cost, bid/ask included.
    """
    held, rows = {}, []
    for f in blotter.itertuples():
        gain = held.setdefault(f.symbol, Position(f.symbol)).apply_fill(f)
        rows.append((pd.Timestamp(f.ts), "underlying" if f.symbol == underlying else "options", gain))
    out = pd.DataFrame(rows, columns=["ts", "leg", "gain"])
    return (out.pivot_table(index="ts", columns="leg", values="gain", aggfunc="sum")
            .reindex(columns=["underlying", "options"]).fillna(0.0).astype(float))


def cost_basis(series, blotter, underlying):
    """What each unit of the underlying still held has cost, net of cash, on every day (2026-12-24).

    ``basis`` = (starting capital - cash in hand) / units held. It is the price of the underlying at
    which the portfolio is worth exactly what it started with, counting any options held as nothing.
    Premium therefore raises it, and money taken from options lowers it, whether that money buys
    units or stays in cash. With no cash it is the lecture's "effective basis": capital / units.

    Returns ``basis``, ``units`` and ``cash`` per day, in the units of ``series``.
    """
    capital = float(series["equity"].astype(float).iloc[0])
    spent = blotter.assign(ts=pd.to_datetime(blotter["ts"])).groupby("ts")["notional"].sum()
    cash = capital - spent.cumsum().reindex(series.index, method="ffill").fillna(0.0)
    # Float dust, which would print as "-0.00".
    cash = cash.where(cash.abs() > 1e-9, 0.0)
    units = positions(blotter, underlying, index=series.index)["units"]
    return pd.DataFrame({"basis": (capital - cash) / units, "units": units, "cash": cash})


def trade_log(series, blotter, underlying, *, qty_digits=2):
    """One readable row per day the options traded: what happened, why, and what was left.

    ``series`` is ``build_series_frame``'s per-day frame. ``drawdown`` is the UNDERLYING's fall from
    the rule's reference high, the number the sale trigger tests, and ``multiple`` is the put's
    value over its cost on that day. Prices are the fills', so any bid/ask cost is in them.
    """
    events = classify_option_events(blotter, underlying)
    if not len(events):
        return pd.DataFrame()
    blot = blotter.assign(ts=pd.to_datetime(blotter["ts"]))
    held = positions(blotter, underlying)
    read = series.reindex(pd.DatetimeIndex(events["ts"]))

    def legs(ts, side):
        # "2.40 x 142.10 at 3.05": contracts, strike, price paid or received.
        day = blot[(blot["ts"] == ts) & (blot["side"] == side)]
        parts = [(leg_terms(r.symbol), r) for r in day.itertuples()]
        return ", ".join(f"{r.qty:.{qty_digits}f} x {t[1]:.2f} at {r.price:.2f}" for t, r in parts if t)

    column = lambda name: (pd.to_numeric(read[name], errors="coerce").to_numpy()  # noqa: E731
                           if name in read else np.full(len(events), np.nan))
    at = held.reindex(pd.DatetimeIndex(events["ts"]))
    return pd.DataFrame({
        "date": pd.DatetimeIndex(events["ts"]), "event": events["event"].to_numpy(),
        "underlying_price": column("spot"), "drawdown": column("drawdown"),
        "multiple": column("multiple"), "iv": column("iv"),
        "options_sold": [legs(pd.Timestamp(t), -1) for t in events["ts"]],
        "options_bought": [legs(pd.Timestamp(t), 1) for t in events["ts"]],
        "contracts_held": at["contracts"].to_numpy(),
        "units_traded": at["units_traded"].to_numpy(), "units_held": at["units"].to_numpy(),
        "equity": column("equity")})


def trade_date(day):
    """One date style for the trade heading, trigger reference and opening fill."""
    d = day.day
    suffix = "th" if 11 <= d <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d % 10, "th")
    return f"{d}{suffix} {day:%b %Y}"


def put_trade_details(series, blotter, underlying, threshold, thirds=False, *, guild_priced=None,
                      gate="IV ≤ 18%"):
    """Explain one long-put programme from actual fills. Each row feeds both table and marker.

    ``gate`` words the re-entry condition, for a run whose gate is not the 18% level: one text, or a series of texts by day where the level
    moves. Every line names ``underlying``, whose own fall is what the rule tested (2026-12-26)."""
    trades = trade_log(series, blotter, underlying, qty_digits=3 if guild_priced is not None else 2).set_index("date")
    fills = blotter[blotter.symbol != underlying].groupby("ts")
    gains = realised_gains(blotter, underlying)["options"]
    initial = series.equity.iloc[0]
    peak = series.spot.cummax()
    # The classroom swap has no expiry or replacement premium. The priced
    # version uses a real expiry and checks net cash, not the old put's profit.
    guild = guild_priced is not None
    if guild:
        prior_low = series.spot.cummin().shift()
        balance = cost_basis(series, blotter, underlying).cash
    reference = opened = flat = None
    rows = []
    for day, t in trades.iterrows():
        group = fills.get_group(day)
        sold, bought = group[group.side < 0], group[group.side > 0]
        bar = series.index.get_loc(day)
        price = t.underlying_price
        # Keep the reference in force BEFORE the trade. A partial sale changes
        # the next trigger but leaves the remaining puts' purchase cost intact.
        ref = reference if reference is not None else day
        anchor = series.spot.at[ref]
        depth = max(0., 1 - price / anchor)
        is_sale = t.event in ("STEP", "MONETISE")
        if guild:
            if t.event == "OPEN":
                reason = (f"Cover initial {underlying} at spot · one year" if guild_priced else
                          f"Cover initial {underlying} at spot · 2.5% of capital")
            elif t.event == "STEP":
                signal = "New closing low" if price < prior_low.at[day] else "Below last strike"
                reason = signal + (" · bid exceeds replacement ask" if guild_priced
                                   else " · reset strike at no cost")
            else:
                reason = "One-year put expired · no replacement"
        elif is_sale:
            reason = "Sell a third" if thirds else ("Lower strike" if t.event == "STEP" else "Sell all")
            reason += f" · fall ≥ {threshold:.0%}, exit ≥ cost"
            if thirds and t.contracts_held < 1e-9:
                reason += " · final third"
        elif t.event == "ROLL":
            reason = "Expiry · renew for 63 sessions"
        elif flat is not None:
            wait = bar - flat
            reason = f"Reopen after {wait} sessions · " + ("126-session limit" if wait >= 126
                                                        else gate if isinstance(gate, str) else gate[day])
        else:
            reason = f"First hedge after buying {underlying}"
        lines = [reason]
        if guild and t.event == "STEP":
            lines.append(f"{underlying} ${price:.2f} below ${anchor:.2f} strike set {trade_date(ref)}")
            if not guild_priced:
                lines.append(f"Intrinsic value ${anchor:.2f} − ${price:.2f} = ${anchor-price:.2f} per put")
            else:
                lines.append(f"Bid ${sold.price.iloc[0]:.3f} > ask ${bought.price.iloc[0]:.3f}")
        elif reference is not None and not guild:
            lines.append(f"{underlying} fall {depth:.1%} from ${anchor:.2f} on {trade_date(ref)}")
            if thirds and ref != opened:
                lines.append(f"Since purchase {trade_date(opened)} · {1-price/series.spot.at[opened]:.1%} fall")
        high = peak.at[day]
        lines += [f"{underlying} ${price:.2f} · {1-price/high:.1%} below peak ${high:.2f}",
                  f"Portfolio ${t.equity:.2f} ({t.equity/initial:.1%} of start) · IV {t.iv:.1%}"]
        # Option totals use full precision. Rounded unit prices are display only.
        def amount(x):
            return f"${x:.2f} ({100*x/initial:+.2f} pp)"

        def leg(f, action, spot):
            _, strike, expiry = leg_terms(f.symbol)
            lines.append(f"<b>{action}</b><br>{f.qty:.3f} × ${strike:.2f} strike ({strike/spot:.2f}× entry {underlying})")
            life = "no expiry" if guild_priced is False else f"{expiry-bar} sessions left"
            lines.append(f"@ ${f.price:.3f} = ${abs(f.notional):.2f} · {life}")

        gain = gains.at[day]
        net = -group.notional.sum()
        multiple = cost = 0.
        if len(sold):
            f = sold.iloc[0]
            leg(f, "Settled" if leg_terms(f.symbol)[2] == bar else "Sold", series.spot.at[opened])
            cost = -f.notional - gain
            # A free replacement has no meaningful return multiple.
            multiple = -f.notional / cost if cost > 0 else np.nan
            relative = f"{multiple:.2f}× cost" if cost > 0 else "zero entry cost"
            lines += [f"Proceeds {amount(-f.notional)} · {relative}",
                      f"Cost of sold puts ${cost:.2f} · bought {trade_date(opened)}",
                      f"Realised P&L {amount(gain)}"]
        if len(bought):
            f = bought.iloc[0]
            leg(f, {"STEP": "Replacement", "ROLL": "Renewed"}.get(t.event, "Bought"), price)
            lines.append(f"Premium {amount(-f.notional)}")
            opened = day
        if len(sold) and len(bought):
            lines.append(f"Net option cash {amount(net)}")
        if guild and t.event == "STEP" and not guild_priced:
            lines.append(f"Cash retained ${balance.at[day]:.2f} of ${initial_funding:.2f} premium")
            if t.units_traded == 0:
                lines.append(f"Proceeds held in cash · no {underlying} bought")
        if guild and t.event == "OPEN":
            initial_funding = -net
            lines.append(f"Initial {underlying} purchase ${t.units_traded*price:.2f}")
        elif abs(t.units_traded) > 1e-9:
            action = "Reinvested" if t.units_traded > 0 else f"Funded by selling {underlying}"
            lines.append(f"{action} {amount(abs(t.units_traded)*price)}")
        delta = group.side.dot(group.qty)
        lines += [f"Puts {t.contracts_held-delta:.3f} ({delta:+.3f}) → {t.contracts_held:.3f}",
                  f"{underlying} {t.units_held-t.units_traded:.3f} ({t.units_traded:+.3f}) → {t.units_held:.3f}",
                  f"{series.state.at[day]} · pp of initial ${initial:.2f}"]
        rows.append(dict(reason=reason, reference=ref, anchor=anchor, trigger_fall=depth,
                         market_peak=high, sold_cost=cost, exit_multiple=multiple,
                         realised=gain, option_cash=net, detail="<br>".join(lines)))
        if guild:
            # SPY bought at inception belongs to the initial allocation. Only
            # later purchases are funded by the proceeds of a swap or settlement.
            rows[-1].update(cash_held=balance.at[day],
                            reinvested=0. if t.event == "OPEN" else t.units_traded * price)
        reference = day if t.contracts_held > 1e-9 else None
        flat = bar if reference is None else None
    return trades.join(pd.DataFrame(rows, index=trades.index))
