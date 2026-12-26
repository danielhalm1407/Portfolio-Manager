# `research/` — narrative in, tilts out

The human-readable half of the project. Where [`src/portutils/`](../src/portutils/) holds executable logic and
[`src/pipelines/`](../src/pipelines/) runs it, this folder holds **reasoning**: what the market is saying,
what that implies, and how much conviction it deserves.

## The intended flow

```
market commentary            data/raw/commentary/   ← scrape_commentary.py
  ▼
theme brief                  research/themes/       ← source, narrative, scored tilt, confidence, horizon
  ▼
conviction write-up          research/conviction/   ← deeper fundamental work on one name or sector
  ▼
target weights               config/asset_universe.yaml
  ▼
the execution stack                                 ← EXECUTION_STACK.md
```

**Current state, stated plainly:** `themes/` holds the study `hedge_sleeves.py` and, from 2026-12-13, a hand-written set of theme briefs under one hub, [`themes/current-view.md`](themes/current-view.md), built from podcast transcripts that [`ingest_podcasts.py`](../src/pipelines/ingest_podcasts.py) pulls into `data/raw/commentary/`. `archive/` is empty, and `conviction/` has not been created yet. The automated scorer ([`theme_scan.py`](../src/pipelines/theme_scan.py)) is still a stub.

## Format rules

From [`CLAUDE.md`](CLAUDE.md), which is the authority:

- every theme brief carries **source, narrative summary, scored tilt, confidence level, time
  horizon** — a tilt without a confidence and a horizon cannot be acted on or reviewed later;
- superseded research moves to `archive/` with a `YYYY-MM-DD` prefix; it is **never deleted**,
  because being wrong is the useful part of a research record;
- conviction write-ups belong in `conviction/`, not `themes/`.

## The studies that live here

Ad-hoc `# %%` cell scripts — exploratory, run by hand, each with a companion write-up:

| script | question it answers | write-up |
|---|---|---|
| [`check_existing_port.py`](check_existing_port.py) | What is the realised/unrealised P&L of every holding in the paper account, using broker data rather than simulated fills? | [check_existing_port.md](check_existing_port.md) |
| [`rebalancing/rebalance_realisation.py`](rebalancing/rebalance_realisation.py) | How does rebalancing itself generate realised P&L? | [rebalancing/rebalance_realisation.md](rebalancing/rebalance_realisation.md) |
| [`themes/hedge_sleeves.py`](themes/hedge_sleeves.py) | Which sleeves of the capital-efficient book made its return this year, and which took it away? | [themes/hedge_sleeves.md](themes/hedge_sleeves.md) |
| [`put_option_hedging/option_ladder_prices_probe.py`](put_option_hedging/option_ladder_prices_probe.py) | Does the synthetic vol surface plus a European put price a sane strike ladder on the real SPY path? | [put_option_hedging/option_ladder_prices_probe.md](put_option_hedging/option_ladder_prices_probe.md) |
| [`put_option_hedging/option_hedge_structures_probe.py`](put_option_hedging/option_hedge_structures_probe.py) | Protective put, put spread and collar under one monetisation policy over the GFC, every fill marked | [put_option_hedging/option_hedge_structures_probe.md](put_option_hedging/option_hedge_structures_probe.md) |
| [`put_option_hedging/option_moneyness_optimisation.py`](put_option_hedging/option_moneyness_optimisation.py) | How far out of the money should the put be struck, scored on drawdown AND calm windows? | [put_option_hedging/option_moneyness_optimisation.md](put_option_hedging/option_moneyness_optimisation.md) |
| [`put_option_hedging/size_and_steps_comparison.py`](put_option_hedging/size_and_steps_comparison.py) | How large should the hedge be, should it be sold in steps, and does buying SPY with the proceeds help? | [put_option_hedging/put_hedging_v2_report.md](put_option_hedging/put_hedging_v2_report.md) |
| [`put_option_hedging/self_financing_restatement.py`](put_option_hedging/self_financing_restatement.py) | Which of the six assumptions changed since the first published hedge moved its results? | [put_option_hedging/option_moneyness_optimisation.md](put_option_hedging/option_moneyness_optimisation.md) |
| [`data_inspection/ibkr_option_contracts_probe.py`](data_inspection/ibkr_option_contracts_probe.py) | Which listed options (SPY, SMH, SPX, ES, NQ) can the paper account reach, and how? | [data_inspection/ibkr_options_probe.md](data_inspection/ibkr_options_probe.md) |
| [`put_option_hedging/synthetic_vs_listed_put_prices.py`](put_option_hedging/synthetic_vs_listed_put_prices.py) | Do our synthetic put prices move like real listed SPY, QQQ, SMH, ES and NQ puts in the November sell-off? | [data_inspection/ibkr_options_probe.md](data_inspection/ibkr_options_probe.md) |

### `hedge_sleeves.py` vs `rebalance_realisation.py`

The two scripts draw the same return-attribution chart and are easy to confuse. They answer
different questions:

| | [`themes/hedge_sleeves.py`](themes/hedge_sleeves.py) | [`rebalancing/rebalance_realisation.py`](rebalancing/rebalance_realisation.py) |
|---|---|---|
| question | which sleeves made the book's return? | what does rebalancing itself realise, and what does it cost? |
| book | the 12-ticker capital-efficient book, gross ~1.6 | SPY 60 / KMLM 40 (`spy_kmlm`) |
| data | live IBKR pull, needs TWS; writes `portfolio_prices.csv` | cached parquet in `data/processed/`, no TWS |
| weights | literals in the script (mirrored in `asset_universe.yaml`) | read from `config/asset_universe.yaml` |
| model | constant weights × returns: no units, no cost basis | fill-based `Book`: units, cost basis, trades, slippage |
| shows | cumulative contribution per sleeve | the same chart, then realised vs unrealised P&L, turnover, drift, slippage sweep |
| blind spot | constant weights mean rebalancing **daily**, so realised P&L and turnover are hidden | not a return-compounding backtester; no FX, dividends or financing |

In short: `hedge_sleeves.py` is the picture; `rebalance_realisation.py` shows what that picture
assumes. Its cells 3–4 rebuild the `hedge_sleeves.py` chart on purpose, so the two models can be
compared on one book. [`check_existing_port.py`](check_existing_port.py) asks the same realised-P&L
question of the real paper account.

These use `CLIENT_ID = 141` when they connect, distinct from the pipeline's 151 and the debug
harness's 161 — TWS misbehaves silently when two connections share an id.

Anything here that proves durable should be extracted into [`portutils/`](../src/portutils/) rather
than left in a cell script; that is how `Book` and the rebalance rules got their home.
