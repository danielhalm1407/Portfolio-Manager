---
name: strategy-simulation
description: How to simulate, record and explain a trading strategy in Portfolio-Manager with the shared engine, fills, trade blotter and return attribution. Use automatically whenever adding or changing a strategy, hedge, rule, overlay, sweep or backtest, comparing strategy variants, producing a trade blotter or trade table, or attributing a return to its parts, in src/portutils/strategies, src/portutils/portfolio, src/pipelines or research, even when the user only asks to "test", "run" or "try" an idea. Load figure-conventions as well when the result will be charted.
---

# Simulating a strategy

The aim is that two strategies built months apart can be put side by side, and that every number on a page can be traced to a fill. Use the shared parts below, extend them when they fall short, and write something new only when nothing fits.

## Before writing code

1. Search for an existing part: `grep -rnE "^(def|class) " src/portutils src/pipelines | grep -i <topic>`. Read the ones that match.
2. Say in the reply which parts are reused, which are extended, and what is new with the reason. One line each is enough.
3. Extend a shared function with an option that is off by default, so published pages and earlier results do not move. Never copy a shared function into a pipeline to change a few lines.

## The parts to use

| Need | Use |
|---|---|
| Run a strategy day by day | `src/portutils/portfolio/simulator.py::PortfolioSimulator` |
| Decide trades | A subclass of `src/portutils/portfolio/rules.py::RebalanceRule`. Option hedges subclass `src/portutils/strategies/rules/options.py::OptionOverlayRule` |
| Pay for options by selling the underlying, or reinvest proceeds | `src/portutils/strategies/rules/options.py::SellToFundRule` |
| Run one SPY put hedge | `src/pipelines/option_grid_sweep.py::run_config` |
| Run it as published: self-financed, 2% a side, 75% size, proceeds into SPY | `src/pipelines/option_grid_sweep.py::run_funded` |
| Long history with many option legs | `src/portutils/portfolio/narrow_ledger.py::NarrowLedger`, or the run takes minutes instead of seconds |
| Per-day results, with state, drawdown, multiple and implied volatility | `src/pipelines/option_monetisation_batch.py::build_series_frame` |
| Name each trade day: OPEN, ROLL, STEP or MONETISE | `src/portutils/strategies/scoring.py::classify_option_events` |
| Holdings after each trade | `src/portutils/strategies/blotter.py::positions` |
| Profit banked by each trade | `src/portutils/strategies/blotter.py::realised_gains` |
| Cost basis of the underlying, net of cash | `src/portutils/strategies/blotter.py::cost_basis` |
| The Quant Guild classroom put rule, as taught or at modelled prices | `src/portutils/strategies/ratchet.py::ratchet_put` |
| Readable trade blotter | `src/portutils/strategies/blotter.py::trade_log` |
| Return split between the underlying and its options | `src/portutils/strategies/attribution.py::hedge_attribution` |
| Return split across several holdings | `src/portutils/analysis/performance.py::ReturnAttribution` |
| What moved one put's price | `src/portutils/strategies/attribution.py::attribute_leg` |
| Save a run for the console | `src/portutils/portfolio/run_records.py::records_from_simulator` |

## Rules that always hold

- **Every trade is a booked fill.** A strategy proposes trades and the simulator books them. Do not compute a strategy's return as weights times returns when it could be simulated. If a shortcut is unavoidable, say so where the number is shown.
- **The fills are the source of truth.** Holdings, cash, blotters and attribution are read back from them, never from what the rule believes.
- **No free money.** Cash never goes below zero unless borrowing is the subject and is charged for. Check it on every run.
- **State the costs.** Say whether fills include a bid/ask spread and slippage, and at what size.
- **No looking ahead.** A decision uses prices up to that day only. Weights after a trade earn from the next day.
- **Fix rules and parameters in the plan before seeing results,** and label anything chosen afterwards.
- **Same windows, same costs, same start** for every variant compared, with a baseline beside them.

## The trade blotter

Every strategy that is reported has one, saved to `data/outputs/<study>/blotter/` and shown on its page. Each row says:

- **What:** date, event, and for each leg the number, strike and price.
- **Why:** the numbers the rule tested that day. For a put hedge, the underlying's drawdown from its reference high, the put's value as a multiple of its cost, and implied volatility.
- **What is left:** options held, units of the underlying traded and held, and portfolio value.

A strategy with a different trigger shows that trigger instead. `trade_log` covers option hedges, so give other strategies the same three groups.

## Tests

- The trigger fires only when its condition holds, and at the right size.
- Cash never goes negative, and holdings agree with the rule's own state on the last day.
- Attribution parts add up to the total on every day.
- With the new option off, earlier results are unchanged.

## Before handing back

1. Are the reused, extended and new parts named?
2. Does every variant have a blotter with what, why and what is left?
3. Do the attribution parts add up?
4. Do the existing tests still pass?
