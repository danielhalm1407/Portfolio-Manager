# `pipelines/` — the runnable scripts

Workflow scripts with side effects: they connect, fetch, compute, write files and — for two of them
— place real orders. Each has its entry point behind `if __name__ == "__main__":`, so importing one
to reuse its functions never runs it.

Run by path, from the repo root:

```bash
python src/pipelines/<name>.py [--flags]
```

## The pipelines

| pipeline | what it does | broker? | doc |
|---|---|---|---|
| [`rebalance_live.py`](rebalance_live.py) | **The live constant-mix rebalancer.** The studied policy pointed at a real IBKR account. Dry run unless `--live`. | **places orders** | [rebalance_live.md](rebalance_live.md) |
| [`suggest_orders.py`](suggest_orders.py) | **The daily paper rebalance** to the target book (Trading 212 pie x 0.95 plus a quarterly put hedge). Writes `data/outputs/live/suggested_<date>.json` for the console panel; with `--send`, submits market orders active one hour after each market opens (`--now` for at once). Once a day, never doubled. Plans 10-08 / 10-09. | **places orders (paper)** | [app.md](../../app/app.md) |
| [`paper_order_log.py`](paper_order_log.py) | The paper account's append-only order log and daily book snapshot, in `data/processed/saved_portfolios/paper/`. | reads | [orders_fills_and_book.md](../portutils/portfolio/orders_fills_and_book.md) |
| [`resolve_pie_contracts.py`](resolve_pie_contracts.py) | Maps each Trading 212 pie ticker to one IBKR listing (and its pence magnifier) in `config/contract_map.yaml`. | reads | — |
| [`save_run_records.py`](save_run_records.py) | The one writer of the standard saved record set for a simulator run (plan 10-07). | offline | [orders_fills_and_book.md](../portutils/portfolio/orders_fills_and_book.md) |
| [`cancel_orders.py`](cancel_orders.py) | The undo. Cancel one order or everything on the account, across all client ids. | **cancels orders** | [cancel_orders.md](cancel_orders.md) |
| [`log_positions.py`](log_positions.py) | Daily position snapshot — the only permanent fix for TWS's ~7-day history ceiling. | reads | [log_positions.md](log_positions.md) |
| [`cache_prices.py`](cache_prices.py) | Caches a wide daily close-price panel to `data/processed/` for offline scenario work. | reads | — |
| [`build_price_store.py`](build_price_store.py) | **The shared price store.** Every ticker the project uses, as far back as IBKR and Yahoo serve it, in one Date x ticker parquet per source (`ibkr_close`, `yahoo_close`, `combined_close`, `source`) under `data/processed/price_store/`. Merge rule shared with the price packets (`portutils.ingestion.price_store`). | reads | [shared-price-store.md](../../.claude/plans/shared-price-store.md) |
| [`build_long_history.py`](build_long_history.py) | **SPY and implied volatility before IBKR.** SPY to 1885, VIX to 1986 and SPY and QQQ implied volatility before 2006, each traced back through the daily returns of the next source. Separate files in the price store's folder, with the source of every day, kept off git. | reads | [11-03-PLAN.md](../../.paul/phases/11-long-history-data/11-03-PLAN.md) |
| [`vol_mapping_check.py`](vol_mapping_check.py) | **Can VIX stand in for SPY's implied volatility?** Prices the published put hedges again from 2006 on VIX, mapped by a fit on the other half of the dates, and compares them with the published results. Runs nothing before 2006. | offline | [11-04-PLAN.md](../../.paul/phases/11-long-history-data/11-04-PLAN.md) |
| [`rebalance_study.py`](rebalance_study.py) | Rebalancing as the source of realised P&L — three books, one price panel. | offline | [research/rebalancing/rebalance_realisation.md](../../research/rebalancing/rebalance_realisation.md) |
| [`drawdown_rotation_sim.py`](drawdown_rotation_sim.py) | Scenario: what happens to realised vs unrealised P&L if the hedge is cut on a drawdown. | offline | — |
| [`ingest_podcasts.py`](ingest_podcasts.py) | Podcast transcripts for the theme scan, one Markdown file per episode in `data/raw/commentary/podcasts/<source>/` (gitignored). Sources, episode selection and transcript method order are set in `config/sources.yaml`: the feed's own transcript, then the show notes, then local Whisper on the MP3. Skips episodes already on disk; `--dry-run` lists what it would fetch. | web | [ingestion README](../portutils/ingestion/README.md#podcastspy-and-transcribepy) |
| [`sync_private_data.py`](sync_private_data.py) | **Transcripts on another computer.** Keeps `data/raw/commentary/` and `data/processed/commentary/` in step through the private repo `Portfolio-Manager-data`. Dry run unless `--apply`. | web | — |
| [`scrape_commentary.py`](scrape_commentary.py) | Scrapes Reuters commentary into `data/raw/commentary/`. | web | — |
| [`theme_scan.py`](theme_scan.py) | Extracts and scores themes from that commentary. | offline | — |
| [`daily_ingest.py`](daily_ingest.py) | Daily market data + commentary ingestion. | web | — |
| [`weekly_review.py`](weekly_review.py) | Generates the portfolio tilt report. | offline | — |

## Before running anything that trades

Read [EXECUTION_STACK.md](../../EXECUTION_STACK.md) first, and note the safety model:

- `rebalance_live.py` is a **dry run by default**. `--live` is the opt-in, per invocation.
- `max_order_value` **rejects** an oversized order rather than clipping it — an order that big means
  something upstream is wrong, and trading a smaller amount would hide the fault while still acting
  on it.
- A symbol with an already-working order is **skipped**: the position is mid-flight, so no target
  computed from it is trustworthy, and re-running would double the exposure.
- Market orders cannot execute outside trading hours. `market_hours_note()` is a crude weekday/clock
  check, not a venue calendar — no holidays, no half-days.

To understand a rebalance rather than perform one, use the cell harness
[`orders/rebalance_live_debug.py`](../../orders/rebalance_live_debug.py), which imports this
pipeline's own functions instead of restating them.

## Outputs

`data/outputs/live/orders_*.csv` — one file per run, dry runs included (suffixed `_dryrun`), recording
what was intended **and what TWS actually said** about it.
