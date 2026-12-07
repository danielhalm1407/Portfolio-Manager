# PAUL Handoff

**Date:** 2026-12-07 (evening, London)
**Status:** paused. Three plans are applied and waiting at their human-verify checkpoints; live paper orders are working at IBKR.

---

## READ THIS FIRST

You have no prior context. This document tells you everything.

**Project:** Portfolio-Manager: a thematic research engine whose target weights become real Interactive Brokers positions, with the accounting, attribution and order verification to trust each step.

**Core value:** a market narrative becomes a defensible target weight, and that target weight becomes a real position.

Conventions to respect (from `CLAUDE.md` and memory):

- keep every existing comment, and write kts.py-style comments on new code;
- one source line per Markdown paragraph;
- relative links;
- fix every README when files move;
- do not commit or push;
- paper trades need no gates;
- all generated data goes under `data/` (`data/outputs/`, gitignored);
- the default return view is return on start value, with money put in shown apart.

---

## Current State

**Milestone:** v0.4, with v0.2 still in progress alongside it.

**Phase:** 10, Deployment: web app (Track B, the local Dash console).

**Plans:**

- **10-07** (saved run records, P&L from real fills, return bases): APPLIED and AMENDED at its checkpoint, awaiting the user's browser check.
- **10-08** (daily paper rebalance to the Trading 212 pie, a quarterly put hedge, the paper order log): APPLIED, at its checkpoint.
- **10-09** (suggested-orders editor: Edit, cancel, add from the watch list, Execute now): APPLIED, at its checkpoint.

**Loop position (all three):**

```
PLAN ──▶ APPLY ──▶ UNIFY
  ✓        ✓        ○     [human-verify checkpoint pending, then UNIFY]
```

Older plans 10-02.1, 10-02.2 and 13-04 are also still at their checkpoints (see STATE.md).

The full test suite passes: 443 tests (`~/miniconda3/envs/venv-stats/python.exe -m pytest tests -q`). Nothing is committed.

---

## What Was Done (this session)

**Docs:**

- `src/portutils/portfolio/orders_fills_and_book.md` §6 covers `Book.snapshot`, the three things called a ledger, what each source saves, and what a chart needs.
- `src/portutils/analysis/returns_and_attribution.md` (new) names four measures and works the copper example through all of them:
  - change in value: 80%;
  - return on start value: 40%;
  - money-weighted (MWRR): 33.7% exact, 33.3% by Modified Dietz;
  - time-weighted (TWR): 32%.
- `app/app.md` §5 and §7, and the pipelines, portfolio and tests READMEs, are updated.

**10-07:**

- `portfolio/run_records.py` and `pipelines/save_run_records.py` save one record set per run. `rebalance_study` writes it to `data/outputs/runs/<portfolio>/<book>/`.
- `analysis/money_weighted.py` computes the Modified Dietz path, the return on start value, the time-weighted path and the exact IRR, plus `dietz_denominator`.
- In the console:
  - the realised/unrealised chart comes from the ledger's actual fills;
  - the return-basis selector offers **Start value** (default), **Money-wtd** and **Time-wtd**, and shows for every book;
  - ledger books get a "Money put in (buys − sales)" band and a "Change in value" line;
  - a new "P&L £" unit;
  - a time-weighted empty-book floor of max(£10, 1% of the window's maximum value).
- That floor fixes the −100% drop: on 6 Jun 2025 the book's last £0.93 of VWESQ was written off at zero.
- `outputs/` was moved to `data/outputs/`, with code, READMEs, CLAUDE.md and `.gitignore` updated.
- The amendments are recorded in the `<amendments>` block of `10-07-PLAN.md`.

**10-08:**

- `config/target_books.yaml` holds the pie (35 holdings, 100%) scaled to 95%. The hedge is a premium budget of 5% a year, a quarter at each roll, split SPY 1 / QQQ 2 / SMH 2, at the strike nearest 0.85 × spot on the first quarterly expiry more than 30 days out.
- `console/targets.py` handles the weights, expiries, roll timing, and open + 1h execution times, sent to IBKR in UTC (`YYYYMMDD-HH:MM:SS`).
- `pipelines/resolve_pie_contracts.py` writes `config/contract_map.yaml`: all 35 tickers mapped, 15 of them quoted in pence (`price_magnifier: 100`).
- `pipelines/suggest_orders.py`:
  - reads the account through `rebalance_live.read_account`, which was extracted verbatim from `main`;
  - sizes orders with `build_orders`;
  - sends market orders that activate one hour after each market opens;
  - never doubles orders on the same day, and edits stick for that day.
- `portfolio/order_log.py` and `pipelines/paper_order_log.py` keep the append-only paper log and a daily snapshot under `data/processed/saved_portfolios/paper/` (gitignored). "Paper portfolio" is now in the console library.
- `app/main.py` starts the daily run at start-up and then each day at 18:00 London.

**10-09:** `console/order_edits.py` and `app/components/orders_panel.py` add Edit, Save and Execute now, a remaining-weight line, add-from-watch-list, and a background job runner.

**Live on paper account DUP102412** (net liquidation about £1.02M): 40 orders are working for the open of 8 Dec 2026.

- 35 pie buys.
- Closes of BARC, HSBA, CSPX and LNG.
- 6 contracts of QQQ 20270319 P545.
- Execute now was tested live: NUCG went to 0.5% and URNM to 0.45%. Today's edits are in `data/outputs/live/edits_20261207.json`.

---

## What's In Progress

The three checkpoints are pending the user's browser review. The user said: "Run 10.08 and 10.09, … then I'll review 10.07."

---

## What's Next

**Immediate:**

1. The user runs `python app/main.py`. Note that opening the console starts the daily run, which sends to paper, but same-day reruns change nothing.
2. The user checks:
   - **10-07:** switching between the three bases; the money-put-in band; P&L £; that realised P&L moves only on days with a sale.
   - **10-08/10-09:** the panel rows, reasons and fire times; Edit and the allocation line; "Paper portfolio".
3. On "approved", run `/paul:unify` for 10-07, 10-08 and 10-09. The deviations are listed in STATE.md entries dated 2026-12-07.

**After that:**

- The user decides whether to cancel the 12-02 test limit orders: SPY and SMH puts, client 142, orderIds 1 and 2. While they are working, the SPY and SMH hedge legs are skipped. Use `python src/pipelines/cancel_orders.py`.
- Check fills after the 8 Dec open with `python src/pipelines/paper_order_log.py`. IBKR only serves fills since midnight, so run it that day.
- Follow-ups:
  - remember the basis in saved views;
  - an account-level MWRR including cash, dividends and interest;
  - move the option sweeps onto the run-record format;
  - wire up the Trades tab;
  - root README still says "283 tests" (now 443); that text is in the user's voice, so ask first.

---

## Key Files

| File | Purpose |
|------|---------|
| `.paul/STATE.md` | Live project state; the 2026-12-07 entries list every deviation |
| `.paul/ROADMAP.md` | Phase overview (10-07, 10-08 and 10-09 under Phase 10) |
| `.paul/phases/10-deployment-web-app/10-07-PLAN.md` | Run records, return bases (see its `<amendments>`) |
| `.paul/phases/10-deployment-web-app/10-08-PLAN.md` | Target book, auto-send, order log |
| `.paul/phases/10-deployment-web-app/10-09-PLAN.md` | Suggested-orders editor |
| `src/portutils/analysis/returns_and_attribution.md` | The return measures, explained on one example |
| `src/portutils/portfolio/orders_fills_and_book.md` | Orders, fills, book, ledgers, what is saved |
| `app/app.md` | Console guide; §7 covers the daily paper rebalance and the panel |
| `config/target_books.yaml`, `config/contract_map.yaml` | The pie and the IBKR listing of each ticker |
| `data/outputs/live/suggested_<date>.json`, `edits_<date>.json` | The latest run and today's edits |
| `data/processed/saved_portfolios/paper/orders.json` | Append-only paper order log |

---

## Resume Instructions

1. Read `.paul/STATE.md`, starting with the 2026-12-07 entries at the top of Current Position.
2. Check the loop position: 10-07, 10-08 and 10-09 are at human-verify.
3. Run `/paul:resume` or `/paul:progress`.

---

*Handoff created: 2026-12-07*
