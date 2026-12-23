# PAUL Session Handoff

**Session:** 2026-11-13 → 2026-11-14
**Phase:** 13 — Walk-forward validation harness (13-02.2, extended well beyond its approved scope)
**Context:** The moneyness optimisation page was reworked end to end on the user's direction: the
2026 Iran-war window deepened (0.90× strike, price attribution, 8% vs 10% trigger, events, energy
diversifier with blotters), the page restructured into a six-part outline with an abstract, and the
robustness conclusion moved onto the MEDIAN score. All of it is committed and LIVE on GitHub Pages.

---

## Session Accomplishments

**Published (pushed to `master`, Pages built):** `aee8786` and `3b82b38`, plus the four commits that
were waiting from the previous session (`58ad56a`, `efa106c`, `6c42855`, `ee45666`).
Live: https://danielhalm1407.github.io/Portfolio-Manager/optimisation/

### 2026 window (Iran war) — `src/pipelines/option_grid_extension.py`
- 0.90× added to the illustrative strikes (now 0.95 / 0.90 / 0.80 / 0.70).
- **Price attribution**: new pure module `src/portutils/strategies/attribution.py`
  (`shapley_put_attribution`, `attribute_leg`) — Shapley split of a put's value change into spot,
  skew slide, vol level and time, plus a full-tenor counterfactual. Figure `y2026_attribution`.
  Finding: the March 30 trough came 5 trading days before the January legs expired; with full tenor
  the 0.80× put would have been worth 19.8× premium (vs 0.01×). Pricing is correct; timing is the issue.
- **8% vs 10% trigger** figures (`y2026_trigger_spy/qqq`): 8% fires on SPY (+10.3% vs +6.2%), fires a
  week earlier and worse on QQQ (+17.2% vs +18.9%).
- **Dated event lines** from `data/reference/events_2026_iran_war.csv` (sourced; toggleable by
  category; hover detail): war start 28 Feb, Ras Laffan 2 & 18 Mar, tanker records, ceasefire,
  blockade, MoU announced/signed/broken, merchant-ship attacks, diesel crack >$106, East-West
  pipeline, plus two "Data notes".
- **IV data anomalies found**: IBKR SPY IV prints 0.257/0.262 on 9–10 Feb and 0.244 on 17 Aug against
  a VIX of ~15–18 (normal gap is IBKR ≈3 pts BELOW VIX). Flagged, NOT removed. 9 Feb is every hedged
  run's equity peak, inflating 0.80× drawdown 9.8% → 12.5%. Table now reports both.
- **Energy diversifier**: XLE blotter (`diversifier_blotter`), fixed 80/20 split (`fixed_mix_equity`),
  put trade markers (OPEN/ROLL/MONETISE) and XLE buy markers on the energy figures, and the 80/20
  split across all six indicative windows (`energy_mix_windows`). Finding: the put budget only ever
  bought 1–5% XLE; 80/20 cut 2026 drawdown 9.1% → 4.6% but deepened COVID and barely helped GFC.

### Page mechanics — `src/pipelines/build_report.py`, `option_grid_figures.py`, `theme.py`
- **Generated values**: `{{token}}` in the write-up filled from `option_grid_extension.page_values()`;
  `build_report.fill_values` raises on any unresolved token.
- **Any-level sections**: `_split_sections(levels=...)` and `add_contents(top, depth)`; the moneyness
  page uses h1–h6. Other pages unchanged (verified by rebuild diff: CSS only).
- **Guard**: a figure key matching >1 heading now raises (it caused duplicated figure ids / empty boxes).
- **Colours**: `theme.put_strike_colour` orange→yellow ramp keyed on strike; `moneyness_styles` fades
  blind rolls to 0.6 opacity and dashes shallower triggers on the same strike.
- **Grids** sort numeric strike columns (0.70 first); `fig_grid_heatmap(aggfunc="median")`.
- **Strike scatter** colours by regime (3 legend entries), shows median crosses.

### Write-up — `research/validation/option_moneyness_optimisation.md`
- Restructured into the user's six-part outline (Introduction / Motivating configurations / Performance
  across windows / Key takeaways / Approach to optimisation / Evaluation) plus Reproducing.
- **Abstract** added: 0.85× strike with an **8%** trigger is the robust choice.
- Equal-budget section moved up; rank-correlation table replaced by a plain explanation.
- Random-window section: ranks on the **median**; figures = mean grid, median grid, scatter at 8%,
  pooled surface fitted to medians (optimum 0.86× / 7.3%). 3-D surface section removed.

### Tests
- `tests/test_attribution.py` (7 tests: attribution sums, signs, fill_values, styles, nested
  contents, multi-level split). Suite: **282 passed**, 1 known `ARM_LIVE` failure deselected.

---

## Decisions Made

| Decision | Rationale | Impact |
|----------|-----------|--------|
| Abstract states 0.85× / **8%**, not the user's 6% | Every robust measure picks 8% (median 1.22 vs 1.15, best lower quartile, 19/20 beat SPY); 6% only wins worst case (0.95 vs 0.94) | User asked for 6%; question was interrupted, never answered. **One-line change if they still want 6%** |
| Rank robustness on the MEDIAN across windows | User direction; the mean optimum (0.75×/20%) is one window's March-2020 aftermath | Median grid + median surface replace the mean surface |
| IV anomalies flagged, not filtered | Filtering changes every result using the series | Drawdown table shows with/without; decision on filtering open |
| Write-up numbers generated, not typed | User: "whenever we change results, commentary should update" | Qualitative sentences still hand-written — re-read after big result changes |
| Main sections as body h1 | Outline is 6 levels below the title; HTML stops at h6 | build_report gained level params |
| 10% stays the 2026 illustration trigger | Existing sections built on it; 8% shown as comparison | Could switch illustration to 8% later |
| `.claude/settings.json` excluded from commits | Change not made in this session's work | Still modified in working tree |

---

## Gap Analysis with Decisions

### 6% vs 8% in the abstract
**Status:** OPEN — awaiting user
**Reference:** `research/validation/option_moneyness_optimisation.md` (## Abstract)

### IV data anomalies (9–10 Feb, 17 Aug 2026)
**Status:** DEFER — flagged on page; filtering is a user decision
**Notes:** Check whether earlier history has similar single-day spikes vs VIX (yfinance ^VIX)
**Reference:** `data/processed/iv_long_history.parquet`, `IV_ANOMALY_DAYS` in option_grid_extension.py

### Tenor / roll timing
**Status:** CREATE (candidate for 13-02.x or 13-03)
**Notes:** Attribution shows deep-strike results hinge on where a fall lands in the 63-day cycle;
test longer tenor or rolling with weeks left.

### Concise-wording pass across the page
**Status:** INTENTIONAL — user said leave it undone

### Median pooled surface overshoot at 18% trigger
**Status:** INTENTIONAL (caveat in subtitle) — fit invents a trough between the 16% and 20% grid rows

### PAUL hygiene
**Status:** CREATE — 13-02, 13-02.1, 13-02.2 have no SUMMARY; STATE.md still says 2026-09-26.
This session's work exceeds 13-02.2's `<approved_scope>`; record it at UNIFY.

---

## Open Questions

1. 6% or 8% in the abstract?
2. Filter the anomalous IV prints, or keep flagging?
3. Switch the 2026 illustration trigger from 10% to 8% to match the conclusion?
4. Routes C (SPY to 1990 with VIX as IV) and D2 (semiconductors) from 13-02.2 — still wanted?

---

## Reference Files for Next Session

```
@.paul/phases/13-walk-forward-validation/13-02.2-PLAN.md
@research/validation/option_moneyness_optimisation.md
@src/pipelines/option_grid_extension.py
@src/pipelines/option_grid_figures.py
@src/pipelines/build_report.py
@src/portutils/strategies/attribution.py
@data/reference/events_2026_iran_war.csv
@.claude/skills/publish-writing-style/STYLE.md
```

---

## Prioritized Next Actions

| Priority | Action | Effort |
|----------|--------|--------|
| 1 | Get the user's answer on 6% vs 8%; edit abstract if needed, rebuild, push | 5 min |
| 2 | UNIFY 13-02, 13-02.1, 13-02.2 (SUMMARY files) and bring STATE.md / ROADMAP.md current | 1 session |
| 3 | Decide IV-anomaly handling (scan full history vs VIX first) | small |
| 4 | Plan 13-03 (CPCV out-of-sample), incl. tenor/roll-timing as a candidate axis | 1 session |

---

## State Summary

**Current:** Phase 13; 13-02 / 13-02.1 / 13-02.2 applied and published, none unified. Working tree
clean except `.claude/settings.json` (not ours).
**Next:** confirm 6%/8%, then UNIFY the three 13-02.x plans.
**Resume:** `/paul:resume` then read this handoff. Rebuild: `python -m pipelines.option_grid_sweep
--publish-only` (venv-stats Python). If a build hits MemoryError, the machine is out of RAM —
close other apps.

---

*Handoff created: 2026-11-14*
