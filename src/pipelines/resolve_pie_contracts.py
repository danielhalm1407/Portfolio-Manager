"""RESOLVE PIE CONTRACTS (plan 10-08) — map each Trading 212 ticker to ONE IBKR listing.

WHY THIS EXISTS
---------------
The pie's tickers are Trading 212's symbols for mostly London- or Xetra-listed UCITS ETFs. A
bare ticker sent to IBKR goes to STK / SMART / USD, which for a European ETF either fails to
resolve or resolves to a different instrument that shares the symbol. Each ticker is therefore
tried against the listings it could be, in order, with ``resolve_contract`` (which insists on
EXACTLY one match), and the first unique match is written to ``config/contract_map.yaml``.
``suggest_orders.py`` merges that file into ``live_trading.contract_overrides``.

A ticker that resolves nowhere is listed and left OUT of the map: suggest_orders then reports
it as "SKIP no mark" rather than routing an order to a guess.

Run with paper TWS open:  python src/pipelines/resolve_pie_contracts.py
"""

from __future__ import annotations

import pathlib
import sys

import yaml

REPO = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())
sys.path.insert(0, str(REPO / "src"))

from portutils.console.targets import load_target_books  # noqa: E402
from portutils.ingestion import ibkr_requests as ib       # noqa: E402

MAP_PATH = REPO / "config" / "contract_map.yaml"
# Listings to try, in order: London ETF segment in GBP first (the pie is a GBP account),
# then London in USD, then the London main market, then Xetra / German venues in EUR.
# SMART routing with the listing named as primary exchange, the form that avoided IB warning
# 10311 on the CSPX line (see contract_overrides in config/settings.yaml).
CANDIDATES = [("LSEETF", "GBP"), ("LSEETF", "USD"), ("LSE", "GBP"), ("LSE", "USD"),
              ("IBIS2", "EUR"), ("IBIS", "EUR"), ("GETTEX", "EUR"), ("AEB", "EUR"),
              ("SBF", "EUR"), ("BVME.ETF", "EUR")]


def resolve(app, ticker):
    # ============================================================================
    # FIRST UNIQUE LISTING for one ticker, or (None, reasons). A held position's conId,
    # when there is one, wins outright: it is the listing IBKR already says we own.
    # ============================================================================
    reasons = []
    for primary, ccy in CANDIDATES:
        spec = ib.contract(ticker, sec_type="STK", exchange="SMART", currency=ccy,
                           primary_exchange=primary)
        try:
            d = ib.resolve_contract(app, spec, timeout=6)
        except (LookupError, RuntimeError, TimeoutError) as exc:
            reasons.append(f"{primary}/{ccy}: {str(exc)[:60]}")
            continue
        c = d.contract
        return {"sec_type": "STK", "exchange": "SMART", "primary_exchange": primary,
                "currency": ccy, "con_id": int(c.conId), "long_name": d.longName,
                # 100 for a line quoted in pence (GBp): its prices must be divided by this.
                "price_magnifier": int(getattr(d, "priceMagnifier", 1) or 1)}, reasons
    return None, reasons


def main():
    book = next(iter(load_target_books(REPO / "config" / "target_books.yaml").values()))
    existing = yaml.safe_load(MAP_PATH.read_text(encoding="utf-8")) if MAP_PATH.exists() else {}
    mapped = dict((existing or {}).get("contracts") or {})
    app = ib.IBApp()
    app.start(client_id=154)
    missing = {}
    try:
        for ticker in book["pie"]:
            if ticker in mapped and "price_magnifier" in mapped[ticker]:
                continue
            if ticker in mapped:
                # Mapped before the magnifier was recorded: look it up by conId only.
                spec = ib.contract(ticker, exchange="SMART",
                                   currency=mapped[ticker]["currency"],
                                   primary_exchange=mapped[ticker]["primary_exchange"],
                                   con_id=mapped[ticker]["con_id"])
                d = ib.resolve_contract(app, spec, timeout=6)
                mapped[ticker]["price_magnifier"] = int(getattr(d, "priceMagnifier", 1) or 1)
                continue
            found, reasons = resolve(app, ticker)
            if found:
                mapped[ticker] = found
                print(f"{ticker:6s} -> {found['primary_exchange']}/{found['currency']} "
                      f"conId {found['con_id']}  {found['long_name']}")
            else:
                missing[ticker] = reasons
                print(f"{ticker:6s} -> NOT RESOLVED")
    finally:
        ib.disconnect_ib(app)
    header = ("# MACHINE-WRITTEN by src/pipelines/resolve_pie_contracts.py (plan 10-08).\n"
              "# Trading 212 ticker -> the one IBKR listing it trades on. Hand edits are kept:\n"
              "# a ticker already here is never re-resolved. Delete a line to resolve it again.\n")
    MAP_PATH.write_text(header + yaml.safe_dump({"contracts": mapped, "unresolved": sorted(missing)},
                                                sort_keys=True), encoding="utf-8")
    print(f"\n{len(mapped)} mapped, {len(missing)} unresolved: {sorted(missing)}")


if __name__ == "__main__":
    main()
