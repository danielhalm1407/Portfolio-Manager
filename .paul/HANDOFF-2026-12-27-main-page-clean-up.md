# Handoff: cleaning up the main put-hedging page

**Date:** 2026-12-27
**Phase:** 13, Walk-forward validation harness. The page was last restated in plan **13-08**. 13-06 was the earlier test of hedge size and step selling, and 13-09 is Appendix D.2. This clean-up is the next free number, **13-10**.
**Status:** first round of edits done locally on 2026-12-27, awaiting Daniel's review. Plan: `.paul/phases/13-walk-forward-validation/13-10-PLAN.md`. Appendix D.2 was published the same day (pull request 22), before these edits, so the note below about its dead link is settled.

## The goal

A main page that is ready to show, finished in one short, time-boxed session. Appendices A to D come later, in their own session.

- Work through Daniel's list in the order given, and stop at the time limit Daniel sets.
- Visual and text edits only. No new simulations, no new findings, and no change to the strategy.
- If an edit needs a new run or would change an appendix, write it under "Left for later" below and move on.
- Keep planning light: one short 13-10 plan listing the agreed edits, then do them.

## The files

| Item | Place |
|---|---|
| Text | `research/put_option_hedging/put_hedging_report.md` |
| Builder | `src/pipelines/put_hedging_report.py`. `FIGURE_AT` places most figures under headings |
| Shared charts | `src/pipelines/option_grid_figures.py`, `src/portutils/viz/theme.py`, `src/portutils/viz/legend_filters.py` |
| Page | `docs/put-hedging/index.html`, generated, never edited by hand |
| Local view | `http://127.0.0.1:8766/put-hedging/index.html`, while the server from the earlier session runs |

Rebuild from the repository root, in Git Bash:

```bash
PYTHONPATH=".;src" PYTHONIOENCODING=utf-8 OPENBLAS_NUM_THREADS=1 ~/miniconda3/envs/venv-stats/python.exe -m pipelines.put_hedging_report
```

If the local page does not open, serve it again:

```bash
~/miniconda3/envs/venv-stats/python.exe -m http.server 8766 --bind 127.0.0.1 --directory docs
```

## The page as it stands

Reordered on 2026-12-27 at Daniel's request, along the lines of a research paper.

1. Abstract, with an italic link to the results, and the main limitations
2. Introduction: strategy design and motivations
3. Methodology: choosing the optimal parameters (strike and drawdown trigger)
4. Results: the primary results, then the discussion of robustness over the crisis, calm, mixed and 2026 periods
5. Conclusion: a final evaluation, then the primary limitations
6. Appendices

## Daniel's preferences for this page

- **Headings:** plain statements are fine. A heading that makes a claim must sound like something a person would say. Too many action titles read as AI writing.
- **Wording:** "I", never "we". No em dashes, no capitals for emphasis, British spelling. Daniel's own committed wording stays as it is.
- **Results:** medians, not means. The worst 10% is shown for all windows only. Say "in-sample", and claim nothing beyond what was tested.
- **Charts over tables** where a chart can carry the comparison. Reuse the shared builders and the fixed colours: SPY is always blue.
- **Hovers:** a trade's hover shows that trade alone. Every legend row must work.
- **Equal budgets:** every strike spends the same premium. The strategy followed is 0.90×, sold after an 8% fall, at 75% of the budget.
- Before a large round of retitling, show the list first and change nothing until Daniel approves it.

Load these skills before editing: `put-hedge-strategy`, `figure-conventions`, `publish-writing-style`.

## Things to watch

- **Shared chart code also draws the appendices.** Add an option that is off by default. If a shared builder changes, rebuild Appendices C, D and D.2 and check that they still look right.
- **Renaming a heading breaks things in two places:** its phrase in `FIGURE_AT`, and links to it from the appendices. Search for the old link before renaming.
- **The page links to Appendix D.2, which is not published.** Section "The next step is to test whether to re-hedge at a lower strike" has the sentence. Before publishing, either publish D.2 as well or take the sentence out. Otherwise the link is dead.
- **The earlier session is still finishing Appendix D.2** in this same folder. It edits only `put_hedging_steps_report.md`, `put_hedging_steps_report.py` and their test. Its addition to `put_hedging_report.py` (`fresh_step_cash`) is already in the file. Leave those alone.
- **Other uncommitted work belongs to other sessions:** the scoring console (`app/`, `config/settings.yaml`, the score-commentary skills), the longer data history, and `data/outputs/live/`. Do not commit it with the page.
- Never commit `data/processed/price_store/long_history_*` or any `schwert*` file.

## Git

- The checkout is on `feat/put-hedge-self-financed`. Its pull request, #21, is merged, and `origin/master` holds everything committed so far.
- Nothing since `dfb2c33` is committed, so the put-hedge edits, D.2 included, exist only on this laptop.
- Commit, push or publish only when Daniel asks. Then start a new branch from a freshly fetched `master`, without a force-push, and stage the put-hedge files by name.
- This site publishes from `master:/docs`. The separate `equity-put-hedging` repository publishes from its own `main:/docs`, and is filled by `python -m pipelines.export_put_hedging <clone>`, which removes the Quant Guild comparison.

## Before calling it done

1. Rebuild the page and read it once from top to bottom.
2. Open it at desktop and phone width. Hover over each kind of marker, click each legend row, and check for console errors.
3. Check every link to an appendix.
4. Run the tests in `tests/test_put_*.py` and `tests/test_funded_policy.py`.
5. Run `git status docs`, and confirm that no page changed that was not meant to.
6. Optional, if time allows: open each appendix once to look for anything visibly broken. Record it below and do not fix it.

## Left for later

- Appendices A to D: visual edits.
- The blank gap above the lead chart on a phone. Parked by Daniel on 2026-12-27.
- "About" before a number in Appendices A to D. Only the main page was changed.
- Appendices A and B keep title-case chart titles. Pass `sentence_titles=True` to `build_report` when they are revised.
- `fig_equity_drawdown` and `equity_drawdown_points` in `src/pipelines/put_hedging_v2_report.py` are no longer drawn on any page, and remain with their tests. The four old `docs/optimisation/figures/ext_fresh_{all,drawdown,mixed,calm}.html` files are no longer rebuilt.
- Offered to Daniel and not taken up: turning the remaining two tables on the main page into charts, and testing the step down at 8% as the main strategy.
- The economic justification now opens the main page's introduction. Its Treasury and gold figures are typed in, not filled from code: Yahoo adjusted closes, read on 2026-12-27 (TLT and SPY over 2022; GLD, TLT and SPY from 27 January to 30 March and 6 October to 15 December 2026). TLT rose 7% in the autumn sell-off, so do not write that bonds failed to diversify in 2026.
- Appendix C has a typo, "demonstrateted", in "Previous observations motivate this analysis", which the main page now links to.
