# Handoff: put hedge V2 published as Appendix D

> **Current plan:** [13-06-PLAN.md](phases/13-walk-forward-validation/13-06-PLAN.md) has the strategy, the tests, the results and the next checks. This file says where the work stands and how to pick it up. Where they differ, the plan is right.

**Date:** 2026-12-24
**Status:** everything the user asked for is built and tested. 13-06 is applied, and `/paul:unify` has not been run.
**Replaces for resuming:** `HANDOFF-2026-12-22-put-hedge-v2.md` and `HANDOFF-2026-12-23-quant-guild-put-rules.md`, which remain as background.

## Where things are

| Item | Place |
|---|---|
| Branch | `claude/loving-shannon-nzsszo`, merged into `master` through pull requests |
| Worktree | `.claude/worktrees/put-hedge-v2`. The main checkout is on `master` and has the user's own uncommitted work |
| Write-ups | `research/put_option_hedging/put_hedging_v2_report.md` (Appendix D), `put_hedging_v2_appendix.md` (Appendix D.1) |
| Page builder | `src/pipelines/put_hedging_v2_report.py` |
| Shared figures | `src/pipelines/option_grid_figures.py`, `src/portutils/viz/legend_filters.py` |
| Accounting | `src/portutils/strategies/attribution.py`, `blotter.py` |
| Quant Guild rule | `src/portutils/strategies/ratchet.py` |
| Conventions | Skills `figure-conventions` and `strategy-simulation` |

## What the study found

All results are in-sample with modelled option prices.

- 75% of the original hedge size passes both cost limits the user set (2 points in the median year, 5 points in a year without a sale).
- Of the new selling rules, stepping down to a lower strike protects best against bad drawdowns, yet it ends slightly behind SPY from 2006 to 2026 and well behind from January 2022.
- The Quant Guild rule returns 91.1% from January 2022 as taught and 54.3% with puts at modelled prices, against 52.4% for SPY. Most of its advantage is the price it assumes for the put.
- From the March 2009 low to the end of 2010, every rule gained less than SPY.

## Decisions made by the user

- All proceeds go into SPY, with no upside cap. The 3% cash reserve was set aside, not rejected.
- V2 is Appendix D of the main put-hedging report, with one figure on the main page.
- The attribution charts open with areas for stepping down only. Every other rule opens as two lines, realised and realised plus unrealised (`SHADED` in the page builder). The panels in Appendix D.1 keep their areas, as each rule has its own panel there.
- Daily charts show trading days only.

## Do not start without the user's word

1. Stepping down from an 8% trigger, to separate the trigger from the stepping. It would be chosen after seeing these results, so it needs the out-of-sample test.
2. The 3% cash reserve.
3. A date range the reader can choose. The approach is in the plan under "Next checks".

## Known and not fixed

- On a phone, chart titles and sub-titles are cut at the right edge, and the 2022 legend runs slightly off it.
- The Appendix D page is about 11.6 MB, or about 2 MB as sent by the server.

## How to work on it

Use the `venv-stats` Python with `src` and the repository root on `PYTHONPATH`, and keep each file's line endings.

```bash
python -m pipelines.put_hedging_v2_report    # about 40 seconds; --values prints the numbers
python -m pipelines.put_hedging_report       # only if a number the main report quotes has changed
python -m http.server 8765 --bind 127.0.0.1 --directory docs
```

To resume in a new session: "Read `.paul/HANDOFF-2026-12-24-put-hedge-v2-published.md` and tell me the next step."
