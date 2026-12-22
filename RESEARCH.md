# The research behind Portfolio Manager

The research component decides what the portfolio should hold, and how it should be protected. It spans several folders: the reasoning and write-ups live in `research/`, the reusable logic in `src/portutils/strategies/`, the runnable sweeps in `src/pipelines/`, and the published pages in `docs/`. This document draws them together.

Two lines of research run through the project. The first, hedging an equity portfolio with put options, is complete enough to be published. The second, converting market narratives into portfolio tilts, is scaffolded but not yet populated.

---

## Hedging an equity portfolio with put options

This research tests put option overlays as a hedge for an equity portfolio. Put options can more reliably offset drawdowns in an underlying equity index compared to diversification alone, which can suffer from assets becoming more correlated as conditions evolve. Of particular focus are the cost of protection, the structure carrying the hedge (e.g. outright put, spread, or collar), and how far out of the money the put should be struck.

The [main report](https://danielhalm1407.github.io/Portfolio-Manager/put-hedging/) presents the chosen hedge, its performance across four periods and its limitations ([source](research/put_option_hedging/put_hedging_report.md)). The three studies below are its appendices. They build on each other and read best in order.

| Study | What it does | Write-up | Published page |
|---|---|---|---|
| Testing option price dynamics over recent drawdowns | Constructs an artificial options pricer and examines how a protective put, a put spread and a collar price and behave on a synthetic volatility surface | [option_ladder_prices_probe.md](research/put_option_hedging/option_ladder_prices_probe.md) | [probing](https://danielhalm1407.github.io/Portfolio-Manager/probing/) |
| Option hedge structures compared over the GFC | Develops a monetisation policy that closes the hedge at a drawdown trigger and banks the gain, compared against a blind-roll control on historic implied volatility | [option_hedge_structures_probe.md](research/put_option_hedging/option_hedge_structures_probe.md) | [validation](https://danielhalm1407.github.io/Portfolio-Manager/validation/) |
| Optimising put option moneyness for drawdown-adjusted returns | Sweeps the put's strike and the monetisation trigger across windows spanning crises and calm stretches, 2006 to 2026 | [option_moneyness_optimisation.md](research/put_option_hedging/option_moneyness_optimisation.md) | [optimisation](https://danielhalm1407.github.io/Portfolio-Manager/optimisation/) |

All three results are in-sample. Validating the optimal parameters out of sample is the next stage.

### Where each piece lives

| Piece | Location |
|---|---|
| Option instruments, pricing and the volatility surface | [src/portutils/strategies/instruments/](src/portutils/strategies/instruments/) |
| Option rules, scoring and attribution | [src/portutils/strategies/](src/portutils/strategies/) |
| Study scripts and write-ups | [research/put_option_hedging/](research/put_option_hedging/) |
| Parameter sweeps and figures | [option_grid_sweep.py](src/pipelines/option_grid_sweep.py), [option_grid_extension.py](src/pipelines/option_grid_extension.py), [option_grid_figures.py](src/pipelines/option_grid_figures.py), [option_monetisation_batch.py](src/pipelines/option_monetisation_batch.py), [option_probe_figures.py](src/pipelines/option_probe_figures.py), [put_hedging_report.py](src/pipelines/put_hedging_report.py) |
| Site hubs and page builders | [research/site/](research/site/), [build_site_index.py](src/pipelines/build_site_index.py), [build_report.py](src/pipelines/build_report.py) |
| Published pages | [docs/](docs/README.md) |

The rebuild command for each page is listed in the [style guide](.claude/skills/publish-writing-style/STYLE.md#rebuilding-the-pages).

---

## Converting market narratives into portfolio tilts

The intended flow runs from market commentary to a theme brief, then a conviction write-up, then target weights, which the [execution stack](EXECUTION_STACK.md) turns into orders.

```
market commentary        data/raw/commentary/        scrape_commentary.py
theme brief              research/themes/            source, narrative, scored tilt, confidence, horizon
conviction write-up      research/conviction/        deeper fundamental work on one name or sector
target weights           config/asset_universe.yaml
orders                   EXECUTION_STACK.md
```

The scraper and [theme_scan.py](src/pipelines/theme_scan.py) exist, yet `research/themes/` is empty and `research/conviction/` has not been created. The modelling logic that would score narratives into tilts is planned for [src/portutils/analysis/](src/portutils/analysis/README.md#conventions-for-modelling-code). The format rules for briefs are in [research/README.md](research/README.md).

---

## Other studies

Smaller studies sit alongside the two lines above, each listed with its question in [research/README.md](research/README.md#the-studies-that-live-here): the realised and unrealised P&L of the paper account, how rebalancing itself generates realised P&L, and how a hedge sleeve should be sized and rotated.
