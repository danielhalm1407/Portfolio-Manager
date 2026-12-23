---
description: "Phase 18 scoping doc — views to weights"
phase: 18-views-to-weights
type: Context
about: "Portfolio-Manager"
---

# Views to weights

PAUL phase 18, milestone v0.3 (see [ROADMAP](../../ROADMAP.md)). Moved here from `.claude/plans/` on 2026-12-14; this copy is canonical.
Turn the theme briefs in [research/themes/](../../../research/themes/current-view.md) into target weights. Each argument from the commentary becomes a quantified change in expected return or in scenario probability, and an optimiser turns the result into tilts around the strategic weights in [config/target_books.yaml](../../../config/target_books.yaml).

Status: **design, not started**. Two approaches are open (see Decisions); the user has not chosen.

**Upstream:** [theme-scoring-console.md](../17-theme-scoring-console/CONTEXT.md) comes first. Most commentary is qualitative, so source × theme scores (−100 to +100, backed by quotes) are the evidence this plan calibrates into returns or scenario weights.

## The problem with promoters and detractors

Counting arguments for and against gives every argument one vote. A specific, well-reasoned claim counts the same as a passing remark, and ten pieces from one firm count as ten voices. The replacement must:

- size each argument by its mechanism (an earnings revision, a rate move times duration, an oil move times earnings sensitivity), not by how loudly it was put;
- merge sources from the same house before combining;
- weight sources by their track record once forecasts start to resolve.

## Approach A: Black–Litterman (Gaussian)

1. **Prior.** Market-implied expected returns π = δΣw_mkt, from the shared price store's covariance and the benchmark weights. With no views, the optimiser returns the benchmark.
2. **Views.** Each argument becomes a row: P (which assets), q (the return it implies), ω (its noise: the source's reliability times how specific the claim is).
3. **Posterior.** Closed form: precisions add and means are precision-weighted. Sequential updating is a Kalman filter on μ, with process noise so old views fade.
4. **Weights.** Mean-variance on the posterior mean and covariance, with tilt bands around the strategic weights.

Strength: closed form, every number traceable. Weakness: it can only express normal beliefs. No bimodality (Sehgal's capex call), no skew, no fat tails.

## Approach B: Scenarios with discrete Bayesian weights

1. **Scenarios.** 3–6 joint macro scenarios, e.g. AI capex re-accelerates, AI financing bust, inflation re-accelerates, oil shock, soft landing. Each gives a 12-month return for **every** asset at once, so the correlations between assets live inside the scenarios.
2. **Within-scenario spread.** Each scenario is a kernel: its returns plus noise drawn with the historical covariance, scaled down. The result is a mixture of normals, which is a kernel density estimate centred on the scenarios. It can be bimodal, skewed or fat-tailed.
3. **Scenario weights.** Discrete Bayes: p(scenario | views) ∝ p(views | scenario) · p(scenario). Each view says how likely it would be under each scenario. No MCMC is needed, because there are only a handful of scenarios to sum over.
4. **Weights.** Draw thousands of returns from the mixture and optimise on the draws directly. Expected log growth (fractional Kelly) or mean subject to CVaR, with tilt bands. Neither needs normality.

Strength: expresses the shapes the commentary actually describes, and is simpler to explain. Weakness: the scenario returns are judgement calls, and the scenario list must be maintained.

## Shared pieces

| File | Role |
|---|---|
| `config/views.yaml` | Evidence rows: hand-written first, later LLM-extracted by `theme_scan.py` and approved by the user |
| `config/scenarios.yaml` | Approach B: scenarios, prior probabilities, per-asset returns |
| `src/portutils/strategies/views.py` | Pure maths: posterior (A) or scenario reweighting (B), mixture sampling |
| `src/portutils/strategies/optimise.py` | Pure maths: mean-variance, Kelly and CVaR optimisers with tilt bands |
| `src/pipelines/build_tilts.py` | Writes `data/outputs/tilts/<date>.json` |

Calibration: every view is logged with what it predicts. Forecasts of observables (EPS, Fed decisions, capex figures) resolve within months and feed each source's reliability. Learning those reliabilities jointly is the one place MCMC would earn its keep, once enough history exists.

## Maths appendix

The full derivation of the Bayesian update is in [views-to-weights-maths.md](MATHS.md). It covers Bayes' rule, where π comes from, τ, completing the square, the normalising constant and what p(q) is, the sequential update, and the matrix form. It is worked with one asset and two views.

In Obsidian, `![[views-to-weights-maths]]` on its own line would show the note inline here. The standard link above is used instead because VS Code's preview has no transclusion.

## Progress Log

| Date | Step | Status | Note |
|---|---|---|---|
| 2026-12-14 | Plan and maths appendix | done | Design only; no code |
| 2026-12-14 | Re-sequenced | done | Theme scoring console comes first; it feeds this plan's evidence rows |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-14 | Size arguments by mechanism, merge same-house sources, weight by track record | Replaces promoter/detractor counting (user request) |
| 2026-12-14 | Approach A vs B | **Open.** User questioned whether a normal is the right shape; B handles bimodality and skew |
