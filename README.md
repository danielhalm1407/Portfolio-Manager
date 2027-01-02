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

The project can largely be split into a research component and an execution component.

| | Research Component | Execution Component |
|---|---|---|
| Question | *what should I hold?* | *how does that become a real position?* |
| State | put-option hedging research published to [the site](https://danielhalm1407.github.io/Portfolio-Manager/); theme pipelines exist, briefs not yet written | built and live-tested |
| Where to start | [RESEARCH.md](RESEARCH.md) | [EXECUTION_STACK.md](EXECUTION_STACK.md) |

## Where do I look for…

| I Want to Know | Where to Read |
|---|---|
| How a target weight becomes a real order at IBKR | [EXECUTION_STACK.md](EXECUTION_STACK.md) |
| What `REJECTED` / `PENDING_OPEN` / `NO_ANSWER` mean on an order | [EXECUTION_STACK.md](EXECUTION_STACK.md#reading-the-answer-the-verdict-vocabulary) |
| How to run the live rebalancer, and what stops it trading by accident | [src/pipelines/README.md](src/pipelines/README.md) |
| How to debug a rebalance cell by cell | [orders/rebalance_live_debug.md](orders/rebalance_live_debug.md) |
| How P&L, average cost and positions are accounted | [src/portutils/portfolio/README.md](src/portutils/portfolio/README.md) |
| How to install and run the portfolio dashboard | [Portfolio dashboard](#portfolio-dashboard-install-and-run) |
| Everything about talking to TWS | [src/portutils/ingestion/README.md](src/portutils/ingestion/README.md) |
| What went wrong in live trading and what it taught | [orders/live_trading_notes.md](orders/live_trading_notes.md) |
| What research has been done, and where each piece lives | [RESEARCH.md](RESEARCH.md) |
| How a market narrative becomes a weight | [research/README.md](research/README.md) |
| How the put-hedging studies were run, and their write-ups | [research/put_option_hedging/](research/put_option_hedging/) |
| How the published site is built | [docs/README.md](docs/README.md) |
| What the tests pin, and why one of them fails on purpose | [tests/README.md](tests/README.md) |

---

# Layout of the project

```
Portfolio-Manager/
├── RESEARCH.md               what the research covers and where each piece lives
├── EXECUTION_STACK.md        how a weight becomes a filled order
├── CLAUDE.md                 project conventions (instructions to Claude, not docs)
│
├── app/                      Dash dashboard, deployed via Render
│   ├── assets/               CSS, served automatically
│   ├── components/           shared chart functions
│   └── pages/                portfolio, themes, conviction
├── docs/                     the generated GitHub Pages site (committed)
│   ├── assets/               shared Plotly bundle
│   ├── listed-put-prices/    modelled against listed put prices (Appendix A.2)
│   ├── optimisation/         optimising put option moneyness
│   ├── probing/              option price dynamics over recent drawdowns
│   ├── put-hedging/          the main put-hedging report
│   ├── put-hedging-v2/       hedge size, gradual selling and reinvestment (Appendix D)
│   ├── put-hedging-v2-appendix/  each selling rule's attribution and trades (Appendix D.1)
│   ├── put-hedging-v2-steps/     stepping down by trigger and strike (Appendix D.2)
│   └── validation/           option hedge structures over the GFC
├── src/
│   ├── pipelines/            eighteen runnable scripts, two of which trade
│   └── portutils/            the installable library (no side effects on import)
│       ├── analysis/         returns, performance, attribution, factors
│       ├── ingestion/        all TWS plumbing and the Reuters scraper
│       ├── portfolio/        Book, ledgers, rules, simulator, broker bridge
│       ├── strategies/       stage-based strategies, option instruments, pricing and scoring
│       ├── utils/            the single config loader
│       └── viz/              Plotly/Dash helpers, one colour theme
├── research/                 themes, studies, put-hedging write-ups and site hub sources
│   ├── archive/              superseded research, date-prefixed
│   ├── data_inspection/      data inspection script
│   ├── put_option_hedging/   put-hedging studies and write-ups
│   ├── rebalancing/          rebalancing as a source of realised P&L
│   ├── site/                 hub pages the site is built from
│   └── themes/               theme briefs, and the hedge sleeve study
├── orders/                   interactive harnesses and the Kalman trading GUI, never imported
│   └── logs/                 harness logs (gitignored)
├── notebooks/                manual exploration and reproducible reports
│   ├── exploration/          messy is fine
│   └── reports/              reproducible, run in full before saving
├── data/                     source, processed and reference data, and every run's outputs
│   ├── outputs/              live order audit trails, studies and reports (gitignored)
│   │   ├── live/             rebalance runs, daily suggestions and edits
│   │   ├── option_grid*/     put-hedging sweep results
│   │   ├── option_monetisation/  monetisation batch results
│   │   ├── portfolio/        portfolio state
│   │   ├── reports/          generated reports
│   │   ├── runs/             saved simulator runs (orders, fills, ledgers)
│   │   └── scenarios/        scenario runs
│   ├── processed/            parquet price panels
│   ├── raw/                  append-only source data (gitignored)
│   └── reference/            static lookups
├── sandbox/                  legacy scripts and notebooks kept for reference (gitignored)
├── tests/                    283 offline tests that keep the code running correctly, no TWS connection needed
├── config/                   settings.yaml, asset_universe.yaml: weights, guards, universe
├── .claude/                  agents, commands, skills, hooks, rules, plans
│   ├── agent-memory/         persistent memory for the subagents
│   ├── agents/               research, modelling, allocator and reporter subagents
│   ├── commands/             slash commands
│   ├── hooks/                linting, plan mirroring, hand-edit detection
│   ├── paul-framework/       PAUL workflows and templates
│   ├── plans/                one living plan per piece of work
│   ├── rules/                glob-scoped rules
│   └── skills/               reusable skills, including the writing style
├── .paul/                    project state, phase plans and session handoffs
└── archive/                  superseded plans (gitignored)
```

---

# Breakdown of each area

## Research: [RESEARCH.md](RESEARCH.md)

The research counterpart to the execution stack. It covers the published put-hedging studies and the scaffolded narrative-to-tilt pipeline, and maps each piece across `research/`, `src/` and `docs/`.

## Execution stack: [EXECUTION_STACK.md](EXECUTION_STACK.md)

The path from `config/settings.yaml` to a fill and back to an audit trail, spanning four folders. It covers the three failures that shaped it (a ticker is not an instrument, nothing IBKR returns is in one currency, and an order is asynchronous with errors that can mislead), the order-verdict vocabulary, and the five independent safety gates. It should be read before placing any order.

## `app/`

A Dash multi-page dashboard. [`main.py`](app/main.py) exposes `server` for gunicorn (see `Procfile`), pages live in `app/pages/` (portfolio, themes, conviction), shared chart functions in `app/components/charts.py`, and CSS is served automatically from `app/assets/`. It runs locally with `python app/main.py` at http://localhost:8050, and consumes [`portutils/viz`](src/portutils/viz/README.md) rather than defining its own styling.

## `docs/`: [docs/README.md](docs/README.md)

The GitHub Pages root, published at [danielhalm1407.github.io/Portfolio-Manager](https://danielhalm1407.github.io/Portfolio-Manager/). Everything in it is generated from the Markdown in `research/` and committed, so the prose is never retyped: the write-up is edited and the page rebuilt.

## `src/`: [src/README.md](src/README.md)

Library and scripts, split by one enforced rule: importing anything in `portutils/` must be safe. That rule exists because a cell script with module-level side effects transmits real orders when imported.

### `src/pipelines/`: [pipelines/README.md](src/pipelines/README.md)

Eighteen runnable scripts. `rebalance_live.py` places orders (a dry run unless `--live` is passed), `cancel_orders.py` is the undo, and `log_positions.py` works around the roughly 7-day history ceiling in TWS. The option-grid scripts run and publish the put-hedging studies, `build_report.py` and `build_site_index.py` build the site, and the rest ingest, cache or simulate.

### `src/portutils/`: [portutils/README.md](src/portutils/README.md)

- **[`analysis/`](src/portutils/analysis/README.md):** returns, performance summaries, return attribution and PCA/factor decomposition.
- **[`ingestion/`](src/portutils/ingestion/README.md):** the only place that speaks to TWS. It holds the connection lifecycle, the single `IBApp(EWrapper, EClient)`, pure contract and order builders, request helpers and `OrderApp`, along with the Playwright Reuters scraper.
- **[`portfolio/`](src/portutils/portfolio/README.md):** `Book` (average-cost accounting, realised and unrealised P&L), the ledgers, the rebalance rules including `ConstantMixRule`, the simulator, the backcast, and `ibkr_sync` as the sole bridge from broker to book.
- **`strategies/`:** the stage-based strategy package, which consolidates the decision logic previously spread across `analysis/`, `portfolio/rules.py` and `orders/kts.py` behind shared stage functions. It also holds the option instruments, pricing and volatility surface, option rules, scoring and attribution used by the put-hedging research.
- **[`utils/`](src/portutils/utils/README.md):** the single config loader. Nothing else reads `.env`.
- **[`viz/`](src/portutils/viz/README.md):** one colour per ticker across notebooks, the app and exports.

## `research/`: [research/README.md](research/README.md)

The intended path runs from commentary to a theme brief, then a conviction write-up, then target weights. The folder sets the format rules (every brief carries source, tilt, confidence and horizon) and holds the studies run so far. `put_option_hedging/` contains the put-hedging studies and their write-ups, `rebalancing/` the study of rebalancing as a source of realised P&L, and `site/` the hub pages from which the published site is built. `themes/` holds the hedge sleeve study, with no theme briefs yet.

## `orders/`: [orders/README.md](orders/README.md)

Interactive harnesses and GUIs, all human-driven and none importable. The cell-by-cell rebalance harness lives here, as does `kts.py`, a Kalman/OU trading GUI that consumes the library rather than duplicating it.

## `notebooks/`

`exploration/` is for thinking and may be messy, while `reports/` must be reproducible, with the kernel restarted and run in full before saving. Anything that proves useful is extracted into `portutils/` rather than left in a notebook. See [`notebooks/CLAUDE.md`](notebooks/CLAUDE.md).

## `data/`

`data/raw/` is append-only and gitignored. Transformations happen in code and land in `data/processed/` (parquet price panels), with static lookups in `data/reference/`.

## `sandbox/`

Legacy scripts and notebooks, kept locally for reference. The folder is gitignored, so it does not appear in the published repository.

## `tests/`: [tests/README.md](tests/README.md)

283 tests, all offline. They include source-level assertions that keep the cell scripts unimportable and require the trading account to be checked before any order is sent.

## `data/outputs/`

`data/outputs/` holds decisions rather than workings: `live/` (one CSV per rebalance run, dry runs included), `portfolio/`, `reports/` and `scenarios/`. It is gitignored, so none of it appears in the published repository.

## `config/`

`config/` holds the non-secret settings, `settings.yaml` (guards, account, model parameters) and `asset_universe.yaml` (universe, roles, target weights), while secrets live in `.env` and are never committed.

## `.claude/` and `.paul/`

`.claude/` holds agents, slash commands, skills, hooks, glob-scoped rules, and `plans/`, with one living plan document per piece of work, each carrying a progress log and a decisions table. `settings.json` carries permissions and hooks, and `settings.local.json` is machine-local and gitignored. `.paul/` tracks project state, phase plans and the handoffs between sessions.

## `archive/`

Superseded plans, kept locally for reference. The folder is gitignored, so it does not appear in the published repository.

---

# Conventions worth knowing before editing

Full detail is in [`CLAUDE.md`](CLAUDE.md) and the module-level `CLAUDE.md` files.

- **Comments are retained.** They move with their code and are updated rather than deleted. The dense rationale comments in `ibkr_requests.py` and `kts.py` are the house style, not clutter.
- **`data/raw/` is append-only.** It is never edited by hand.
- **Secrets live in `.env`** and non-secret config in `config/`, both read only through [`portutils/utils/config.py`](src/portutils/utils/README.md).
- **Plans live in `.claude/plans/`** in this repo, as living documents.
- **Published prose** follows the `publish-writing-style` skill, whose guide is [STYLE.md](.claude/skills/publish-writing-style/STYLE.md).
- `research/` is narrative, `src/portutils/` is executable, `notebooks/` are for thinking and `data/outputs/` are for decisions.

---

# Appendix

## `.claude/settings.json`: permissions and hooks

The active Claude Code configuration for this project. Without it, no permissions or hooks are in effect.

**Permissions** control what may run via `Bash` or MCP. The `allow` list whitelists safe commands (pytest, pip, ruff, `mcp__playwright__browser_navigate` for the Reuters scraper), and the `deny` list blocks destructive or sensitive ones (`rm -rf`, `cat .env`, force push).

**Hooks** fire on tool use. A `PostToolUse` hook matching `Edit|Write` runs `post-edit-lint.sh`, applying `ruff` to any edited Python file so that style stays consistent without a manual step. A second hook mirrors plan files written under `~/.claude/plans/` into `.claude/plans/`, with their links rewritten to relative paths.

`settings.local.json` holds machine-specific overrides and is gitignored, for anything that differs between machines.

## Portfolio dashboard: install and run

The repo includes a dashboard, the *portfolio console*: return attribution by theme, a watch list, suggested orders, and the market calls behind each theme. It runs on your own computer at http://127.0.0.1:8050. [`app/main.py`](app/main.py) is the entry point and pages live in `app/pages/`.

### Install

Python 3.11 or later is needed. From the repo folder:

```bash
pip install -e .
python app/start_console.py     # starts or restarts it, then opens the browser
```

On Windows, `python app/install_shortcuts.py` adds desktop and Start menu shortcuts. Run it with the same Python.

### What needs what

| Part | Needs | Without it |
|---|---|---|
| Charts, watch list, saved suggested orders | This repo | |
| Transcript text behind the calls | Transcript files, which are copyrighted and not in this repo | Scores and summaries still show |
| Price refresh | Internet | Uses IBKR where connected and Yahoo otherwise |
| Scoring new calls | Claude Code, installed and logged in | The buttons are disabled |
| New suggested orders, and sending them | IB Gateway or Trader Workstation, and IBKR's Python API | The last saved run shows, marked "not sent: TWS not connected" |

### Connect a broker (optional)

> **Starting the console with a paper account connected sends that day's paper rebalance at once, then again daily at 18:00 London time.** Run one connected copy only: each computer keeps its own record of what it sent. Read [EXECUTION_STACK.md](EXECUTION_STACK.md) first.

1. Install IB Gateway, which holds the login to IBKR, and log in to a **paper** account.
2. Install the [TWS API](https://interactivebrokers.github.io/), then run `pip install` on its `source/pythonclient` folder. This adds `ibapi`, the code that talks to Gateway. Gateway does not include it.
3. In Gateway's API settings, set the socket port to **7497** (its paper default is 4002) and keep connections limited to localhost. Untick **Read-Only API** only when orders should go out.

### Things you might come across

- **"API Client: disconnected" in Gateway** is normal. The console connects for each job and then disconnects.
- **`No module named 'ibapi'`** means step 2 is missing. The pages still load, but tests that import it fail.
- **"not sent: TWS not connected"** means nothing answered on port 7497.

### Hosting it remotely

The same install works on a Linux host. `Procfile` holds the start command, `gunicorn app.main:server`.

- **No orders are sent by themselves.** The daily rebalance starts only when `app/main.py` is run directly, which gunicorn does not do.
- **There is no login yet**, so do not put it on a public address. A password, private transcripts and saved changes are planned in [phase 20](.paul/phases/20-remote-architecture/20-01-PLAN.md).
- **Files written on the host can be lost** when it restarts, unless it has a permanent disk.
- **The broker stays on your own computer.** The console looks for Gateway at `127.0.0.1`, the machine it runs on. Do not open Gateway's port to the internet: it has no password.
