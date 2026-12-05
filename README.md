# Portfolio Manager

Portfolio Manager is a comprehensive project combining research and execution with the aim of shaping an investment portfolio that produces sustained returns across market environments.

A key defining principle supporting this outcome is growth under the guardrails of diversification and hedging. At the core, it aims to convert a range of market narratives into portfolio tilts, allocating greater weight to areas of higher conviction while conscious of risk impact across the wider portfolio, and executes within an Interactive Brokers account.

[This site](https://danielhalm1407.github.io/Portfolio-Manager/) publishes select parts of the research behind it. Each piece has its own landing page and can be read on its own.

## What the project aims to do

The project seeks to build a robust portfolio starting from themes raised in financial market commentary, with an emphasis on combining themes that complement each other and are best placed for a particular market environment.

To the extent that long exposure to different asset classes may be insufficient (as asset returns become correlated in various downturns), I seek to find structural hedges (e.g. put options) that can ballast a portfolio when diversification is insufficient.

**Core:** a thematic-fundamental research engine converting qualitative narratives into portfolio tilts, fed into a disciplined allocator that accounts for individual and portfolio-level risk

**Extension:** a structural commodity sleeve built around gas, power and value-chain exposure rather than crude alone.

### The Claude Code infrastructure objective

A second objective runs alongside the portfolio one: to use this project to build out an effective Claude Code setup, organised in five layers.

1. **Context and memory:** hierarchical `CLAUDE.md` files, persistent cross-session memory, and a file structure that can be navigated reliably.
2. **Reusable workflows:** slash commands (`/run-theme-scan`, `/build-conviction-brief`) and skills for richer multi-step tasks, including the writing-style skills behind the published pages.
3. **Automation:** hooks tied to tool calls, and scheduled agents for daily ingestion and weekly review.
4. **External connectivity:** MCP servers (financial data, web, Gmail and Calendar) and APIs (yfinance, FRED, EIA).
5. **Agent architecture:** specialised subagents for **research** (theme extraction), **modelling** (structural fundamentals), **allocation** (construction and risk) and **reporting** (briefings).

## Setup

```bash
pip install -e .                # installs `portutils` and dependencies
playwright install chromium     # once per machine, for the Reuters scraper
```

The project requires Python 3.11 or later. The browser binary lives in a machine-level cache (`%LOCALAPPDATA%\ms-playwright` on Windows), shared across environments.

Tests are run with the environment that has `portutils` and `pytest` installed:

```bash
~/miniconda3/envs/venv-stats/python.exe -m pytest tests/ -q
```

---

# General navigation

## Research and execution

The project has two components, and the distinction between them is the first thing to understand.

| | the research component | the execution component |
|---|---|---|
| question | *what should I hold?* | *how does that become a real position?* |
| state | put-option hedging research published to [the site](https://danielhalm1407.github.io/Portfolio-Manager/); theme pipelines exist, briefs not yet written | built and live-tested |
| start here | [`research/`](research/README.md) | [EXECUTION_STACK.md](EXECUTION_STACK.md) |

## Where do I look for…

| I want to know… | read |
|---|---|
| how a target weight becomes a real order at IBKR | [EXECUTION_STACK.md](EXECUTION_STACK.md) |
| what `REJECTED` / `PENDING_OPEN` / `NO_ANSWER` mean on an order | [EXECUTION_STACK.md](EXECUTION_STACK.md#reading-the-answer-the-verdict-vocabulary) |
| how to run the live rebalancer, and what stops it trading by accident | [src/pipelines/README.md](src/pipelines/README.md) |
| how to debug a rebalance cell by cell | [orders/rebalance_live_debug.md](orders/rebalance_live_debug.md) |
| how P&L, average cost and positions are accounted | [src/portutils/portfolio/README.md](src/portutils/portfolio/README.md) |
| everything about talking to TWS | [src/portutils/ingestion/README.md](src/portutils/ingestion/README.md) |
| what went wrong in live trading and what it taught | [orders/live_trading_notes.md](orders/live_trading_notes.md) |
| how a market narrative becomes a weight | [research/README.md](research/README.md) |
| how the put-hedging studies were run, and their write-ups | [research/validation/](research/validation/) |
| how the published site is built | [docs/README.md](docs/README.md) |
| what the tests pin, and why one of them fails on purpose | [tests/README.md](tests/README.md) |

---

# Layout of the project

```
Portfolio-Manager/
├── EXECUTION_STACK.md   how a weight becomes a filled order; read this first
├── CLAUDE.md            project conventions (instructions to Claude, not docs)
│
├── config/              settings.yaml, asset_universe.yaml: weights, guards, universe
├── src/
│   ├── portutils/       the installable library (no side effects on import)
│   │   ├── ingestion/   all TWS plumbing and the Reuters scraper
│   │   ├── portfolio/   Book, ledgers, rules, simulator, broker bridge
│   │   ├── strategies/  stage-based strategies, option instruments, pricing and scoring
│   │   ├── analysis/    returns, performance, attribution, factors
│   │   ├── utils/       the single config loader
│   │   └── viz/         Plotly/Dash helpers, one colour theme
│   └── pipelines/       eighteen runnable scripts, two of which trade
├── orders/              interactive harnesses and the Kalman trading GUI, never imported
├── research/            themes, studies, put-hedging write-ups and the site hub sources
├── docs/                the generated GitHub Pages site (committed)
├── models/              thematic / structural / allocator logic (planned)
├── app/                 Dash dashboard, deployed via Render
├── data/                raw (append-only), processed, reference
├── outputs/             live order audit trails, portfolio state, reports, scenarios
├── notebooks/           exploration (messy) and reports (reproducible)
├── tests/               283 offline tests, no TWS connection needed
├── sandbox/             legacy scripts and notebooks kept for reference
├── archive/             superseded plans
├── .paul/               project state, phase plans and session handoffs
└── .claude/             agents, commands, skills, hooks, rules, plans
```

---

# Breakdown of each area

## Execution stack: [EXECUTION_STACK.md](EXECUTION_STACK.md)

The path from `config/settings.yaml` to a fill and back to an audit trail, spanning four folders. It covers the three failures that shaped it (a ticker is not an instrument, nothing IBKR returns is in one currency, and an order is asynchronous with errors that can mislead), the order-verdict vocabulary, and the five independent safety gates. It should be read before placing any order.

## `src/`: [src/README.md](src/README.md)

Library and scripts, split by one enforced rule: importing anything in `portutils/` must be safe. That rule exists because a cell script with module-level side effects transmits real orders when imported.

### `src/portutils/`: [portutils/README.md](src/portutils/README.md)

- **[`ingestion/`](src/portutils/ingestion/README.md):** the only place that speaks to TWS. It holds the connection lifecycle, the single `IBApp(EWrapper, EClient)`, pure contract and order builders, request helpers and `OrderApp`, along with the Playwright Reuters scraper.
- **[`portfolio/`](src/portutils/portfolio/README.md):** `Book` (average-cost accounting, realised and unrealised P&L), the ledgers, the rebalance rules including `ConstantMixRule`, the simulator, the backcast, and `ibkr_sync` as the sole bridge from broker to book.
- **`strategies/`:** the stage-based strategy package, which consolidates the decision logic previously spread across `analysis/`, `portfolio/rules.py` and `orders/kts.py` behind shared stage functions. It also holds the option instruments, pricing and volatility surface, option rules, scoring and attribution used by the put-hedging research.
- **[`analysis/`](src/portutils/analysis/README.md):** returns, performance summaries, return attribution and PCA/factor decomposition.
- **[`utils/`](src/portutils/utils/README.md):** the single config loader. Nothing else reads `.env`.
- **[`viz/`](src/portutils/viz/README.md):** one colour per ticker across notebooks, the app and exports.

### `src/pipelines/`: [pipelines/README.md](src/pipelines/README.md)

Eighteen runnable scripts. `rebalance_live.py` places orders (a dry run unless `--live` is passed), `cancel_orders.py` is the undo, and `log_positions.py` works around the roughly 7-day history ceiling in TWS. The option-grid scripts run and publish the put-hedging studies, `build_report.py` and `build_site_index.py` build the site, and the rest ingest, cache or simulate.

## `orders/`: [orders/README.md](orders/README.md)

Interactive harnesses and GUIs, all human-driven and none importable. The cell-by-cell rebalance harness lives here, as does `kts.py`, a Kalman/OU trading GUI that consumes the library rather than duplicating it.

## `research/`: [research/README.md](research/README.md)

The intended path runs from commentary to a theme brief, then a conviction write-up, then target weights. The folder sets the format rules (every brief carries source, tilt, confidence and horizon) and holds the studies run so far. `validation/` contains the three put-hedging studies and their write-ups, and `site/` the hub pages from which the published site is built. `themes/` is currently empty.

## `docs/`: [docs/README.md](docs/README.md)

The GitHub Pages root, published at [danielhalm1407.github.io/Portfolio-Manager](https://danielhalm1407.github.io/Portfolio-Manager/). Everything in it is generated from the Markdown in `research/` and committed, so the prose is never retyped: the write-up is edited and the page rebuilt.

## `models/`

The intended home for executable modelling logic: `thematic/` (scoring narratives into tilts), `structural/` (the gas and power value chain) and `allocator/` (construction and risk). It currently holds only its [`CLAUDE.md`](models/CLAUDE.md), with no code yet. The conventions there specify input and output shapes and units for when it is filled.

## `app/`

A Dash multi-page dashboard. [`main.py`](app/main.py) exposes `server` for gunicorn (see `Procfile`), pages live in `app/pages/` (portfolio, themes, conviction), shared chart functions in `app/components/charts.py`, and CSS is served automatically from `app/assets/`. It runs locally with `python app/main.py` at http://localhost:8050, and consumes [`portutils/viz`](src/portutils/viz/README.md) rather than defining its own styling.

## `data/`, `outputs/`, `config/`

`data/raw/` is append-only and gitignored. Transformations happen in code and land in `data/processed/` (parquet price panels), with static lookups in `data/reference/`. `outputs/` holds decisions rather than workings: `live/` (one CSV per rebalance run, dry runs included), `portfolio/`, `reports/` and `scenarios/`. `config/` holds the non-secret settings, `settings.yaml` (guards, account, model parameters) and `asset_universe.yaml` (universe, roles, target weights), while secrets live in `.env` and are never committed.

## `notebooks/`

`exploration/` is for thinking and may be messy, while `reports/` must be reproducible, with the kernel restarted and run in full before saving. Anything that proves useful is extracted into `portutils/` rather than left in a notebook. See [`notebooks/CLAUDE.md`](notebooks/CLAUDE.md).

## `tests/`: [tests/README.md](tests/README.md)

283 tests, all offline. They include source-level assertions that keep the cell scripts disarmed and unimportable, and one test that fails by design while the debug harness is armed.

## `.claude/` and `.paul/`

`.claude/` holds agents, slash commands, skills, hooks, glob-scoped rules, and `plans/`, with one living plan document per piece of work, each carrying a progress log and a decisions table. `settings.json` carries permissions and hooks, and `settings.local.json` is machine-local and gitignored. `.paul/` tracks project state, phase plans and the handoffs between sessions.

---

# Conventions worth knowing before editing

Full detail is in [`CLAUDE.md`](CLAUDE.md) and the module-level `CLAUDE.md` files.

- **Comments are retained.** They move with their code and are updated rather than deleted. The dense rationale comments in `ibkr_requests.py` and `kts.py` are the house style, not clutter.
- **`data/raw/` is append-only.** It is never edited by hand.
- **Secrets live in `.env`** and non-secret config in `config/`, both read only through [`portutils/utils/config.py`](src/portutils/utils/README.md).
- **Plans live in `.claude/plans/`** in this repo, as living documents.
- **Published prose** follows the `publish-writing-style` skill, whose guide is [STYLE.md](.claude/skills/publish-writing-style/STYLE.md).
- `research/` is narrative, `models/` is executable, `notebooks/` are for thinking and `outputs/` are for decisions.

---

# Appendix

## `.claude/settings.json`: permissions and hooks

The active Claude Code configuration for this project. Without it, no permissions or hooks are in effect.

**Permissions** control what may run via `Bash` or MCP. The `allow` list whitelists safe commands (pytest, pip, ruff, `mcp__playwright__browser_navigate` for the Reuters scraper), and the `deny` list blocks destructive or sensitive ones (`rm -rf`, `cat .env`, force push).

**Hooks** fire on tool use. A `PostToolUse` hook matching `Edit|Write` runs `post-edit-lint.sh`, applying `ruff` to any edited Python file so that style stays consistent without a manual step. A second hook mirrors plan files written under `~/.claude/plans/` into `.claude/plans/`, with their links rewritten to relative paths.

`settings.local.json` holds machine-specific overrides and is gitignored, for anything that differs between machines.

## Dash dashboard and public deployment

[`app/`](app/) is a Dash (Plotly) application following the multi-page pattern: [`app/main.py`](app/main.py) is the entry point and exposes `server` for gunicorn, pages live in `app/pages/`, reusable chart functions in `app/components/charts.py`, and Dash serves `app/assets/` automatically.

```bash
pip install -e .
python app/main.py     # http://localhost:8050
```

Deployment is via Render, using the `Procfile` start command `gunicorn app.main:server`.
