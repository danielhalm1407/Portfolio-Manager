# `hedge_sleeves.py`: return attribution for the capital-efficient book

A `# %%` cell script. It pulls a year of daily closes for twelve sleeves from IBKR TWS, holds a fixed weight vector against them and draws each sleeve's cumulative contribution to the portfolio return as a stacked chart. That chart is the picture the console's stacked view reproduces ([`app/pages/portfolio.py`](../../app/pages/portfolio.py), [`src/portutils/console/chart.py`](../../src/portutils/console/chart.py)).

It answers one question: **over this window, which sleeves made the book's return and which took it away?** It does not simulate trades, cash or costs. For that, see [`rebalancing/rebalance_realisation.md`](../rebalancing/rebalance_realisation.md).

## The book

Gross exposure is about **1.6×**: the weights sum past 1, so this is a levered book. The same vector is stored as the `hedge_sleeves` entry in [`config/asset_universe.yaml`](../../config/asset_universe.yaml), which the console and [`cache_prices.py`](../../src/pipelines/cache_prices.py) read. The script still has its own literals (cell 4), so **a weight change has to be made in both places**.

| sleeve | tickers | weight each | role |
|---|---|---|---|
| global equity ex-US | ACWX | 0.30 | core |
| semiconductors | FTXL | 0.30 | growth satellite |
| managed futures | KMLM | 0.30 | diversifier / crisis hedge |
| merger arbitrage | MNA | 0.20 | diversifier |
| reinsurance + financials | RNR, JPM | 0.10 | thematic sleeve |
| base metals | CPER, DBB | 0.05 | commodity sleeve |
| quality / EM income | DGRE, EQLT, DVYE, QDIV | 0.05 | income sleeve |

SPY is fetched too but carries no weight. It is only one of the six tickers whose rows must be complete (cell 3 drops a bar when any of SPY, ACWX, FTXL, KMLM, MNA or RNR is missing).

## Cells

| cell | what it does |
|---|---|
| 1. Import libraries | portutils plotting and the IBKR price fetcher |
| Reload custom packages | `importlib.reload` so edits to `portutils` take effect without restarting the kernel |
| Load in the data | finds the repo root, calls `get_equity_data(duration="1 Y")` and writes the merged closes to `data/raw/market/portfolio_prices.csv` |
| convert prices into returns | daily `pct_change` per ticker; gaps become 0 so a thin series does not wipe out the portfolio return |
| build a capital efficient portfolio | the weight literals, and `weight × return` per sleeve |
| convert to cumulative contributions | restricts to bars from **2026-01-01** on, builds a constant weight frame and calls `PanelBuilder.attribution` with each ticker as its own group |
| Plot the return attribution | `make_level_figure` in `stack_split_sign` mode: gains stack above zero, losses below, white line for the total |

## The modelling assumption to keep in mind

The weight frame is the **same on every bar**. Holding weights fixed while prices move is the same as **rebalancing back to target every day**: it quietly sells whatever rallied and buys whatever fell. A weights × returns model has no units and no cost basis, so the realised P&L this generates, and the turnover it costs, are invisible here. [`rebalance_realisation.py`](../rebalancing/rebalance_realisation.py) exists to make them visible.

## Running it

Needs **TWS running** (the price fetch is live). Run the cells top to bottom in the VS Code interactive window. The repo root is found by walking up to `pyproject.toml`, so it works whichever cell script ran before it in the same kernel.

## Reads / writes

| | |
|---|---|
| reads | IBKR TWS historical bars (1 year daily) |
| writes | `data/raw/market/portfolio_prices.csv`, the default price source for [`app/console_data.py`](../../app/console_data.py) |

## Known label errors (the numbers are right, some text is wrong)

The weights in cell 4 drive the maths. Some comments and legend labels predate later weight changes:

- the total line is labelled **"Portfolio (EW, Quarterly Rebal)"**, but the weights are neither equal nor quarterly: they are constant, which means rebalanced daily;
- DBB is described once as an aluminium ETN and once as the Invesco base metals basket. The second is right.

These two were left as found. [10-02-PLAN.md](../../.paul/phases/10-deployment-web-app/10-02-PLAN.md) lists this file's contents as do-not-change; the edits since, at your direction (2026-12-07), are the repo-root lookup in cell 3, KMLM at 30%, and the KMLM, CPER and DBB legends matching their weights (30%, 5%, 5%).

## Related

- [`rebalancing/rebalance_realisation.md`](../rebalancing/rebalance_realisation.md): the same chart rebuilt from fills, plus the realised P&L and turnover this file cannot show
- [`src/portutils/viz/panel.py`](../../src/portutils/viz/panel.py): `PanelBuilder.attribution`
- [`src/portutils/viz/theme.py`](../../src/portutils/viz/theme.py): ticker colours, which follow this file's scheme
