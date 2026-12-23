# IBKR options probes: what the paper account serves, and how real puts compare with ours

*Scripts: [`ibkr_option_contracts_probe.py`](ibkr_option_contracts_probe.py) (which contracts exist and how to reach them) and [`../put_option_hedging/synthetic_vs_listed_put_prices.py`](../put_option_hedging/synthetic_vs_listed_put_prices.py) (real prices of those contracts against the synthetic prices the hedge study uses). Both are `# %%` cell scripts, run cell by cell against paper TWS on port 7497 as client 141. Neither places orders. Last measured 2026-12-07, during US market hours.*

## Why these exist

Every put-hedge result on the published pages prices a synthetic put: IBKR's 30-day at-the-money implied vol as the base of a parametric smirk, then Black-Scholes. The live hedge in [`config/target_books.yaml`](../../config/target_books.yaml) buys real listed puts. The two probes connect the two. The first finds out which real contracts the account can see and how to ask for them. The second asks whether the synthetic price moves like the real one, and if not, whether the gap is the vol level fed in or the surface shape on top of it.

## The contracts probe

[`ibkr_option_contracts_probe.py`](ibkr_option_contracts_probe.py) walks one underlying of each kind through the same steps: option chain (`reqSecDefOptParams`), the standard trading class, then a fully specified lookup of the put nearest 0.90 times spot about three months out, and finally greeks on the SPY put.

| Underlying | Kind | Option secType / exchange | Standard class | Multiplier |
|---|---|---|---|---|
| SPY, QQQ, SMH | ETF | `OPT` / `SMART` | same as the symbol | 100 |
| SPX | index (`IND` on `CBOE`) | `OPT` / `SMART` | `SPX` (monthly), `SPXW` (weekly) | 100 |
| ES | future (`FUT` on `CME`) | `FOP` / `CME` | `ES` (quarterly) | 50 per point |
| NQ | future (`FUT` on `CME`) | `FOP` / `CME` | `NQ` (quarterly) | 20 per point |

Things the running TWS taught that no written source said:

- The chain's strike list is a union across every expiry, so an (expiry, strike) pair taken from it need not exist. Partial lookups (no strike) are unreliable on this account; fully specified ones answer within a second either way. So [`find_listed_option`](../../src/portutils/ingestion/ibkr_requests.py) tries candidates closest first and keeps the first that lists.
- SPY's chain also carries the non-standard `2SPY` and `B1SPY` series. Taking "the first row" once picked `2SPY`, so the class is always named.
- SPX options resolve on `SMART` and go unanswered on `CBOE`, while the index itself stays `IND` on `CBOE`.
- The ES chain lists 20 classes (quarterly `ES`, end-of-month `EW`, weekly `E1A`..`E5C` and `EW1`..`EW4`); NQ lists 8 (`NQ`, `Q3A`, `Q4B`, `QN1`..`QN4`, `QNE`). Each non-standard class carries only one to three expiries, so the quarterly class is the one with a three-month put.
- On 2026-12-06, a Sunday, every CME futures lookup (ES, NQ, MES) went unanswered with no error. On 2026-12-07, with markets open, ESH7, NQH7 and MESH7 each resolved in 0.3 to 1.7 seconds. Whether the silence was the weekend or a permission since granted is not known, so cell 5 stays wrapped and the later cells skip a future it could not resolve.
- Market data on this account is delayed (`reqMarketDataType(3)`), which is enough for greeks on the ETF puts. Delayed quotes for the ES and NQ puts did not arrive through the API, though their historical bars do.

## What price history IBKR serves for options

Measured 2026-12-07 for the March 2027 puts. Option bars come only as intraday bars (hourly or 4-hourly); daily option bars are refused (error 162, "No data of type EODChart"), and expired contracts have no history at all. Asking for "1 Y" returns whatever exists.

| Contract | MIDPOINT from | TRADES from |
|---|---|---|
| SPY, SMH puts | 26-27 Oct 2026 | 26 Oct to 5 Nov 2026 |
| QQQ puts | 26 Oct 2026 | 8 Sep 2026 |
| ES puts (7050, 7850) | 28 May 2026 | 27 Apr to 13 May 2026 |
| NQ puts (27000, 30000) | 28 May 2026 | 22 May to 8 Jul 2026 |
| NQ 22750 (0.85x on 7 Dec) | 1 Dec 2026 | 3 Dec 2026 |

Being in market hours did not lengthen the ETF history: midpoints still start in late October, about six weeks back. The futures options are the exception. Their history runs about seven months, from a calm market through the November sell-off, so ES and NQ give the longest real record of how a put behaves into a spike. A strike listed later starts later, as the NQ 22750 row shows.

## The synthetic-versus-listed comparison

[`synthetic_vs_listed_put_prices.py`](../put_option_hedging/synthetic_vs_listed_put_prices.py) takes two puts per underlying, struck at 1.00 and 0.90 times spot on 27 October 2026 and expiring on 19 March 2027, and compares three things over the November window (30 October to the trough on 20 November):

1. The real daily close: the last hourly MIDPOINT bar of each day, with TRADES beside it as a check.
2. The synthetic price from the study's own pricer ([`put_price_check.py`](../../src/portutils/analysis/put_price_check.py)): that day's ATM implied vol as the base, moneyness measured against that day's spot, European, plus the same vol on an American binomial tree.
3. The vol each real price implies, backed out on the American tree, against the vol the surface fed the pricer at that strike.

ES and NQ were added on 2026-12-07 with two differences from the ETFs. Their spot is the March 2027 future's own daily close, pulled from IBKR, because the options exercise into it. Their vol is borrowed from the ETF on the same index (ES from SPY, NQ from QQQ), because no cache holds an implied-vol series for a future. They are priced with the carry set equal to the rate, which turns Black-Scholes into Black-76, the standard model for options on futures.

### First reading, 2026-12-07 (rate 3.85%)

| Put | Real change | Synthetic change | Synthetic / real at trough | Real IV | Fed IV |
|---|---|---|---|---|---|
| SPY 0.90x (695) | +186% | +283% | 1.46 | 0.227 | 0.336 |
| ES 0.90x (7050) | +172% | +265% | 1.49 | 0.219 | 0.336 |
| QQQ 0.90x (650) | +168% | +267% | 1.02 | 0.269 | 0.288 |
| NQ 0.90x (27000) | +159% | +249% | 1.05 | 0.266 | 0.289 |
| SMH 0.90x (500) | +188% | +335% | 1.11 | 0.431 | 0.612 |
| SPY 1.00x (770) | +153% | +150% | 1.20 | | |
| ES 1.00x (7850) | +134% | +137% | 1.22 | | |

At the money, the synthetic price moves almost exactly like the real one (SPY and ES within three points). Ten percent out of the money, the synthetic put rises far more than the real one in every case, and by the trough it costs up to half as much again. The backed-out vols say why: at the trough the market priced the 0.90 strike at a vol well below what our surface fed in, about 11 points lower for SPY and ES and 18 for SMH, while QQQ and NQ were within two to three points. The surface adds its skew on top of a 30-day ATM vol that had already spiked; at four months to expiry the real market did not mark the wing up that far. So the synthetic study overstates what an out-of-the-money put pays in a sell-off like November's, most for SPY and SMH.

ES and NQ agree closely with SPY and QQQ, which is what should happen for options on the same index, and it supports using the ETF vol as their proxy.

The real IV of the 1.00 strikes is left blank on purpose. By 20 November those puts were deep in the money, where vega is tiny and the backed-out vol is not reliable (the script prints 0.12 to 0.14 for SPY and ES, and NaN where no vol reproduces the price).

### Caveats

- Rate and dividend yields are stated assumptions (cell 1 of the script), not fetched.
- MIDPOINT is the quote midpoint, not a traded price.
- ES and NQ use their ETF's 30-day ATM vol, so their fed vol is the ETF's, not the index's own.
- Listed equity and futures options are American and the study's pricer is European; the vol comparison is on the American tree, so it is like for like, while the price comparison shows both.
- One episode, five underlyings, two strikes each: a reading, not a calibration.

## Running them

Start paper TWS with the API enabled on 7497, then run the cells in order. Run each script's last cell (disconnect) or restart the kernel before connecting again, since both use client 141. The comparison script caches the real daily closes to `data/processed/listed_put_bars_<date>.parquet`.

## Where the live hedge picks its puts

The daily paper rebalance ([`suggest_orders.py`](../../src/pipelines/suggest_orders.py), `hedge_rows`) uses the same lookups: chain, standard class, then `find_listed_option` at 0.85 times spot on the first quarterly expiry more than 30 days out. It sizes by premium, 5% of net liquidation a year, which is 1.25% a quarter split SPY 1 : QQQ 2 : SMH 2, and prices each put from its last hourly MIDPOINT bar via `last_option_price`. On 7 December 2026 that bought SPY P610 x5, QQQ P545 x6 and SMH P360 x3, all expiring 19 March 2027.
