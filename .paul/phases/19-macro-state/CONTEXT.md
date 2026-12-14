---
description: "Phase 19 scoping doc — macro-state updating (pinned)"
phase: 19-macro-state
type: Context
about: "Portfolio-Manager"
---

# Views to weights: macro-state updating (pinned)

PAUL phase 19, milestone v0.3 (see [ROADMAP](../../ROADMAP.md)). Moved here from `.claude/plans/` on 2026-12-14; this copy is canonical.
**Status: pinned, 2026-12-14.** The user may step back from a fully Bayesian framework. What this note keeps is the useful part: distributions of outcomes, and updating only when a new piece of evidence genuinely moves conviction. Linked from [views-to-weights-maths.md](../18-views-to-weights/MATHS.md); part of [views-to-weights.md](../18-views-to-weights/CONTEXT.md).

## The structure

Update the macro **state**, not returns. Commentary, data, prices and past returns all become evidence about the state.

```
latent state S (e.g. Fed path, AI-capex regime) ──► future returns r
        │
        ├──► observed: data releases (CPI, payrolls, capex guidance)
        ├──► observed: market prices (futures, curve, spreads)
        └──► observed: commentary (the scored views)
```

1. Update the state: p(S | observed) ∝ p(observed | S) · p(S).
2. Push it through to returns: p(r) = Σ_S p(r | S) · p(S | observed).

The states are the scenarios of Approach B in [views-to-weights.md](../18-views-to-weights/CONTEXT.md): commentary, data and prices all feed the same scenario weights, each through its own likelihood.

## The rate-hike example

Two separate pieces are needed, and neither is "p(hike | the return distribution)":

- **p(hike):** from fed funds futures or OIS, which price the market's own probability. Updated with data: p(hike | CPI) ∝ p(CPI | hike) · p(hike).
- **p(r | hike):** the forward link, estimated from history: event studies of equity moves on FOMC surprises, duration for bonds, oil beta for energy.

Illustrative numbers (made up):

| Step | Hike | Skip | Equity mean |
|---|---|---|---|
| Futures-implied probability | 60% | 40% | |
| 12-month equity return in each case | +4% | +10% | 0.6×4 + 0.4×10 = **6.4%** |
| Soft CPI: p(soft \| hike) = 0.3, p(soft \| skip) = 0.7 | 0.18 | 0.28 | |
| Renormalised | 39% | 61% | **7.7%** |

"How likely is a hike given what markets did?" is legitimate Bayes too: it is how futures-implied probabilities work. But future returns are never conditioned on, because they are not yet observed.

**Only surprises count.** An expected hike is already in today's prices. Every input is measured against the market-implied baseline, as π does for expected returns.

## What each kind of quant data is for

| Data | Best use | Why |
|---|---|---|
| Past returns | Volatilities and correlations (Σ) | Second moments are estimated well |
| Past returns | A weak prior on mean returns | Means are poorly estimated: 16%/√20 ≈ 3.6% standard error, which is τ |
| Past returns | Scoring sources | Too noisy: score sources on observables (Fed path, EPS, capex) instead |
| Futures, OIS, breakevens | The market's probability of each state | Gives the baseline that surprises are measured against |
| Valuations (P/E, earnings yield, CAPE) | Prior centre for multi-year returns | The strongest fundamental anchor over 5–10 years |
| Revisions, PMIs, claims, spreads | Likelihoods p(data \| S) | How likely each print is under each regime |
| Positioning, VIX, sentiment | Sizing short-horizon surprises | Crowded positioning amplifies the move |

Fundamentals and prices set the prior and update the state; commentary updates the state; past returns give the risk model; observable outcomes grade the sources.

## Update only when conviction is superseded

A practical rule the user favoured: do not re-weight on every piece of commentary. Re-weight when the posterior probability of a scenario moves by more than a set threshold (for example 10 percentage points), or when a new view falls outside the current distribution's central range, which is what p(q) in the maths note measures. This keeps turnover tied to genuine changes in belief.
