"""
OPTION PROBE FIGURES — the data prep and Plotly builders behind the option-overlay probe.

WHY THIS MODULE EXISTS, AND WHY IT IS A PIPELINE RATHER THAN A LIBRARY
----------------------------------------------------------------------
It serves TWO consumers with one implementation:

* ``research/put_option_hedging/option_ladder_prices_probe.py`` imports the builders and calls ``.show()`` on them, so
  the figures appear inline in the VS Code interactive window;
* ``main()`` in this file renders the same figures to standalone HTML under ``docs/figures/``
  for GitHub Pages.

That is exactly the arrangement ``viz/theme.py`` documents for ``pipelines/rebalance_study.py``
and ``research/rebalancing/rebalance_realisation.py``, and the reason ``apply_export_theme`` exists as a
post-hoc stamp rather than a ``theme=`` argument threaded through every signature. The builders
below therefore return figures with transparent backgrounds — correct inline — but with the
theme's INK text and GRID lines already applied (``_inline_theme``), because a transparent figure
with no font colour falls back to Plotly's default dark-blue text and white grid. Only ``main()``
stamps the opaque dark backgrounds on, immediately before writing.

It lives in ``pipelines/`` and not ``portutils/`` for the same reason ``rebalance_study.py``
does: it has side effects (it writes files), and ``src/CLAUDE.md`` puts side effects here. The
pure pieces it depends on — the vol surface and the pricer — are in
``portutils/strategies/instruments/``.

WHAT THE FIGURES SHOW
---------------------
1. ``fig_smirk``            the surface's shape at one spot, across four tenors
2. ``fig_iv_paths``         IV per ladder strike through time, v1 frozen vs v2 current-spot
3. ``fig_put_paths``        the same ladder valued, with spot on a secondary axis
4. ``fig_drawdown_episode`` a put struck AT THE PEAK and held through the drawdown — the figure
                            that shows monetisation rather than carry
5. ``fig_overlay_values``   (16-03) protective put, put spread and collar ROLLED every 63 bars
                            through PortfolioSimulator, next to SPY alone, rolls marked
6. ``fig_real_iv_history``  (11-01 follow-up, 2026-09-20) SPY's REAL implied vol over the probe
                            window, from IBKR's OPTION_IMPLIED_VOLATILITY — not synthetic, and not
                            the illustrative VOL_BETA stand-in Finding 6 used
7. ``fig_put_paths_market`` the same ladder as ``fig_put_paths``, but term A (the vol LEVEL) and
                            term B (the moneyness reference) both dynamic together, sourced from
                            REAL data — the "never term B alone" combination the 2026-08-29
                            decision required, landing for the first time with real numbers

Run as a script to export:  ``python -m pipelines.option_probe_figures``
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from portutils.portfolio.rules import BuyAndHoldRule
from portutils.portfolio.simulator import PortfolioSimulator
from portutils.strategies.instruments.pricing import black_scholes_put
from portutils.strategies.instruments.vol import synthetic_iv_surface
from portutils.strategies.rules.options import ProtectivePutRule, PutSpreadRule, RollingCollarRule
from portutils.utils.config import PROJECT_ROOT
from portutils.viz import theme


# ============================================================================
# PARAMETERS — shared by the research cells and the export, so a figure shown
# inline and the same figure on the published page can never disagree.
# ============================================================================

# The strike ladder as moneyness against the reference spot, not as absolute strikes, so it is
# meaningful whatever window the panel covers. 0.80 is roughly where the Obsidian hedge
# catalogue's collar puts its floor; 1.00 is the ATM reference.
MONEYNESS = (0.80, 0.90, 0.95, 1.00)

# 63 trading days — the roll period the collar resets on ("How to roll a put hedge").
TENOR_YEARS = 63 / 252

# 12-01's worked examples use r = 0.02 and q = 0, kept identical so any number printed here can
# be cross-checked against the plan by hand. SPY's real ~1.2% yield is a parameter 16-02's
# OptionLeg must carry; leaving it at zero here is a deliberate probe-grade omission.
# The VALUE is owned by the library (portutils.strategies.hedge_overlay.DEFAULTS, 2026-12-06) so the
# console's hedge overlay and this study can never drift apart; the rationale above stays here.
from portutils.strategies.hedge_overlay import DEFAULTS as _HEDGE_DEFAULTS  # noqa: E402
RATE = _HEDGE_DEFAULTS["rate"]
DIV_YIELD = _HEDGE_DEFAULTS["div_yield"]

# The v1 ATM vol level. Named rather than inlined because the episode figure needs to vary it.
BASE_VOL = 0.16

# ILLUSTRATIVE vol-level response for the episode figure: base rises by VOL_BETA vol points per
# 1.0 of drawdown, so a -9.1% fall lifts the ATM level 0.16 -> 0.34. This is a STAND-IN for term
# A (a dynamic vol level), not a calibrated model — calibrating it is what Phase 11's data is
# for. It exists to show the MAGNITUDE v1 leaves on the table, and it is always drawn as a
# separate, dashed series so it can never be mistaken for the v1 result.
VOL_BETA = 2.0

# Dense grid and tenors for the smirk figure only.
SMIRK_SPOT = 100.0
SMIRK_MONEYNESS_GRID = np.linspace(0.60, 1.30, 141)
SMIRK_TENORS = {"1 month": 21 / 252, "3 months": 63 / 252, "6 months": 126 / 252, "1 year": 1.0}

# The panel the spot path is read from, and where the exported pages land. `docs/` is chosen
# because GitHub Pages can serve a repo's `docs/` folder on the default branch directly, and
# because `data/outputs/` is gitignored (.gitignore:37) — a published figure has to be committed.
PRICE_PANEL = PROJECT_ROOT / "data" / "processed" / "prices_spy_kmlm.parquet"
UNDERLYING = "SPY"
# `docs/probing/` since 13-01's 2026-09-26 amendment: the published site is a hub at
# docs/index.html plus one directory per section, each holding its index page beside its own
# figures/ — so this probe's pages moved down one level to sit beside their report.
DOCS_FIGURES = PROJECT_ROOT / "docs" / "probing" / "figures"

# The ONE vendored plotly.min.js, shared by every page on the site. Passed to write_html as a PATH
# rather than "directory" (which copies the 4.2 MB library into every figure directory it writes)
# or "cdn" (which makes a saved page need a network connection to render at all). Spelled relative
# to a page in docs/probing/figures/, which is where these are written.
PLOTLY_SRC = "../../assets/plotly.min.js"

# The real (non-synthetic) IV history 11-01 cached — IBKR's OPTION_IMPLIED_VOLATILITY for the
# underlying itself, back to 2006-01-09. Added 2026-09-20 as a follow-up to the probe: everywhere
# else in this module `base` is the synthetic constant above; here it is sliced real data instead.
IV_HISTORY_PANEL = PROJECT_ROOT / "data" / "processed" / "iv_long_history.parquet"

# Spacing for a figure with a secondary y-axis (legend x inline and on export, right margin,
# y2 title standoff) lives in theme.py beside the palette, as SECONDARY_AXIS_* — those are the
# numbers to hand-tune when a series name or an axis title changes.


# ============================================================================
# DATA PREP — every frame the figures need, built from the price panel alone.
# Pure functions: no I/O beyond the one parquet read, no globals mutated.
# ============================================================================

def load_spot_path(panel=PRICE_PANEL, symbol=UNDERLYING):
    """Return the underlying's close series, NaNs dropped.

    A straight parquet read rather than ``PanelBuilder``: this needs ONE column and no
    normalisation, and ``PanelBuilder._load`` currently truncates ragged history (the defect
    11-01 fixes at both sites). Nothing here is ragged — one ticker, one file — but going around
    the loader keeps the probe independent of how that fix lands.
    """
    return pd.read_parquet(panel)[symbol].dropna()


def build_ladder(spot_ref, moneyness=MONEYNESS):
    """Absolute strikes from moneyness against a single reference spot."""
    return {m: m * float(spot_ref) for m in moneyness}


def iv_paths(spot_path, ladder, tenor=TENOR_YEARS, spot_ref=None, base=BASE_VOL):
    """Return ``(iv_v1, iv_v2)`` — implied vol per strike, per bar, under both references.

    v1 pins the moneyness reference to ``spot_ref`` (the period-start spot), so for a fixed
    strike ``log(K / spot_ref)`` never changes and the IV is CONSTANT through time. That flat
    line is not a bug — it is the definition of a frozen reference, and it is what ships.

    v2 re-evaluates against each bar's own spot, so as the market falls a fixed strike slides
    DOWN the smirk and its IV FALLS. That is the whole content of the 2026-08-29 decision:
    term B on its own makes protection cheaper in exactly the selloff it is meant to pay in.
    """
    spot_ref = float(spot_path.iloc[0]) if spot_ref is None else float(spot_ref)
    v1 = pd.DataFrame(
        # One scalar per strike, broadcast across the index — the frozen reference.
        {m: np.full(len(spot_path), float(synthetic_iv_surface(k, tenor, spot_ref, base=base)))
         for m, k in ladder.items()},
        index=spot_path.index,
    )
    v2 = pd.DataFrame(
        # The surface re-evaluated against every bar's spot — the current reference.
        {m: synthetic_iv_surface(k, tenor, spot_path.to_numpy(), base=base)
         for m, k in ladder.items()},
        index=spot_path.index,
    )
    return v1, v2


def put_paths(spot_path, ladder, iv_frame, tenor=TENOR_YEARS):
    """Value the whole ladder bar by bar against one IV frame.

    Tenor is held CONSTANT on purpose: every bar shows the value of a FRESHLY STRUCK 63-day put,
    so the series isolates the spot and vol effect. Theta decay within a roll period is a
    property of the roll, and the roll is 16-02's ``RollCalendar``, not this probe's.
    """
    return pd.DataFrame(
        {m: black_scholes_put(spot_path.to_numpy(), k, tenor, iv_frame[m].to_numpy(),
                              rate=RATE, div_yield=DIV_YIELD)
         for m, k in ladder.items()},
        index=spot_path.index,
    )


def worst_drawdown_episode(spot_path):
    """Return ``(peak_ts, trough_ts, drawdown_series)`` for the window's deepest fall.

    The peak is the running maximum that PRECEDES the trough, not the window's global maximum —
    they coincide here, but the distinction matters the moment a longer history is loaded.
    """
    drawdown = spot_path / spot_path.cummax() - 1.0
    trough = drawdown.idxmin()
    peak = spot_path.loc[:trough].idxmax()
    return peak, trough, drawdown


def episode_paths(spot_path, peak, tenor=TENOR_YEARS, moneyness=MONEYNESS,
                  base=BASE_VOL, vol_beta=VOL_BETA):
    """Value a ladder STRUCK AT ``peak`` across the whole life of that option.

    This is the figure the first pass of the probe was missing. A ladder struck at the start of
    the window has whatever the market does next measured against the START, so a rally followed
    by a fall of the same size leaves it exactly where it began and the puts look like pure
    carry. Striking at the PEAK puts the drawdown IN FRONT of the strike, which is what a rolled
    hedge does automatically every 63 days.

    Returns ``(episode_index, strikes, mtm_flat, mtm_spike)`` where the two frames are the
    mark-to-market per strike under a FROZEN vol level and under the illustrative vol-level
    response respectively.
    """
    # The option's life: `tenor` in trading days from the peak, truncated by the data's end.
    n_bars = int(round(tenor * 252))
    start = spot_path.index.get_loc(peak)
    idx = spot_path.index[start:start + n_bars + 1]
    path = spot_path.loc[idx]

    # Strikes are set once, at the peak spot, and held for the option's life — a struck option
    # does not restrike intra-period.
    ref = float(spot_path.loc[peak])
    strikes = build_ladder(ref, moneyness)

    # Time to expiry decays one trading day per bar. Unlike the constant-tenor ladder above, this
    # IS a single option being carried, so theta is part of what is being measured.
    elapsed = np.arange(len(idx)) / 252.0
    tau = np.maximum(tenor - elapsed, 1e-6)

    # Drawdown measured from the peak, i.e. from the moment the option was struck.
    dd_from_peak = (path / ref - 1.0).clip(upper=0.0)

    flat, spike = {}, {}
    for m, k in strikes.items():
        # v1: IV fixed at the value the strike had when struck. The put's value moves ONLY
        # through the pricer's spot and tau arguments — the surface is never consulted again.
        iv_flat = float(synthetic_iv_surface(k, tenor, ref, base=base))
        flat[m] = black_scholes_put(path.to_numpy(), k, tau, iv_flat,
                                    rate=RATE, div_yield=DIV_YIELD)
        # The illustrative term-A response: the ATM level rises with the drawdown, and the whole
        # smirk lifts with it. Moneyness stays on the frozen reference, so this varies the LEVEL
        # alone — term A without term B, which is the combination v1 leaves unmeasured.
        base_t = base + vol_beta * (-dd_from_peak.to_numpy())
        iv_spike = synthetic_iv_surface(k, tau, ref, base=base_t)
        spike[m] = black_scholes_put(path.to_numpy(), k, tau, iv_spike,
                                     rate=RATE, div_yield=DIV_YIELD)

    return idx, strikes, pd.DataFrame(flat, index=idx), pd.DataFrame(spike, index=idx)


def load_real_iv(panel=IV_HISTORY_PANEL, symbol=UNDERLYING):
    """Return the underlying's REAL implied-vol history, NaNs dropped.

    Same read-a-column pattern as ``load_spot_path`` — one column, no normalisation. This is
    IBKR's ``OPTION_IMPLIED_VOLATILITY`` for the ticker itself (11-01 Task 1), already a decimal
    (0.166 = 16.6%), the SAME convention as ``vol.py``'s ``base``. It is NOT VIX: VIX is an
    SPX-derived, 30-day-constant-maturity index IBKR would only serve as its own contract.
    """
    return pd.read_parquet(panel)[symbol].dropna()


def align_real_iv(real_iv, spot_path):
    """Slice/align a real IV series onto the probe's own (short) window.

    Reindexed to ``spot_path``'s dates and forward-filled, since the two series are pulled
    separately and are not guaranteed to land on identical bar dates even though both come from
    IBKR. Raises rather than silently NaN-ing a column if the probe's window falls outside the IV
    history's own coverage — a wrong or missing vol number must be loud, not quietly zero-filled.
    """
    aligned = real_iv.reindex(spot_path.index).ffill()
    if aligned.isna().any():
        missing = aligned[aligned.isna()].index
        raise ValueError(
            f"real IV history does not cover the probe window: {len(missing)} date(s) missing, "
            f"first {missing.min().date()} — re-run cache_prices.py --long-history or widen "
            f"the IV pull in research/data_inspection/data_inspection.py"
        )
    return aligned


def iv_paths_market(spot_path, ladder, real_iv, tenor=TENOR_YEARS):
    """Implied vol per ladder strike, with BOTH v1's assumptions replaced by real data, together.

    Term A (the ATM vol LEVEL) comes bar-by-bar from ``real_iv`` — IBKR's actual measured
    OPTION_IMPLIED_VOLATILITY — instead of the frozen ``base=0.16``. Term B (the moneyness
    reference) is each bar's own spot, exactly like v2. This is the "v2, but never term B alone"
    combination the 2026-08-29 decision required, and Finding 6's dashed "+vol spike" lines were
    only ever an ILLUSTRATIVE stand-in for what this function now does with real numbers.

    ``real_iv`` must already be aligned to ``spot_path``'s index — see ``align_real_iv``.
    """
    return pd.DataFrame(
        {m: synthetic_iv_surface(k, tenor, spot_path.to_numpy(), base=real_iv.to_numpy())
         for m, k in ladder.items()},
        index=spot_path.index,
    )


# ============================================================================
# FIGURE BUILDERS — each returns a figure with transparent backgrounds and
# the theme's ink/grid colours (_inline_theme). Correct as-is inline; main()
# stamps the opaque export backgrounds on.
# ============================================================================

# Transparent rather than a dark template. theme.py is explicit that the dark palette applies
# where an HTML DOCUMENT is produced; a figure shown in the VS Code interactive window inherits
# VS Code's own theme through a transparent background and already reads correctly. Baking
# plotly_dark in here would fix the export case by breaking the inline one.
_TRANSPARENT = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")


def _inline_theme(fig, secondary_axis_spacing=None):
    # ============================================================================
    # INK + GRID FOR THE INLINE FIGURE, backgrounds left transparent.
    # Called as the last step of every fig_* builder. A transparent background
    # alone is NOT enough inline: with no font colour set, Plotly falls back to
    # its default "plotly" template — dark-blue #2a3f5f text and white gridlines
    # — which reads as muted blue-grey on VS Code's dark surface and glares where
    # the grid crosses the data. The HTML export never showed this because main()
    # stamps theme.INK / theme.GRID on via apply_export_theme before write_html.
    #
    # Reusing apply_export_theme with the backgrounds overridden to transparent
    # gives the inline figure the SAME text and grid colours as the published
    # page, while still letting VS Code's own background show through — so the
    # rule in theme.py (no opaque background inline) still holds. main()'s later
    # call then only swaps the backgrounds to opaque for the saved document.
    #
    # HOVER BOX (added 2026-09-19). apply_export_theme does not set `hoverlabel`,
    # so Plotly derives the box itself: from the opaque paper colour in the export
    # (dark box — correct) but, inline, from a TRANSPARENT paper, where it falls
    # back to a white box while the text is already INK off-white — light text on
    # white, unreadable. Set explicitly here, so inline and export show the same
    # dark box. apply_export_theme never overwrites hoverlabel, so main()'s later
    # call keeps it.
    #
    # Deliberately NOT theme.HOVER_FG / HOVER_BG: those encode an INVERTED tooltip
    # (black on white) for the Dash app. The dark box matching the figure surface
    # is the one preferred for these probe figures.
    # ============================================================================
    fig.update_layout(hoverlabel=dict(
        # The figure's own dark surface, so the tooltip reads as part of the chart.
        bgcolor=theme.PAPER_BG,
        # Same off-white as every other piece of text in the figure.
        font=dict(color=theme.INK),
        # Grid tone for the border — without it the dark box has no edge on the dark chart.
        bordercolor=theme.GRID,
        # Show the WHOLE series name. Plotly truncates it to 15 characters by default, which
        # turns "+ protective put" into "+ protective..." in the unified box — the series the
        # reader is trying to identify is exactly the part that gets cut. -1 disables the limit,
        # and the box widens to fit. The roll-marker hover never showed this because it carries
        # its text in `hovertext` with the name suppressed by <extra></extra>.
        namelength=-1,
    ))

    # Clear the legend of any right-hand axis. theme.apply_secondary_axis_spacing carries the
    # reasoning and the numbers; `secondary_axis_spacing` is passed straight through as its
    # override, for a caller that knows the axis is nowhere near the legend.
    #
    # `secondary_axis_spacing` is a THREE-STATE FLAG, not a position: None = auto-detect
    # (whether the figure has a secondary axis at all), True = force the spacing on, False =
    # force it off. It is NOT a legend x-coordinate — the x values live in theme.py as
    # SECONDARY_AXIS_LEGEND_X / _EXPORT and are never passed in here. Passing a coordinate
    # "works" only because any non-zero number is truthy, which silently forces the 340px
    # right strip onto single-axis figures (fig_smirk, fig_iv_paths) that need no such thing.
    theme.apply_secondary_axis_spacing(fig, enabled=secondary_axis_spacing)

    # Responsive sizing (export path in theme.apply_export_spacing):
    # no fixed pixel width, so a figure fills whatever container it lands in —
    # the interactive window, or the report page's full-width figure block.
    fig.update_layout(autosize=True)
    return theme.apply_export_theme(fig, paper=_TRANSPARENT["paper_bgcolor"],
                                    plot=_TRANSPARENT["plot_bgcolor"])


def _strike_colours(moneyness=MONEYNESS):
    # One fixed colour per ladder strike, assigned in ladder order so the same strike is the same
    # colour in every figure — the same guarantee theme.ticker_colour_map gives for tickers.
    # Since 2026-11-13 the colour comes from the strike ITSELF on theme's orange-to-yellow put
    # ramp rather than from ladder order, so a 0.90x put is the same orange here as on the
    # moneyness pages, and the guarantee holds across ladders, not only within one.
    return {m: theme.put_strike_colour(m) for m in moneyness}


def fig_smirk(spot=SMIRK_SPOT, tenors=SMIRK_TENORS, grid=SMIRK_MONEYNESS_GRID, base=BASE_VOL):
    """The surface's shape at one spot: skew, term structure and convexity, separately visible."""
    fig = go.Figure()
    for i, (label, tenor) in enumerate(tenors.items()):
        # Strikes are absolute (moneyness x spot) because that is what the surface takes; the
        # x-axis stays in moneyness because that is what is readable.
        fig.add_trace(go.Scatter(
            x=grid, y=synthetic_iv_surface(grid * spot, tenor, spot, base=base),
            mode="lines", name=label,
            line=dict(color=theme.CATEGORICAL[i], width=2),
            hovertemplate="K/S %{x:.2f}<br>IV %{y:.1%}<extra>" + label + "</extra>",
        ))
    # ATM marker: the one point whose value is `base` plus the term term and nothing else, since
    # log-moneyness is zero there and the skew and smile both vanish.
    fig.add_vline(x=1.0, line=dict(color=theme.MUTED, width=1, dash="dot"),
                  annotation_text="ATM", annotation_position="top")
    fig.update_layout(
        title=f"Synthetic IV surface — the smirk at spot {spot:.0f}",
        xaxis_title="moneyness K / S", yaxis_title="implied vol",
        yaxis_tickformat=".0%", hovermode="x unified", **_TRANSPARENT,
    )
    return _inline_theme(fig)


def fig_iv_paths(iv_v1, iv_v2, spot_ref, tenor=TENOR_YEARS):
    """IV per ladder strike through time, both moneyness references overlaid.

    v1 solid because it is what ships; v2 dashed because it is the alternative under
    consideration. Same colour per strike, ``legendgroup``ed so clicking a strike hides both
    rather than leaving its twin behind.
    """
    colours = _strike_colours(tuple(iv_v1.columns))
    fig = go.Figure()
    for m in iv_v1.columns:
        fig.add_trace(go.Scatter(x=iv_v1.index, y=iv_v1[m], mode="lines",
                                 name=f"{m:.2f}x  v1 frozen", legendgroup=f"{m:.2f}",
                                 line=dict(color=colours[m], width=2)))
        fig.add_trace(go.Scatter(x=iv_v2.index, y=iv_v2[m], mode="lines",
                                 name=f"{m:.2f}x  v2 current", legendgroup=f"{m:.2f}",
                                 line=dict(color=colours[m], width=1.5, dash="dash")))
    fig.update_layout(
        title=f"Implied vol per ladder strike — {tenor * 252:.0f}-day tenor, "
              f"struck off spot {spot_ref:.2f}",
        xaxis_title="date", yaxis_title="implied vol", yaxis_tickformat=".0%",
        hovermode="x unified", **_TRANSPARENT,
    )
    return _inline_theme(fig)


def fig_put_paths(put_v1, put_v2, spot_path, tenor=TENOR_YEARS, symbol=UNDERLYING):
    """The ladder valued through time, with spot on a secondary axis.

    The v1 series MOVE even though their IV does not: spot is the dominant term in a put, so
    holding vol fixed simply means the price is responding to the underlying alone. The v1/v2
    GAP is therefore the pure vol-reference effect with the spot effect divided out.
    """
    colours = _strike_colours(tuple(put_v1.columns))
    fig = go.Figure()
    for m in put_v1.columns:
        fig.add_trace(go.Scatter(x=put_v1.index, y=put_v1[m], mode="lines",
                                 name=f"{m:.2f}x  v1 frozen", legendgroup=f"{m:.2f}",
                                 line=dict(color=colours[m], width=2)))
        fig.add_trace(go.Scatter(x=put_v2.index, y=put_v2[m], mode="lines",
                                 name=f"{m:.2f}x  v2 current", legendgroup=f"{m:.2f}",
                                 line=dict(color=colours[m], width=1.5, dash="dash")))
    # Without the underlying the put series are uninterpretable — every feature in them is a
    # feature of spot.
    fig.add_trace(go.Scatter(x=spot_path.index, y=spot_path.to_numpy(), mode="lines",
                             name=f"{symbol} spot (rhs)", yaxis="y2",
                             line=dict(color=theme.MUTED, width=1)))
    fig.update_layout(
        title=f"European put value per ladder strike — {tenor * 252:.0f}-day tenor, "
              f"re-struck never (one snapshot repriced)",
        xaxis_title="date", yaxis_title="put value (price units)",
        yaxis2=dict(title=f"{symbol} spot", overlaying="y", side="right", showgrid=False),
        hovermode="x unified", **_TRANSPARENT,
    )
    return _inline_theme(fig)


def fig_real_iv_history(real_iv, symbol=UNDERLYING, base=BASE_VOL):
    """The underlying's REAL implied vol over the probe window, against v1's frozen `base`.

    A single series, not per-strike: this is term A alone (the ATM level), the thing v1 freezes
    and Finding 6's dashed lines only ever illustrated. `fig_put_paths_market` is the per-strike
    consequence of feeding this series in.
    """
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=real_iv.index, y=real_iv.to_numpy(), mode="lines",
                             name=f"{symbol} implied volatility (IBKR)",
                             line=dict(color=theme.CATEGORICAL[0], width=2)))
    fig.add_hline(y=base, line=dict(color=theme.MUTED, width=1, dash="dot"),
                  annotation_text=f"v1 frozen base={base:.2f}", annotation_position="top left")
    fig.update_layout(
        title=f"{symbol} implied volatility over the probe window (IBKR OPTION_IMPLIED_VOLATILITY)",
        xaxis_title="date", yaxis_title="implied vol", yaxis_tickformat=".0%",
        xaxis_tickformat="%b %Y", hovermode="x unified", **_TRANSPARENT,
    )
    return _inline_theme(fig)


def fig_put_paths_market(put_v1, put_market, spot_path, real_iv, tenor=TENOR_YEARS,
                         symbol=UNDERLYING, base=BASE_VOL):
    """The ladder valued v1-frozen vs market-driven, STACKED OVER the vol level that drove it.

    Top: the same comparison `fig_put_paths` makes, with the v2 series replaced by the
    market-driven one — real IV level AND current-spot moneyness, both dynamic together. Spot on
    the right-hand axis, as there.

    Bottom: the real IV series itself, on a SHARED x-axis. That shared axis is the entire point of
    stacking rather than showing two figures: a spike in the vol level lines up VERTICALLY with
    the jump it produced in the dashed put values above, which is the visual form of Finding 9's
    claim that the vol LEVEL — not the moneyness reference — is what moves the protection. Two
    separate figures make the reader do that alignment by eye across a scroll.

    The v2 (synthetic, current-spot-only) series is deliberately NOT drawn here. The comparison
    this figure exists to make is "no vol spike" vs "vol spike"; adding a third series whose only
    difference is the moneyness term muddles that into a three-way read. The moneyness-slide
    effect is Finding 5's subject and stays there.

    Every trace is INDEPENDENTLY toggleable — no `legendgroup`, unlike `fig_put_paths`. Pairing a
    strike's two series makes a legend click hide both, so "show me only the market-driven lines"
    is impossible; here that isolation is exactly the comparison the figure supports.
    """
    from plotly.subplots import make_subplots

    colours = _strike_colours(tuple(put_v1.columns))
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.68, 0.32],
        specs=[[{"secondary_y": True}], [{}]],
        subplot_titles=(
            "Put value per ladder strike — v1 frozen (solid) vs market-driven (dashed)",
            f"{symbol} implied volatility (IBKR) — the level driving the dashed series above",
        ),
    )

    for m in put_v1.columns:
        fig.add_trace(go.Scatter(x=put_v1.index, y=put_v1[m], mode="lines",
                                 name=f"{m:.2f}x  v1 frozen",
                                 line=dict(color=colours[m], width=2)), row=1, col=1)
        fig.add_trace(go.Scatter(x=put_market.index, y=put_market[m], mode="lines",
                                 name=f"{m:.2f}x  market (implied volatility + current spot)",
                                 line=dict(color=colours[m], width=1.5, dash="dash")),
                      row=1, col=1)
    # Without the underlying the put series are uninterpretable — every feature in them is a
    # feature of spot or of the vol panel below.
    fig.add_trace(go.Scatter(x=spot_path.index, y=spot_path.to_numpy(), mode="lines",
                             name=f"{symbol} spot (rhs)",
                             line=dict(color=theme.MUTED, width=1)),
                  row=1, col=1, secondary_y=True)

    # --- Bottom: the real vol level, against what v1 assumes it always is. -------------------
    fig.add_trace(go.Scatter(x=real_iv.index, y=real_iv.to_numpy(), mode="lines",
                             name=f"{symbol} implied volatility",
                             line=dict(color=theme.CATEGORICAL[0], width=2)), row=2, col=1)
    fig.add_hline(y=base, line=dict(color=theme.MUTED, width=1, dash="dot"),
                  annotation_text=f"v1 frozen base={base:.2f}", annotation_position="top left",
                  annotation_font=dict(color=theme.INK), row=2, col=1)

    fig.update_yaxes(title_text="put value (price units)", row=1, col=1, secondary_y=False)
    fig.update_yaxes(title_text=f"{symbol} spot", row=1, col=1, secondary_y=True, showgrid=False)
    fig.update_yaxes(title_text="implied vol", tickformat=".0%", row=2, col=1)
    # Only the BOTTOM axis carries tick labels and the title — shared_xaxes hides the top one's.
    fig.update_xaxes(title_text="date", tickformat="%b %Y", row=2, col=1)
    fig.update_layout(
        title=f"European put value per ladder strike — {tenor * 252:.0f}-day tenor, "
              f"v1 frozen vs market volatility + current spot",
        # 2 rows -> theme.STACKED_FIGURE_HEIGHT, so this and every other stacked figure read the
        # same table rather than each carrying its own height literal.
        height=theme.STACKED_FIGURE_HEIGHT[2], hovermode="x unified", **_TRANSPARENT,
    )
    # The secondary axis is in the TOP row, which sits directly beside the legend (anchored to the
    # top of the figure), so the spacing IS needed — unlike fig_overlay_values, where the secondary
    # axis is in a lower row and never reaches it. Passed explicitly rather than auto-detected for
    # the same reason that figure passes its own flag: the auto-detection asks only WHETHER a
    # secondary axis exists, not whether it is anywhere near the legend.
    return _inline_theme(fig, secondary_axis_spacing=True)


def fig_drawdown_episode(idx, strikes, mtm_flat, mtm_spike, spot_path, peak, trough,
                         symbol=UNDERLYING):
    """A ladder struck at the peak, carried through the drawdown, in multiples of premium.

    Plotted as a MULTIPLE OF THE PREMIUM PAID rather than in price units, because that is the
    quantity the strikes can be compared on: a 0.90x put costing a fifth of the ATM put has to
    move five times as far to be worth the same money.
    """
    colours = _strike_colours(tuple(mtm_flat.columns))
    fig = go.Figure()
    for m in mtm_flat.columns:
        premium = float(mtm_flat[m].iloc[0])
        fig.add_trace(go.Scatter(
            x=idx, y=mtm_flat[m] / premium, mode="lines",
            name=f"{m:.2f}x  (K={strikes[m]:.0f}, prem {premium:.2f})", legendgroup=f"{m:.2f}",
            line=dict(color=colours[m], width=2),
        ))
        # The illustrative vol-level response, always dashed and always labelled as such, so it
        # cannot be mistaken for the v1 result it is there to bound.
        fig.add_trace(go.Scatter(
            x=idx, y=mtm_spike[m] / premium, mode="lines",
            name=f"{m:.2f}x  + vol spike (illustrative)", legendgroup=f"{m:.2f}",
            line=dict(color=colours[m], width=1.5, dash="dash"),
        ))
    # Break-even: below this line the put is worth less than it cost. The label is split over two
    # lines with <br>, NOT "\n": Plotly renders annotation text as HTML, so a Python newline is
    # collapsed like any whitespace in markup and "\\n" would print the characters themselves.
    # The label sits in the right margin, on top of the y2 tick labels: it is a paper-space
    # annotation, and the spot axis ticks land wherever the data puts them, so no amount of
    # margin separates the two reliably (in the wide HTML render one tick landed under it).
    # An opaque background the colour of the figure surface, plus a little padding, makes the
    # label MASK whatever it covers instead of interleaving with it — annotations draw above
    # tick labels, so the tick simply disappears behind the box.
    fig.add_hline(y=1.0, line=dict(color=theme.MUTED, width=1, dash="dot"),
                  annotation_text="premium<br>paid", annotation_position="right",
                  annotation_bgcolor=theme.PAPER_BG, annotation_borderpad=3,
                  annotation_font=dict(color=theme.INK))
    # Trough marker. The line and its label are added separately on purpose: add_vline's own
    # annotation_* arguments make Plotly average the line's x-coordinates with sum(), which pandas
    # Timestamps refuse ("Addition/subtraction of integers ... with Timestamp is no longer
    # supported"). A plain shape plus a paper-anchored annotation avoids that code path entirely.
    fig.add_vline(x=trough, line=dict(color=theme.MUTED, width=1))
    fig.add_annotation(x=trough, y=1.0, xref="x", yref="paper", text="trough",
                       showarrow=False, yanchor="bottom")
    fig.add_trace(go.Scatter(x=idx, y=spot_path.loc[idx].to_numpy(), mode="lines",
                             name=f"{symbol} spot (rhs)", yaxis="y2",
                             line=dict(color=theme.MUTED, width=1)))
    fig.update_layout(
        title=f"Puts struck at the peak ({peak.date()}) and carried — "
              f"value as a multiple of premium paid",
        xaxis_title="date", yaxis_title="value / premium paid",
        yaxis2=dict(title=f"{symbol} spot", overlaying="y", side="right", showgrid=False),
        hovermode="x unified", **_TRANSPARENT,
    )
    return _inline_theme(fig)


# ============================================================================
# STRATEGY OVERLAYS (16-03) — the three hedge structures run through the real
# PortfolioSimulator over the probe window, next to SPY alone. Unlike cells 5-8,
# these ROLL: every 63 bars the expiring legs settle and new ones are struck off
# the then-current spot, which is exactly the correction finding 4 called for.
# ============================================================================

# Display order and colour index. SPY alone is the benchmark every hedge is read against.
OVERLAY_ORDER = ("SPY only", "+ protective put", "+ put spread", "+ collar")


def _overlay_rules():
    # One fresh rule instance per run — rules carry state, and sharing an instance across runs
    # would leak the previous run's legs and events. Every parameter comes from the module
    # constants above, so the overlays and the probe cells price with the same carry and vol.
    kw = dict(underlying=UNDERLYING, rate=RATE, div_yield=DIV_YIELD, base_vol=BASE_VOL)
    return {
        "SPY only": None,
        "+ protective put": ProtectivePutRule(floor=0.90, **kw),
        "+ put spread": PutSpreadRule(floor=0.90, spread_width=0.80, **kw),
        "+ collar": RollingCollarRule(floor=0.90, cap=1.28, **kw),
    }


def overlay_runs(spot_path):
    """Run each strategy through ``PortfolioSimulator``. Returns ``{name: {"state", "rule", "sim"}}``.

    Starting capital is the first close, so ``BuyAndHoldRule`` buys exactly ONE unit of SPY and
    every figure below reads in SPY price units — directly comparable to cells 5-8. The option
    rules hedge that unit one-for-one (the 2026-09-19 sizing decision).
    """
    prices = spot_path.to_frame(UNDERLYING)
    runs = {}
    for name, rule in _overlay_rules().items():
        rules = [BuyAndHoldRule({UNDERLYING: 1.0})] + ([rule] if rule is not None else [])
        sim = PortfolioSimulator(prices, rules, starting_capital=float(spot_path.iloc[0]))
        state = sim.run()
        # Guard: an option rule that decided to trade but whose legs never FILLED means the
        # simulator never received their marks — almost always a stale PortfolioSimulator
        # (pre-16-03, no synthetic-marks hook) cached in an interactive kernel. Without this the
        # hedged line silently equals "SPY only" and reads as a result. Fail loudly instead.
        if rule is not None and rule.events and not any(
                f.symbol.startswith(f"{UNDERLYING} ") and f.symbol != UNDERLYING
                for f in sim.fills):
            raise RuntimeError(
                f"{name}: option legs were proposed but never filled. PortfolioSimulator has no "
                "synthetic-marks hook in this session — restart the kernel and re-run.")
        runs[name] = {"state": state, "rule": rule, "sim": sim}
    return runs


def _premium_paid(rule, index):
    # Cumulative NET premium paid for opened legs, as a step series on the bar index: long legs
    # cost, short legs are credits. Settlements are NOT netted in — this is the gross drag.
    if rule is None:
        return pd.Series(0.0, index=index)
    ev = rule.events_frame()
    opens = ev[ev["action"] == "open"]
    per_bar = (opens["qty"] * opens["price"]).groupby(opens["ts"]).sum()
    return per_bar.reindex(index, fill_value=0.0).cumsum()


def _period_segments(rule, index):
    # The middle panel's series: per period, the position's value relative to what it cost,
    # restarting at each roll. Returns (x, y) lists with None breaks between periods so one trace
    # draws disjoint segments. The last point of each segment is the SETTLEMENT value on the roll
    # bar — what the expiring legs actually closed at — before the next period restarts.
    hist = pd.DataFrame(rule.history.values()).sort_values("bar")
    use_ratio = (hist["net_premium"] > 1e-9).all()
    xs, ys = [], []
    for _, grp in hist.groupby("period_start_bar", sort=True):
        prem = grp["net_premium"].iloc[0]
        vals = grp["net_value"].to_numpy()
        ts = [index[b] for b in grp["bar"]]
        # Ratio for debit structures (put, spread); P&L in price units where the net premium can
        # be ~0 or negative (the collar), because a multiple of ~0 is meaningless.
        seg = (vals / prem) if use_ratio else (vals - prem)
        xs += ts
        ys += list(seg)
        # The settlement point sits on the NEXT period's first bar, where settle_value is stored.
        nxt = hist[hist["bar"] == grp["bar"].iloc[-1] + 1]
        if len(nxt) and nxt["settle_value"].iloc[0] is not None \
                and not pd.isna(nxt["settle_value"].iloc[0]):
            settle = float(nxt["settle_value"].iloc[0])
            xs.append(index[int(nxt["bar"].iloc[0])])
            ys.append(settle / prem if use_ratio else settle - prem)
        xs.append(None)
        ys.append(None)
    return xs, ys, use_ratio


def _roll_hover(runs, ts):
    # Hover text for one roll bar: per structure, each leg closed (strike, premium, settlement,
    # P&L per unit) and opened (strike, premium), plus the collar's redeploy / funding decision.
    # Read straight from each rule's events log — nothing re-derived here.
    lines = [f"<b>roll {pd.Timestamp(ts).date()}</b>"]
    for name in OVERLAY_ORDER:
        rule = runs[name]["rule"]
        if rule is None:
            continue
        ev = [e for e in rule.events if e["ts"] == ts]
        if not ev:
            continue
        lines.append(f"<b>{name}</b>")
        for e in ev:
            side = "long" if e["qty"] > 0 else "short"
            if e["action"] == "close":
                lines.append(f"  close {e['symbol'].split(' @')[0]}: paid {e['premium']:.2f} "
                             f"→ settled {e['price']:.2f}  (P&L {e['pnl_per_unit']:+.2f}/unit)")
            elif e["action"] == "open":
                lines.append(f"  open {side} {e['symbol'].split(' @')[0]} at {e['price']:.2f}")
            else:
                lines.append(f"  {e['reason']}: net cash {e['net_cash']:+.2f}, "
                             f"period {e['period_return']:+.1%}, SPY units {e['qty']:+.4f}")
    return "<br>".join(lines)


def fig_overlay_values(runs, spot_path):
    """Three stacked panels over the probe window, with every roll bar marked.

    Top: total value of each strategy (1 SPY unit + its hedge). Middle: each hedge's value per
    period relative to what it cost, restarting at every roll. Bottom: cumulative net premium paid.
    """
    from plotly.subplots import make_subplots

    index = spot_path.index
    colours = {name: theme.CATEGORICAL[i] for i, name in enumerate(OVERLAY_ORDER)}
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.45, 0.33, 0.22],
        specs=[[{}], [{"secondary_y": True}], [{}]],
        subplot_titles=("Total value — 1 SPY unit plus its hedge (price units)",
                        "Hedge value per roll period (resets at each roll)",
                        "Cumulative net premium paid"),
    )

    # --- Top: equity per strategy. ---------------------------------------------------------
    for name in OVERLAY_ORDER:
        fig.add_trace(go.Scatter(
            x=index, y=runs[name]["state"]["equity"].to_numpy(), mode="lines", name=name,
            legendgroup=name, line=dict(color=colours[name], width=2 if name != "SPY only" else 1.5,
                                        dash="dot" if name == "SPY only" else "solid"),
        ), row=1, col=1)

    # --- Middle: per-period hedge value. ----------------------------------------------------
    # Whether the right-hand axis ends up carrying anything is a property of the DATA: a series
    # lands there only when its period premium is not a positive number to divide by (a funded
    # collar), so on most windows every series is a ratio and that axis stays empty.
    used_secondary = any_ratio = False
    for name in OVERLAY_ORDER[1:]:
        xs, ys, is_ratio = _period_segments(runs[name]["rule"], index)
        used_secondary = used_secondary or not is_ratio
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines", legendgroup=name, showlegend=False,
            name=f"{name} ({'× premium' if is_ratio else 'P&L, price units, rhs'})",
            line=dict(color=colours[name], width=1.8, dash="solid" if is_ratio else "dash"),
        ), row=2, col=1, secondary_y=not is_ratio)
        any_ratio = any_ratio or is_ratio
    if not any_ratio:
        # The right-hand axis is laid over the left one, and Plotly drops an axis without data. The lines
        # were then drawn over the whole height of the figure (fixed 2026-12-27). One unseen point keeps it.
        fig.add_trace(go.Scatter(x=[index[0]], y=[1.0], mode="markers", opacity=0, hoverinfo="skip",
                                 showlegend=False), row=2, col=1, secondary_y=False)
    # Break-even for the ratio series: above 1.0 the hedge is worth more than it cost.
    if any_ratio:
        fig.add_hline(y=1.0, line=dict(color=theme.MUTED, width=1, dash="dot"), row=2, col=1)

    # --- Bottom: cumulative premium. ---------------------------------------------------------
    for name in OVERLAY_ORDER[1:]:
        fig.add_trace(go.Scatter(
            x=index, y=_premium_paid(runs[name]["rule"], index).to_numpy(), mode="lines",
            legendgroup=name, showlegend=False, name=f"{name} premium",
            line=dict(color=colours[name], width=1.5, shape="hv"),
        ), row=3, col=1)

    # --- Roll markers. -----------------------------------------------------------------------
    # Roll bars are read from the events (every option rule rolls on the same schedule). Lines are
    # added WITHOUT add_vline's annotation_* arguments — those average Timestamps with sum() and
    # raise (the bug fixed 2026-09-19).
    roll_ts = sorted({e["ts"] for name in OVERLAY_ORDER[1:]
                      for e in runs[name]["rule"].events if e["action"] == "open"})
    for ts in roll_ts:
        fig.add_vline(x=ts, line=dict(color=theme.MUTED, width=1, dash="dash"), row="all", col=1)
    # One visible marker per roll on the top panel, carrying the per-leg detail as hover text.
    top = runs["SPY only"]["state"]["equity"]
    fig.add_trace(go.Scatter(
        x=roll_ts, y=[float(top.loc[ts]) for ts in roll_ts], mode="markers", name="roll (hover)",
        marker=dict(symbol="triangle-down", size=11, color=theme.MUTED),
        hovertext=[_roll_hover(runs, ts) for ts in roll_ts],
        hovertemplate="%{hovertext}<extra></extra>",
    ), row=1, col=1)

    fig.update_yaxes(title_text="value", row=1, col=1)
    # Without a ratio series the left axis measures nothing, so only the right one is labelled.
    fig.update_yaxes(title_text="× premium paid" if any_ratio else None, showticklabels=bool(any_ratio),
                     row=2, col=1, secondary_y=False)
    # The right-hand axis is declared in `specs` before it is known whether any series needs it.
    # When nothing lands on it, HIDE it: an axis with a title but no data draws no ticks, yet its
    # title still reserves right margin on the whole figure — which was the wide empty gap between
    # the panels and the legend. `visible=False` gives that width back to all three panels.
    if used_secondary:
        fig.update_yaxes(title_text="collar P&L / unit" if any_ratio else "hedge P&L / unit", row=2, col=1, secondary_y=True,
                         showgrid=False)
    else:
        fig.update_yaxes(visible=False, row=2, col=1, secondary_y=True)
        # AND give the panels their width back. Declaring `secondary_y` makes make_subplots shrink
        # every shared x domain to (0, 0.94) to reserve a strip for the right axis, and it does
        # that at construction time — before it can know whether any series will land there. That
        # reserved 6% was the empty band between the plots and the legend; hiding the axis alone
        # does not release it, because the domain is already written.
        fig.update_xaxes(domain=[0.0, 1.0])
    fig.update_yaxes(title_text="premium", row=3, col=1)
    fig.update_layout(
        title=f"{UNDERLYING} with rolled hedges — 63-bar roll, v1 surface (payoffs are a floor)",
        # 3 rows -> theme.STACKED_FIGURE_HEIGHT, same table fig_ladder now reads from too.
        height=theme.STACKED_FIGURE_HEIGHT[3], hovermode="x unified", **_TRANSPARENT,
    )
    # Reserve the legend strip only when the right-hand axis is actually in use, and even then it
    # sits on the MIDDLE panel while the legend is anchored to the top of the figure beside panel
    # 1 — so this passes the data-driven flag rather than letting the auto-detection see a declared
    # but empty axis and narrow all three panels for nothing.
    return _inline_theme(fig, secondary_axis_spacing=used_secondary)


def overlay_table(runs, spot_path):
    """Per-strategy summary: final value, return, max drawdown, annualised net premium (% of spot)."""
    years = (len(spot_path) - 1) / 252.0
    rows = {}
    for name in OVERLAY_ORDER:
        st = runs[name]["state"]
        prem = float(_premium_paid(runs[name]["rule"], spot_path.index).iloc[-1])
        rows[name] = {
            "final value": float(st["equity"].iloc[-1]),
            "return": float(st["equity"].iloc[-1] / st["equity"].iloc[0] - 1),
            "max drawdown": float(st["drawdown"].max()),
            # Net premium paid per year as a share of the AVERAGE spot — the drag figure the probe's
            # finding 3 estimated for a single ATM put, here measured on the actual rolls.
            "premium %/yr": prem / float(spot_path.mean()) / years,
        }
    return pd.DataFrame(rows).T


# ============================================================================
# EXPORT — the Track A (10-01) pattern, applied to the figures that exist.
# ============================================================================

def build_all():
    """Build every probe figure. Returns ``{filename_stem: figure}``, ready to show or write."""
    spot_path = load_spot_path()
    spot_ref = float(spot_path.iloc[0])
    ladder = build_ladder(spot_ref)
    iv_v1, iv_v2 = iv_paths(spot_path, ladder, spot_ref=spot_ref)
    put_v1 = put_paths(spot_path, ladder, iv_v1)
    put_v2 = put_paths(spot_path, ladder, iv_v2)
    peak, trough, _ = worst_drawdown_episode(spot_path)
    idx, strikes, mtm_flat, mtm_spike = episode_paths(spot_path, peak)
    real_iv = align_real_iv(load_real_iv(), spot_path)
    put_market = put_paths(spot_path, ladder, iv_paths_market(spot_path, ladder, real_iv))
    return {
        "iv_smirk": fig_smirk(),
        "iv_paths": fig_iv_paths(iv_v1, iv_v2, spot_ref),
        "put_paths": fig_put_paths(put_v1, put_v2, spot_path),
        "drawdown_episode": fig_drawdown_episode(idx, strikes, mtm_flat, mtm_spike,
                                                 spot_path, peak, trough),
        "overlay_values": fig_overlay_values(overlay_runs(spot_path), spot_path),
        # Kept as its OWN figure as well as being the bottom panel of put_paths_market below:
        # Finding 8 is about the vol level on its own terms (how far it moved, and against what
        # v1 assumes), Finding 9 about what that level did to the protection. Same series, two
        # questions — and the standalone one is what the Finding 8 section embeds.
        "real_iv_history": fig_real_iv_history(real_iv),
        "put_paths_market": fig_put_paths_market(put_v1, put_market, spot_path, real_iv),
    }


# Human-readable titles for the index page, keyed by the same stem build_all() returns. Kept
# beside the builders so a new figure cannot be added without a caption being noticed.
FIGURE_CAPTIONS = {
    "iv_smirk": "The synthetic IV surface at one spot — skew, term structure and convexity",
    "iv_paths": "Implied vol per ladder strike through time — v1 frozen vs v2 current-spot",
    "put_paths": "The ladder valued through time, against spot",
    "drawdown_episode": "Puts struck at the peak and carried through the drawdown",
    "overlay_values": "Protective put, put spread and collar, rolled every 63 bars, vs SPY alone",
    "real_iv_history": "SPY's implied volatility over the probe window (IBKR, not synthetic)",
    "put_paths_market": "The ladder valued with the observed volatility level AND current spot, both dynamic",
}


def write_index(out_dir, figures, captions=FIGURE_CAPTIONS):
    """Write a minimal index page linking every exported figure.

    Deliberately hand-rolled HTML with inline CSS and no build step: GitHub Pages serves this
    directory as static files, so anything requiring a bundler would need CI that does not
    exist yet. The stylesheet is ``theme.page_css()`` — the same one the 13-01 validation index
    uses, so the index, its sibling pages and the figures they link are one surface. It used to
    be spelled out here, which meant two copies of the page palette in two pipelines.
    """
    rows = "\n".join(
        f'      <li><a href="figures/{name}.html">{captions.get(name, name)}</a></li>'
        for name in figures
    )
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Portfolio Manager — testing option price dynamics over recent drawdowns</title>
<style>{theme.page_css()}</style></head><body>
  <h1>Testing option price dynamics over recent drawdowns</h1>
  <p>Pre-rendered, fully interactive Plotly figures — hover, zoom and legend toggles all work
     with no server. Rendered by
     <code>src/pipelines/option_probe_figures.py</code>; the write-up is
     <code>research/put_option_hedging/option_ladder_prices_probe.md</code>.</p>
  <ul>
{rows}
  </ul>
  <p class="note">Underlying: SPY close, 250 bars, 2025-07-28 to 2026-07-24. Findings 1-7 price off
     a SYNTHETIC surface with a constant ATM level; the real-IV figures added 2026-09-20 use
     IBKR's actual measured implied vol for the same window instead — see the write-up for what
     each does and does not support.</p>
</body></html>
"""
    (out_dir.parent / "index.html").write_text(html, encoding="utf-8")


def main(out_dir=DOCS_FIGURES):
    """Render every probe figure to standalone, fully interactive HTML.

    ``include_plotlyjs=PLOTLY_SRC`` points every figure at the single vendored copy in
    ``docs/assets/`` — rather than inlining ~3MB per figure, or depending on a CDN being reachable
    at view time. That is 10-01's stated choice, with one change from its original form: it used
    ``"directory"``, which writes a SECOND copy of the 4.2 MB library beside every directory of
    figures. With two sections on the site (13-01's 2026-09-26 amendment) that became two copies
    of the same file, so the library moved up to ``docs/assets/`` and both sections reference it.

    ``apply_export_theme`` is NOT optional here. A saved figure has no page div behind it, so a
    transparent background lets the browser paint its own white and the dark figure becomes
    unreadable. That is the exact failure theme.py's docstring records.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    figures = build_all()
    for name, fig in figures.items():
        theme.apply_export_theme(fig)
        # Widen the legend gap for the wider render. See theme.apply_export_spacing.
        theme.apply_export_spacing(fig)
        path = out_dir / f"{name}.html"
        fig.write_html(path, include_plotlyjs=PLOTLY_SRC)
        # The figure is now dark; the PAGE around it is not. Plotly's <body> carries no
        # background, so the margin outside the figure div is browser white until this injects
        # theme.BODY_CSS. One shared helper, so these pages, the 13-01 validation pages and both
        # indexes agree on what #111 means.
        path.write_text(theme.darken_page(path.read_text(encoding="utf-8")), encoding="utf-8")
    # The link-list index, kept as the fallback and as the home of FIGURE_CAPTIONS. It is written
    # FIRST so that if the report build below fails, docs/ still has a working landing page rather
    # than a stale one.
    write_index(out_dir, figures)
    # The narrative report (plan 10-01) replaces that index with the write-up plus these same
    # figures inline. Imported HERE rather than at module scope because build_report imports this
    # module's build_all — deferring breaks the cycle. The already-built (and already
    # export-themed) figures are passed straight in, so nothing is priced or rendered twice.
    from pipelines.build_report import build_report
    report = build_report(figures=figures, appendix="Appendix A")
    print(f"wrote {len(figures)} HTML figures to {out_dir}")
    print(f"wrote the narrative report to {report} ({report.stat().st_size / 1024:.0f} KB)")
    return figures


if __name__ == "__main__":
    main()
