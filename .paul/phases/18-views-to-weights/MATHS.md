---
description: "Phase 18 maths appendix — the Bayesian update step by step"
phase: 18-views-to-weights
type: Design
about: "Portfolio-Manager"
---

# Views to weights: the Bayesian update, step by step

PAUL phase 18, milestone v0.3 (see [ROADMAP](../../ROADMAP.md)). Moved here from `.claude/plans/` on 2026-12-14; this copy is canonical.
Maths appendix to [views-to-weights.md](CONTEXT.md). One asset, two views, every number worked. The multi-asset version replaces each scalar with a vector or matrix but follows the same steps.

Pinned extension: [views-to-weights-macro-state.md](../19-macro-state/CONTEXT.md) updates a macro state (Fed path, AI-capex regime) instead of returns directly, and says what each kind of quant data is for.

## 1. Bayes' rule, with the right symbols in it

The unknown is μ, the true expected return. The data is q, the view distilled from commentary.

```
p(μ | q)  =  p(q | μ) · p(μ)  /  p(q)
posterior    likelihood  prior    evidence
```

π never appears on the left of a "|" because nothing is uncertain about it. It is a fixed number that sits inside the prior as its centre:

```
p(μ) = N(μ ; π, s0²)     with s0² = τσ²
```

So "the prior" does not mean "the probability that π = 6%". It means: before reading any commentary, my belief about μ is a bell curve centred on π = 6% with spread s0. You evaluate it by plugging a candidate μ into the normal density, with π as a known constant.

μ is continuous, so p(μ = 6%) is a density, not a probability. The probability of any exact value is zero; only intervals carry probability.

## 2. Where π comes from: reverse optimisation

The question is: what expected return would make today's market weights the optimal mean-variance portfolio? Maximising wᵀμ − (δ/2)wᵀΣw gives w* = (δΣ)⁻¹μ. Running that backwards with the market's actual weights:

```
π = δ · Σ · w_mkt
```

With one asset that is the whole market (w = 1), this reduces to π = δσ². δ, the market's risk aversion, is backed out from a long-run excess return and the market's variance:

```
δ = (E[r_mkt] − r_f) / σ_mkt²  =  0.06 / 0.16²  ≈  2.34
π = 2.34 × 0.0256              ≈  6.0%
```

π is deterministic: market weights, covariances and one judgement call (δ). Strictly, it is an excess return over cash. It is only a sensible starting centre. With no views, the optimiser hands back the market portfolio, so every tilt traces to a view. Historical means or cash plus a risk premium would also work as centres.

Making π uncertain means putting a distribution on δ, which needs a "hyperprior" p(δ) with parameters of its own. Every Bayesian model stops that chain somewhere with a fixed number. Black–Litterman stops at π.

## 3. τ: how much the anchor is worth

If you estimated μ by averaging T years of returns, its standard error would be σ²/T. So τ ≈ 1/T. τ = 0.05 says "my anchor is about as reliable as a 20-year sample average".

```
s0 = σ · √τ = 16% × √0.05 ≈ 3.6%      s0² = 12.96 (in %²)
```

## 4. The first view: the update, line by line

Work in percentage points. The view is Morgan Stanley (Wilson): q = 12, with noise ω = 6, so ω² = 36.

**Prior** (π = 6 plugged in):

```
p(μ) ∝ exp( −(μ − 6)² / (2 · 12.96) )
```

**Likelihood.** If the true mean were μ, the view would be centred on μ with noise ω. q = 12 is fixed and μ varies:

```
p(q=12 | μ) ∝ exp( −(12 − μ)² / (2 · 36) )
```

**Multiply.** The exponents add:

```
−½ [ (μ − 6)²/12.96  +  (12 − μ)²/36 ]
```

**Expand and collect the terms in μ:**

```
−½ [ μ²(1/12.96 + 1/36)  −  2μ(6/12.96 + 12/36)  +  (6²/12.96 + 12²/36) ]
=  −½ ( Aμ² − 2Bμ + C )

A = 1/12.96 + 1/36    = 0.07716 + 0.02778 = 0.10494
B = 6/12.96 + 12/36   = 0.46296 + 0.33333 = 0.79630
C = 36/12.96 + 144/36 = 2.77778 + 4.00000 = 6.77778
```

### Completing the square

In general, completing the square rewrites a quadratic so that x appears only once, inside a squared bracket:

```
ax² + bx + c  =  a(x − h)² + k,     with h = −b/(2a),  k = c − b²/(4a)
```

For example, x² + 6x + 5 = (x + 3)² − 4. The rewrite shows where the quadratic is centred (x = −3) and how curved it is (a). Everything else collapses into the leftover constant (−4).

A normal density is exp(−(μ − m)² / 2v), so its exponent is a quadratic in μ. Multiplying the prior by the likelihood added two such exponents and gave the messier quadratic above. With a = A, b = −2B and c = C, the general formula gives h = B/A and k = C − B²/A:

```
−½ ( Aμ² − 2Bμ + C )
=  −½ [ A(μ − B/A)²  +  (C − B²/A) ]
=  −½A(μ − B/A)²  −  ½(C − B²/A)
```

The first term is the only one that involves μ. Rewrite ½A to read the variance straight off it:

```
−½A(μ − m)²
=  −(μ − m)² · A/2
=  −(μ − m)² / (2/A)
=  −(μ − m)² / (2 · (1/A))          ← the same form as −(μ − m)² / (2v)
```

So this is exactly the shape of a normal with mean m = B/A and variance v = 1/A:

```
m = B/A   = 0.79630 / 0.10494 = 7.59%
v = 1/A   = 1 / 0.10494       = 9.53 (%²)
sd = √v                       = 3.09%
```

Completing the square is the step that reveals which normal you have. It also shows the update rule: **precisions add (A = 1/s0² + 1/ω²), and the mean is the precision-weighted average** of the prior mean and the view. The view carried about a third of the prior's precision, so it pulled the mean about a quarter of the way from 6 towards 12.

### Why the normalising constant comes for free

The second term, −½(C − B²/A), does not involve μ. Nor do the 1/√(2π · variance) constants in front of the prior and the likelihood, nor the 1/p(q) from Bayes' rule. As multipliers they scale the curve up or down but cannot change its shape.

Once the shape is known to be normal with variance 1/A, there is only one scaling that makes it integrate to 1: the standard normal constant.

```
1 / √(2π · v)
=  1 / √(2π · (1/A))
=  1 / √(2π/A)
=  √(A / 2π)                         = √(0.10494 / 6.2832) = 0.1292
```

The variance 1/A sits inside the root in the second line, and inverting gives A on top in the last. So the properly normalised posterior can be written down directly:

```
p(μ | q) = √(A/2π) · exp( −(μ − m)² / (2 · (1/A)) )
```

No integral is needed. That is what "completing the square handles the denominator implicitly" means.

### What p(q) actually is, and why it is not √(A/2π)

√(A/2π) is the constant in front of the *posterior*. p(q) is a different number. Collect everything in the unnormalised product, likelihood × prior, that is not the μ-shape into one constant K:

```
p(q | μ) · p(μ)  =  K · exp( −(μ − m)² / (2 · (1/A)) )

K = [1/√(2π · 12.96)] · [1/√(2π · 36)] · exp( −½(C − B²/A) )
  =      0.11080      ·     0.06649     ·   exp( −½ · 0.7353 )
  =      0.11080      ·     0.06649     ·   0.6924
  =  0.005102
```

These are "the leftovers": the prior's and likelihood's own normalising constants and the k from completing the square. Bayes' rule divides the product by p(q), and the result must be the normalised posterior:

```
K · exp(…) / p(q)  =  √(A/2π) · exp(…)

⇒  K / p(q)  =  √(A/2π)
⇒  p(q)      =  K / √(A/2π)  =  K · √(2π/A)
             =  0.005102 × 7.738  =  0.0395
```

So p(q) is whatever number turns the leftover K into the posterior's constant √(A/2π). Equivalently, p(q) is the area under the unnormalised product, and the area of K·exp(−(μ − m)²/(2/A)) is K·√(2π/A).

The leftover exponent has a neat form. C − B²/A = 0.7353 = (q − π)²/(s0² + ω²) = 6²/48.96, which gives the closed form:

```
p(q) = N(q ; π, s0² + ω²) = N(12 ; 6, 48.96)  →  0.0395 per pp   ✓
```

p(q) answers "how surprising was this view, given my prior?". It is used for model checking (if views keep landing in the tails of p(q), τ or ω is wrong) and for scenario mixtures. With a bimodal prior, each scenario's weight is updated by exactly this quantity, computed under that scenario.

## 5. The second view: yesterday's posterior is today's prior

Morgan Stanley Wealth (Wolfe): q = 6, ω = 6. Add its precision to A and its precision-weighted value to B:

```
A = 0.10494 + 1/36  = 0.13272
B = 0.79630 + 6/36  = 0.96296
m = B/A             = 7.26%
sd = 1/√A           = 2.74%
```

This running sum of A and B is the Kalman filter update. Letting μ drift between updates (process noise added to 1/A) makes old views fade on their own.

## 6. From the mean to returns

```
r ~ N(m, σ² + 1/A)  =  N(7.26, 16² + 2.74²)  →  sd ≈ 16.2%
```

Uncertainty about the mean (2.7%) is small next to one year's market noise (16%). That is why one view moves weights only modestly, and why sources are better scored on things that resolve within months (EPS, Fed decisions, capex) than on one-year returns.

## 7. The multi-asset version

| Scalar | Matrix |
|---|---|
| A = 1/s0² + 1/ω² | M⁻¹ = (τΣ)⁻¹ + PᵀΩ⁻¹P |
| B = π/s0² + q/ω² | (τΣ)⁻¹π + PᵀΩ⁻¹q |
| m = B/A | μ_BL = M[(τΣ)⁻¹π + PᵀΩ⁻¹q] |
| v = 1/A | M |

P picks out which assets each view is about, one row per view. Ω is diagonal, holding each view's ω², once views from the same house have been merged.
