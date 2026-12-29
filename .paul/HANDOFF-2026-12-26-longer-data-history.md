# Handoff: longer price and volatility history

> **Current plan:** [11-04-PLAN.md](phases/11-long-history-data/11-04-PLAN.md) has the data tasks. [11-03-PLAN.md](phases/11-long-history-data/11-03-PLAN.md) has the hedge test that follows. This file gives the context.

**Date:** 2026-12-26
**Status:** the free history is fetched, joined and tested. Nothing is committed. The volatility mapping, AC-2, passes narrowly: drawdowns carry over, small score differences do not. See 11-04.
**Not covered:** the look and text of the put-hedging pages, which stay in the original session.

## Why this work exists

The put-hedge study starts in 2006, because IBKR's implied volatility for SPY starts on 9 January 2006. Too much of its evidence on deep falls then comes from 2007 to 2009. Stepping down saves 4.7 points of bad drawdown over selling every put, and only about 1 without that crisis. Daniel wants a longer history behind the analysis, October 1987 included, and later regimes such as high-rate falls and financial crises.

## Where things are

| Item | Place |
|---|---|
| Joined series | `data/processed/price_store/long_history_close.parquet` |
| Source of every day | `data/processed/price_store/long_history_source.parquet` |
| Joins, checks between sources, suspect days | `data/processed/price_store/long_history_manifest.json` |
| Raw files | `data/raw/market/long_history_20261226_162105/` |
| Builder | `src/pipelines/build_long_history.py`. Run it without options to rebuild from the raw files, `--fetch` for a new pull |
| Joining rule | `src/portutils/ingestion/backfill.py`, tested in `tests/test_backfill.py` |
| List of sources | `Free market data sources` in the Obsidian vault, under Finance, Quant finance |

## What each series holds

| Series | From | Built from | Units |
|---|---|---|---|
| `SPY_LONG` | 17 Feb 1885 | Schwert to 2 Jul 1962, Yahoo's S&P 500 to 1993, then IBKR | Dollars |
| `VIX_LONG` | 2 Jan 1986 | VXO to 1990, then VIX | Points |
| `SPY_IV_LONG` | 2 Jan 1986 | `VIX_LONG` to 2006, then IBKR | Decimal |
| `QQQ_IV_LONG` | 2 Feb 2001 | VXN to 2006, then IBKR | Decimal |
| `SPX`, `VIX`, `VXO`, `VXN`, `SKEW`, `VIX3M`, `TBILL_3M` | Various | One index each | As quoted |

**The joining rule is Daniel's:** keep the newer source as it is, and trace back from its first day with the older source's daily returns. Keep the result as a separate instrument with its source clear.

## What was found

1. **No free volatility index starts before 1986.** NVIX, estimated from newspapers, reaches 1889, but is monthly and ends in March 2016. The high-rate falls of 1973 to 1974 and 1980 to 1982 therefore have no measured volatility.
2. **OpenBB does not serve VXO** without a free FRED key. Its VIX, VXN and SKEW equal Cboe's own files.
3. **The level of `SPY_IV_LONG` before 2006 rests on one day.** The ratio to VIX was 0.93 on that day, 0.88 over the year and 0.85 since. The early stretch may be about 5% too high.
4. **Each source has faults.** Yahoo's index has bad days before 1962. FRED's VXO runs a day late through most of February 1993. The builder's notes say which source is used where, and why.
5. **Suspect IBKR volatility days:** 11 for SPY and 7 for QQQ, such as QQQ at 126% on 30 November 2026 against about 30% for its index. Listed, not changed.
6. **`prices_long_history.parquet` starts with a wrong close,** 24.05 for 43.94 on 29 January 1993. The study is unaffected.
7. **The 18% re-entry level was rare in 1997 to 2002.** SPY's estimated volatility was at or below it on 10% of days, against 70% since 2006.
8. **October 1987 is beyond the pricing model.** Estimated volatility reached 141%, and the surface stops at 85%.

## Compared with the earlier work

| When | What was known | Now |
|---|---|---|
| 11-01, September | IBKR implied volatility from 2006, SPY from 1993 | Extended to 1986 and 1885 |
| 13-02.2, November | "Route C" planned VIX back to 1990 with a calibration. Never built | Data built, calibration still open |
| 14 November handoff | Three bad SPY volatility days. A scan of the full history was wanted | Scan done |
| 13-04, December | Modelled against listed puts, on a few 2026 contracts. IBKR keeps no history for expired options | Still the main gap. OptionsDX is the free route |

## Rules that hold

- **No strategy before 2006** until Daniel approves the written predictions in 11-03. It is the only unseen data of any length.
- **Never commit or publish `long_history_*` or `schwert*` files.** They are in `.gitignore`.
- **Leave other uncommitted work alone:** the scoring console, live files, Appendix D.2 and its data all sit in the same folder. Switch no branch, and do not commit unless asked.
- Daniel has no university access, so WRDS and OptionMetrics are out.

## How to start

Read 11-04, then the `put-hedge-strategy` and `strategy-simulation` skills. Python is `~/miniconda3/envs/venv-stats/python.exe` with `PYTHONPATH=".;src"`, `PYTHONIOENCODING=utf-8` and `OPENBLAS_NUM_THREADS=1`. Run `python -m pytest -q tests/test_backfill.py` as a first check, then begin AC-2.
