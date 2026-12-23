# Shared price store: one date x ticker panel per source

## Goal

Every instrument the project uses gets its daily close in ONE place, `data/processed/price_store/`, as far back as each source serves it, so any portfolio, study or console view reads the same series instead of keeping its own copy.

## Layout

| File | Contents |
|---|---|
| `ibkr_close.parquet` | Date x ticker, IBKR daily TRADES close, split-adjusted, on Yahoo's quote units where the two overlap |
| `yahoo_close.parquet` | Date x ticker, Yahoo split-adjusted close (`period="max"`) |
| `combined_close.parquet` | IBKR where IBKR has a close and agrees with Yahoo (median gap under 1%), Yahoo on every other day |
| `source.parquet` | Date x ticker, `ibkr` / `yahoo` / empty: which source each combined close came from |
| `manifest.json` | Per ticker: IBKR listing (conId, exchange, currency), Yahoo symbol, first/last day per source, unit factor, agreement check, errors |

Raw pulls land append-only in `data/raw/market/price_store_<stamp>/{ibkr,yahoo}/<TICKER>.csv`.

## Universe

The union of: the personal-account instruments (price packet manifest), the Trading 212 pie (`config/contract_map.yaml`), every ticker in `config/asset_universe.yaml` (universe and portfolios), `config/console_portfolios.yaml` targets, and SMH / XLE from the long-history and energy studies.

## Steps

1. Move the unit-factor and agreement merge out of `cache_ibkr_personal.build_packets` into `src/portutils/ingestion/price_store.py`, and have `build_packets` call it, so the rule lives in one place.
2. Write `src/pipelines/build_price_store.py`: resolve the universe and each listing, pull IBKR (longest duration IBKR accepts) and Yahoo (`period="max"`), merge, write the four panels and the manifest.
3. Run it against paper TWS; verify the panels against the old packets on their overlap and refresh the coverage view.

## Scaling note

Parquet is columnar and stores each column's chunk separately, so a wide panel stays cheap to read column by column. Up to a few thousand tickers one wide file per source is fine. Past roughly 2,000-5,000 columns the file footer metadata and pandas' wide-frame overhead start to dominate; the switch then is to a long (tidy) table, `Date, ticker, close`, sorted by ticker and written with row groups (or partitioned by ticker's first letter), not to one file per ticker.

## Progress Log

| Date | Step | Status | Note |
|---|---|---|---|
| 2026-12-08 | Plan | done | User asked for one wide parquet per source, full history |
| 2026-12-08 | 1. Merge rule moved to `portutils.ingestion.price_store` | done | Packets rebuilt through it: all 161 files and the manifest byte-identical to before |
| 2026-12-08 | 2. `build_price_store.py` | done | 181-ticker universe; Yahoo `period="max"`, IBKR "25 Y" with shorter fallbacks |
| 2026-12-08 | 3. First pull | done | 178 tickers x 16,642 days, 1962 to 2026-12-08, about 14 MB for the four panels; 3 delisted tickers have no data anywhere (AIRC, ATVI, VWESQ) |
| 2026-12-08 | 3b. Data faults found and handled | done | Yahoo left BNKE.L's 80:1 split unadjusted; IBKR's pre-2005 AAPL bars miss a 2:1 split; IBKR's pre-2004 BARC is 100x; old Yahoo LSE data has one-day unit glitches (ULVR) |
| 2026-12-08 | 3c. IBKR older pages | done | All 53 tickers at the 25-year edge paged back (AAPL to 1980-12-12, AMAT to 1980-03-17); packets still byte-identical; store 15 MB |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-08 | Wide date x ticker parquet per source, not one file per ticker | User request; parquet reads columns independently, so width is cheap at this size |
| 2026-12-08 | The store adds a day-level check on top of the median check; the packets do not (`day_tolerance=None`) | Decades of overlap hide segment faults a median cannot see; the packets keep the 2026-12-07 rule so the personal replay does not move |
| 2026-12-08 | A disputed day goes to the source nearer the previous day's chosen close, not always to Yahoo | EQQQ's late-2014 Yahoo closes are the faulty side; IBKR-only days do not count as a reference because AAPL's holiday bar would flip the days after it |
| 2026-12-08 | Yahoo splits are tested against the price jump and applied only when the jump shows them | Yahoo usually pre-adjusts (US lines) but not always (BNKE.L); stock dividends under 3-for-2 are left alone because their jump cannot be told from the market |
| 2026-12-08 | One-day spikes are blanked in Yahoo, IBKR and the merged series, and counted in the manifest | A full reversal the next day is a bad print, not a market move; known multi-day faults (ULVR before 1999, SGLP 2012) are left and listed |
