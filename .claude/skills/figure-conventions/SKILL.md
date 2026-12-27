---
name: figure-conventions
description: Chart conventions for Portfolio-Manager, covering which shared figure builder to use, colours, markers, hovers, legends and checks. Use automatically whenever creating or editing any Plotly figure, chart, panel, legend, hover text or published page in this repository, in src/pipelines, src/portutils/viz, src/portutils/console, app or research, and whenever the user asks for a figure, plot, chart, visualisation or attribution chart. Load strategy-simulation as well when the figure shows a simulated strategy.
---

# Figures

A reader should recognise a chart from one page on the next. Reuse the builders below, and add an option to one of them before writing a new layout. For general chart craft, the `dataviz` skill applies, but the colours and builders here take priority over its defaults.

## Before drawing

1. Find the closest existing figure: `grep -rnE "^def fig_|^def make_" src/pipelines src/portutils research`.
2. Use it as it is, or extend it with an option that is off by default. Write a new builder only if the question is different, and put it beside the related ones so the next page can use it.
3. Never build a private copy of a shared chart inside one page's pipeline. That is how detail gets lost.

## Builders

| Question | Use |
|---|---|
| How did option hedges behave over time? | `src/pipelines/option_grid_figures.py::fig_moneyness_stack`. Pass `positions=True` when the rule trades the underlying or changes how many options it holds |
| Which strategy did better, and where did its return come from? | `src/pipelines/option_grid_figures.py::fig_equity_and_attribution`: every strategy's value above, its attribution below. Use this one in the main text |
| The same attribution, one panel per strategy | `src/pipelines/option_grid_figures.py::fig_hedge_attribution`. Use this one in an appendix, with the blotters |
| Is monetising the options lowering what the underlying cost? | `src/pipelines/option_grid_figures.py::fig_cost_basis`: price and cost basis, units held, value |
| What moved one put's value? | `src/pipelines/option_grid_extension.py::fig_attribution` |
| Which holdings made the return? | `src/pipelines/rebalance_study.py::fig_attribution` |
| Which strategy or strike is higher, on several measures, and is it above SPY? | `src/pipelines/option_grid_figures.py::fig_levels`, filled from the page's own tables in `src/pipelines/put_hedge_levels.py`. Use it instead of a table of numbers: one panel per measure, a ring and a filled circle for two readings of the same strategy, and SPY as a line. Keep a table only for lookups, such as definitions and lists of trades |
| Score by strike, trigger or window | `src/pipelines/option_grid_figures.py::fig_score_grid`, `src/pipelines/option_grid_figures.py::fig_pooled_contour`. For surfaces that are compared, pass `limits`, `centre` and `values` so that they share one scale and print the tested scores. For the score, maximum drawdown or ending equity with buttons for the median, the worst 10% and 20% and the type of window, use `src/pipelines/put_hedging_report.py::surface_tabs` |
| Lines or stacked areas from a table | `src/portutils/viz/dash_timeseries_app.py::make_level_figure` |
| The same chart over several periods, chosen by a button | `src/portutils/viz/legend_filters.py::as_tab`, with `TAB_SCRIPT` last on the page. One whole figure per period, each counted from its own first day |
| Strategies compared by outcome (worst, median, best) and type of window | `src/pipelines/put_hedging_v2_report.py::fig_measures`, one panel per measure, each with its own worst and best. `outcome_marker` keeps one diameter per outcome, so size never means the type of window |
| Median score by strike, with fitted curves, for all windows and each type | `src/pipelines/option_grid_figures.py::fig_strike_medians`, with `TEXTURE_SCRIPT` on the page. White markers: solid = all, ring = drawdown, dots = mixed, hatching = calm |
| Dated events on a time axis | `src/pipelines/option_grid_figures.py::add_event_lines` |
| Publish a page | `src/pipelines/build_report.py::build_report` |

## Colour

All colours come from `src/portutils/viz/theme.py`. Do not type a new hex code into a pipeline.

- **The underlying is always blue,** `CATEGORICAL[0]`. No strategy or option takes it.
- **Puts take their strike's colour** from `src/portutils/viz/theme.py::put_strike_colour`, whenever colour means the strike or the instrument.
- **Where each strike has its own panel,** every put is the same orange, `CATEGORICAL[1]`, and the other colours are left for what is being explained, as in `fig_attribution`.
- **Dated events** open on War and diplomacy and on AI and markets. Data notes start hidden.
- **Strategies on the same strike** take `CATEGORICAL[1:]` in order, and keep the same colour in every figure on the page. For put sales and reinvestment use the specific convention below.
- **Tickers** use `src/portutils/viz/theme.py::ticker_colour_map`.
- **Totals and reference lines** use `INK`. Unexplained remainders use `RESIDUAL_COLOUR`.
- Colour means one thing per figure, and the sub-title says what.

## Put sales and reinvestment

Use `PUT_HEDGES` and `QUANT_GUILD_COLOURS` from `src/portutils/viz/theme.py`. Keep this order in legends, figure panels, comparison tables and trade blotters. Omit absent series without changing the order of the others. Display the trigger and destination of proceeds in full.

| Series | Colour |
|---|---|
| SPY | Blue |
| Blind roll | Same orange as selling at 8% into cash, at `BLIND_OPACITY`. Keep the usual fill and shape for each trade or environment |
| Sell all at 8%, into cash | Solid orange |
| Sell all at 5%, into SPY | Red |
| Sell all at 8%, into SPY | Amber |
| Sell in thirds, into SPY | Yellow |
| Step down at 5%, into SPY | Deep green |
| Step down at 8%, into SPY | Light green |
| Quant Guild rule | Purple |
| Quant Guild rule, puts at modelled prices | Pink |

## Return attribution

- **Colour is the strategy,** the same one its value line has. This is the one place where the underlying's return is not blue, as blue stays with the benchmark line.
- **Strength is the instrument:** the underlying is filled more strongly and its options more lightly, from `INSTRUMENT_STRENGTH` in the theme.
- **Texture is realised or unrealised:** solid is banked, a diagonal hatch is still held. The fill comes from `src/portutils/viz/theme.py::split_fill`, which the portfolio console uses as well. Where two strategies overlap, they hatch in opposite directions. Realised stacks nearest zero.
- **Lines are totals:** solid is the realised total, dashed is realised plus unrealised, both in the strategy's colour, as in the console.
- **Each strategy has its own legend section** under its name: the two totals, then SPY realised, SPY unrealised, puts realised and puts unrealised. The section is listed only while the strategy is drawn (`section` in `tag`).
- The hover also says how many units and how many options are held. A trade's hover gives held before, traded and held after, for both, and its value in dollars and in points. The sub-title says what a point is worth.
- Daily charts show trading days only. `enable` takes the days drawn and cuts weekends and holidays from the axis.
- To show a recovery, pass `start` to the same builder. It counts from that day without restarting the run.
- Split realised from unrealised with `src/portutils/strategies/attribution.py::hedge_attribution`, never by eye or by weights.
- Fill the areas of one strategy when the chart opens and show the others as their two total lines (`shaded` in `fig_equity_and_attribution`). Overlapping areas are hard to read, and each strategy's areas are one legend click away.
- Compare strategies on one chart, opening on two. Side-by-side panels do not show which one did better.

## Trades on a chart

- Mark every trade, in every panel that shares the time axis.
- Shape shows the kind of trade, from `EVENT_SYMBOL` and `STEP_SYMBOL` in `src/pipelines/option_grid_figures.py`: up-triangle opens, diamond rolls, square steps down, down-triangle sells.
- The hover comes from `src/pipelines/option_grid_figures.py::event_customdata` with `EVENT_HOVER`, or `POSITION_HOVER` when holdings change. It always gives the underlying's drawdown that triggered the trade, the put's value as a multiple of cost, implied volatility, and the position left. A marker that says only "Sale" is not finished.
- For reviewed puts, build every panel's marker through `trade_hover` and `event_customdata`, including the premium multiple and invisible hover targets. Use `trade_date` for the event, reference and purchase dates (3rd Oct 2018). Verify the same trade across panels with `tests/test_put_review.py`. Only the four-panel stack repeats individual trade types under each strategy. Other charts get one Trade markers circle per strategy alongside the shared trade types.
- Away from a trade or a dated event, one box lists every visible series on that day, attribution parts included. On a trade or an event, only that one shows, and an event's text never appears elsewhere on the chart. `src/portutils/viz/legend_filters.py::enable` and its script do both, so write each line's hover text without the date, which heads the box.
- Publish the trade blotter with the chart (see the `strategy-simulation` skill).

## Layout

- Title through `src/pipelines/option_grid_figures.py::_set_title`, in sentence case, which `build_report(sentence_titles=True)` applies to every title on the page through `src/portutils/viz/theme.py::apply_sentence_case`. Add a proper noun to `PROPER_NOUNS` there if it loses its capital. The sub-title gives the sample, what colour and shape mean, and the cost assumption. It must match the run: do not leave "no bid/ask" on a chart that includes one.
- Legends go beside the plot (`src/portutils/viz/theme.py::apply_side_legend`) or below it (`src/pipelines/option_grid_figures.py::apply_bottom_legend`), never on top of the data. Every key a reader sees, including marker size, is a legend entry they can click.
- Each kind of trade (open, roll, step, monetise), instrument and realised or unrealised part has its own switch in the legend. Give a trace every key it depends on with `src/portutils/viz/legend_filters.py::tag`, call `src/portutils/viz/legend_filters.py::enable`, and add `FILTER_SCRIPT` to the page.
- Give a main figure its own sub-heading, so the contents list links straight to it.
- Label all series of a kind or none.
- Every date axis shows month and year, beneath every panel of a stack. `src/portutils/viz/theme.py::apply_export_spacing` does this at export, so do not set date formats in a builder.
- To open a stack on chosen runs and leave the others in the legend, pass `opened` to `fig_moneyness_stack`.
- Write "Implied volatility" in labels, never "real IV".
- A chart that compares more than two strikes opens on 0.80× and 0.95×, with the rest in the legend. `fig_moneyness_stack` does this by itself (`OPEN_STRIKES`).
- With more than about three crowded series, open on the main ones and leave the rest in the legend.
- Stacked parts must add up to a visible total line. Panels being compared share one scale.
- A wide blotter breaks out of the text column, so that no column is hidden behind a scroll bar on a desktop.
- Heights for stacked panels come from `STACKED_FIGURE_HEIGHT` in the theme.
- Finish with `_inline_theme`. `build_report` applies the published theme.

## Before handing back

1. Rebuild the page and open it in a browser, at desktop and phone width.
2. Hover over one marker of each kind, then over empty space in each panel, and read every line. No raw `%{customdata}`, no blanks, no series missing.
3. Click each legend row.
4. Check that no other published page changed: `git status docs`.
5. For words around the figure, load `publish-writing-style`.
