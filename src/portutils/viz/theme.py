"""
THEME — the single source of truth for colour across every figure in the repo.

WHY THIS MODULE EXISTS
----------------------
"Off-white" was spelled four different ways (`#f2f5fa`, `#e0e0e0`, `#ffffff`, the CSS keyword
`white`) across `dash_timeseries_app.py`, `panel.py` and the pipelines, and the semantic palettes
(which colour is KMLM, which is the `mix` book) lived in `pipelines/rebalance_study.py` — a
PIPELINE owning a definition that `research/rebalancing/rebalance_realisation.py` then reached back into.
One import-light module fixes both: anything can ask for a colour without pulling in the
1,700-line Dash app, and there is one place to change when the palette changes.

FINISHED 2026-08-31. Defining the token was only half the job — the old sites went on carrying
hand-copied literals for months afterwards, so "one place to change" was aspirational rather than
true. ``panel.py``'s ``OFF_WHITE`` (:931), its PCA-waterfall title (:559) and
``rebalance_study.py``'s ``FIG_KW`` (:104) now all read ``INK`` from here.

ONE DIVERGENCE SURVIVES, DELIBERATELY: ``make_level_figure``'s ``font_color`` default
(``dash_timeseries_app.py:1542``, again at :1701) is the CSS keyword ``white``, i.e. full-strength
#ffffff, not this off-white. It is left alone pending a decision on whether the Dash surface
wants the brighter text — a question about design intent, not a stray literal.

THE RULE ABOUT WHERE THE DARK PALETTE APPLIES
---------------------------------------------
It applies where an HTML DOCUMENT is produced — a running Dash app, or a figure saved with
``write_html``. It does NOT apply to a figure built in a ``# %%`` cell and shown in the VS Code
interactive window: there, ``make_level_figure``'s transparent background inherits VS Code's own
dark theme and already looks correct. Baking an opaque background into ``make_level_figure``'s
defaults would fix the export case by breaking the inline case, which is why those defaults are
deliberately left alone and ``apply_export_theme`` exists instead.

That is the whole reason a standalone HTML opened in Chrome used to come out white: the figure was
transparent, the Dash page normally supplies a ``#111`` div behind it, and a saved file has no such
div — so the browser painted its own white. Chrome's dark mode styles its UI, not page content.
"""

import re
from datetime import date

# ============================================================================
# CORE PALETTE — the dark theme, used for HTML output (saved figures + Dash).
# ============================================================================

# Primary text: figure titles, axis titles, tick labels. A soft off-white rather than pure
# white — full-strength white on a near-black background glares and makes thin type shimmer.
INK = "#e0e0e0"

# Gridlines, zerolines and axis ticks. The plotly_dark grid tone: visible enough to read a value
# off, dim enough that the data sits in front of it rather than competing with it.
GRID = "#526070"

# The grid inside apply_dark_theme figures: white at 10%, so it composites against any surface.
# Kept apart from GRID, which the published pages and the console's style.css also use for solid
# borders and rules, where 10% white would all but vanish (merge of 2026-12-23).
PANEL_GRID = "rgba(255,255,255,0.1)"

ZEROLINE = "#526070"

# Background outside the plot frame (the "paper") and inside it (the axes region). Kept equal so
# the frame boundary is invisible and the whole figure reads as one dark surface.
PAPER_BG = "rgb(17,17,17)"
PLOT_BG = "rgb(17,17,17)"

# The Dash page div sitting behind the figure. Very slightly darker than the figure itself, so a
# transparent-background figure still lands on something dark.
PAGE_BG = "#111"

# De-emphasised series — the attribution residual ("cash / costs") and anything else that is a
# remainder rather than an instrument. Neutral grey on purpose: it must not read as one of the
# tickers.
MUTED = "#6e7681"

# Hover tooltips invert: dark text on a light box, because a dark tooltip on a dark chart has no
# edge and disappears into the background.
HOVER_FG = "black"
HOVER_BG = "white"


# ============================================================================
# SEMANTIC PALETTES — what a given thing is coloured, repo-wide.
#
# Moved here from pipelines/rebalance_study.py. `rebalance_study` re-exports them, so
# `study.TICKER_COLOURS` and friends keep working for the research scripts that use that spelling.
# ============================================================================

# Book colours, fixed so every figure in a study is mutually consistent: the same book is the same
# colour whether you are looking at equity, P&L split or weights.
BOOK_COLOURS = {
    "buy and hold": "#8b949e",                   # grey — the do-nothing baseline
    "daily rebalance": "#1f77b4",                # steel blue — the rebalanced book
    "daily rebalance + drawdown cut": "#d62728", # crimson — the discretionary overlay on top
}

# Ticker colours follow the hedge_sleeves.py scheme so charts read the same across the repo:
# KMLM yellow (grouped with the managed-futures/metals family), SPY steel blue.
#
# THIS DICT IS AN OVERRIDE TABLE, NOT THE PALETTE. It pins the handful of tickers that must
# keep one identity across every study in the repo. Any other ticker is coloured by
# ticker_colour_map() below — because a caller doing `TICKER_COLOURS.get(t, "#6baed6")` over
# an arbitrary holdings list paints EVERY unknown ticker the same blue, which is how a
# five-symbol stacked chart ends up looking like one series.
TICKER_COLOURS = {"KMLM": "#f0c040", "SPY": "#1f77b4", "MNA": "#d62728", "FLSP": "#9467bd"}

# ============================================================================
# CATEGORICAL SERIES PALETTE — for tickers with no fixed identity above.
#
# Eight hues, in a FIXED order that is itself the colour-blindness mechanism: the order was
# chosen so that every ADJACENT pair stays separable under simulated protanopia/deuteranopia/
# tritanopia, which is what matters for a stacked area where neighbouring bands touch.
# Validated against this repo's dark surface (PLOT_BG, rgb(17,17,17)):
#   lightness band  all 8 inside OKLCH L 0.48-0.67
#   chroma floor    all 8 >= 0.1
#   CVD separation  worst adjacent pair dE 8.4 (protan), target >= 8
#   normal vision   worst adjacent pair dE 19.3, floor >= 15
#   contrast        all 8 >= 3:1 against the surface
# Re-run the check before editing this list; do not re-order it by eye. The order IS the
# guarantee, so swapping two entries can silently break the adjacent-pair separation.
# ============================================================================
CATEGORICAL = [
    "#3987e5",  # 1 blue
    "#d95926",  # 2 orange
    "#199e70",  # 3 aqua
    "#c98500",  # 4 yellow
    "#d55181",  # 5 magenta
    "#008300",  # 6 green
    "#9085e9",  # 7 violet
    "#e66767",  # 8 red
]

# One idea in three steps, light to dark: a shallower to a deeper trigger, an older to a more recent
# crisis (2026-12-26, user). Lighter than SPY's blue at one end and darker at the other.
BLUE_STEPS = ("#b5d6fa", "#5c9fee", "#2458b8")

# Presentation order for funded put hedges. The short simulation identifiers
# remain stable so changing a caption never changes a saved run or its inputs.
# The blind roll shares the cash rule's orange at reduced opacity, preserving marker shapes.
PUT_HEDGES = {
    "blind roll": ("Blind roll", CATEGORICAL[1]),
    "V1, cash": ("Sell all at 8%, into cash", CATEGORICAL[1]),
    "all at 5%, SPY": ("Sell all at 5%, into SPY", "#e64c40"),
    "all at 8%, SPY": ("Sell all at 8%, into SPY", "#f39335"),
    "thirds, SPY": ("Sell in thirds, into SPY", "#e7c445"),
    "step down, SPY": ("Step down at 5%, into SPY", CATEGORICAL[2]),
    "step 8%, SPY": ("Step down at 8%, into SPY", "#83d34b"),
}
QUANT_GUILD_COLOURS = (CATEGORICAL[6], "#ec72ae")



# ============================================================================
# PUT-STRIKE RAMP — one sequential orange-to-yellow scale for every put strike.
#
# WHY A RAMP AND NOT CATEGORICAL SLOTS (user request, 2026-11-13). Strikes are ORDERED: a 0.80x
# put is "between" a 0.90x and a 0.70x one, and categorical slots threw that ordering away (the
# 0.80x line was aqua, between an orange 0.95x and a yellow 0.70x). With one hue family, every
# put reads as "a put" before it reads as "which put", and the darker the orange the nearer the
# money. The underlying keeps CATEGORICAL[0] blue, so it stays the one cool line on the panel.
#
# The stops are the user's own: the existing CATEGORICAL orange moves to 0.90x, a slightly
# darker orange takes 0.95x, and a brighter yellow than CATEGORICAL's #c98500 takes 0.70x.
# Strikes between stops are interpolated linearly in RGB, and strikes outside the range clamp
# to the end colour. Every stop is at least 3.4:1 against PLOT_BG (rgb(17,17,17)); the darkest,
# at 1.00x, is the tightest.
# ============================================================================
PUT_STRIKE_STOPS = (
    (0.70, "#f5c22a"),  # bright yellow: deepest out of the money
    (0.80, "#e9842b"),  # amber: midway between the user's yellow and orange
    (0.90, "#d95926"),  # CATEGORICAL[1], the orange the 0.95x line used to carry
    (0.95, "#c94d1f"),  # slightly darker orange
    (1.00, "#b8401a"),  # burnt orange: at the money
)


def put_strike_colour(moneyness):
    """Hex colour for a put struck at ``moneyness`` (strike / spot) on the orange-yellow ramp."""
    m = float(moneyness)
    stops = PUT_STRIKE_STOPS
    # Clamp outside the ramp rather than extrapolating, so no strike gets a colour that is not
    # on the scale the reader has learned.
    if m <= stops[0][0]:
        return stops[0][1]
    if m >= stops[-1][0]:
        return stops[-1][1]
    # Find the bracketing pair and interpolate each RGB channel between them.
    for (m0, c0), (m1, c1) in zip(stops, stops[1:]):
        if m0 <= m <= m1:
            w = (m - m0) / (m1 - m0)
            rgb0 = [int(c0[i:i + 2], 16) for i in (1, 3, 5)]
            rgb1 = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
            return "#" + "".join(f"{round(a + w * (b - a)):02x}" for a, b in zip(rgb0, rgb1))
    return stops[-1][1]


def ticker_colour_map(symbols, overrides=None):
    """Deterministic symbol -> colour, stable across runs and across figures.

    # ========================================================================
    # WHY A FUNCTION AND NOT A DICT
    # The set of tickers in a research script is whatever the account happens to
    # hold, so it cannot be enumerated in advance. This assigns each one a slot
    # from CATEGORICAL in a FIXED order — never a hash, never a cycle:
    #   * fixed order   the same basket always produces the same picture, so two
    #                   charts of the same book are directly comparable
    #   * never cycled  a 9th series does NOT wrap around to slot 1 and become a
    #                   twin of an existing band. It goes MUTED grey, which reads
    #                   as "not individually tracked" rather than lying about
    #                   identity. Eight is the honest limit of this encoding.
    # Symbols are consumed in the order given, so callers wanting a stable map
    # should pass a sorted list.
    # ========================================================================

    Parameters
    ----------
    symbols : iterable[str]
        Tickers to colour.
    overrides : dict[str, str] | None
        Fixed identities that must win. Defaults to TICKER_COLOURS; pass {} to
        ignore them entirely and colour purely by slot.

    Returns
    -------
    dict[str, str] — symbol -> hex colour.
    """
    overrides = TICKER_COLOURS if overrides is None else overrides
    out = {}
    slot = 0
    for sym in symbols:
        # A pinned ticker keeps its repo-wide colour and does NOT consume a slot, so the
        # unpinned names still start at the top of the palette.
        if sym in overrides:
            out[sym] = overrides[sym]
            continue
        if slot < len(CATEGORICAL):
            out[sym] = CATEGORICAL[slot]
            slot += 1
        else:
            # Past the eighth distinct hue, invent nothing. See the note above.
            out[sym] = MUTED
    return out

# Realised vs unrealised: green for banked, amber for still-at-risk. The whole point of the
# rebalancing study is the distinction, so it gets its own unambiguous pair.
SPLIT_COLOURS = {"realised": "#2ca02c", "unrealised": "#f0c040", "total": INK}

# When colour already means something else (a holding, a strategy), realised and unrealised are told
# apart by TEXTURE instead: solid is banked, a diagonal hatch is still at risk. The portfolio console
# introduced it and the strategy attributions share it (2026-12-24, user).
#
# How strongly each instrument's band is filled when COLOUR is the strategy: the underlying heavier,
# its options lighter, so one colour carries both.
INSTRUMENT_STRENGTH = {"underlying": 1.0, "options": 0.45}


def split_fill(colour, kind, strength=1.0, hatch="/"):
    """Fill settings of one ``realised`` or ``unrealised`` band, for ``go.Scatter(**...)``.

    ``hatch`` is the direction of the lines, for charts that lay one set of bands over another.
    """
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    shade = lambda alpha: f"rgba({r},{g},{b},{round(alpha * strength, 4)})"  # noqa: E731
    if kind == "realised":
        return dict(fillcolor=shade(0.85))
    # The SAME colour as a diagonal hatch over a faint tint, so the two read apart even for a dark
    # shade on the dark background, where a lower opacity alone looked almost identical.
    return dict(fillcolor=shade(0.18),
                fillpattern=dict(shape=hatch, fgcolor=colour if strength == 1 else shade(1.0),
                                 size=6, solidity=0.4))

# The attribution residual: whatever a book's equity did that weights-times-returns cannot explain
# (slippage, uninvested cash). Neutral grey on purpose — it must not read as one of the
# instruments, and it must be distinguishable from every TICKER_COLOURS entry above.
RESIDUAL_LABEL = "cash / costs"
RESIDUAL_COLOUR = MUTED


# ============================================================================
# FIGURE THEMING — the palette applied to a figure being BUILT.
#
# Lifted out of PanelBuilder (panel.py) on 2026-08-31, verbatim apart from the
# changes noted below. It lived there as two classmethods, which meant that
# only code willing to import an 1,100-line class that also loads CSVs could
# reuse it — so pipelines and research scripts each grew their own partial
# copy instead. It is not a panel concept; it is THE theme, and it belongs
# with the tokens it uses.
#
# PanelBuilder.dark_axis_style and PanelBuilder.apply_dark_theme both remain,
# as thin wrappers, so every existing call site is untouched.
# ============================================================================

def dark_axis_style(ink=INK, grid=PANEL_GRID):
    """
    Return the standard axis-style dict

    Was a classmethod on PanelBuilder so that it could reference the OFF_WHITE color constant
    defined at the class level, and so that it could be called directly on the class without
    needing an instance (e.g. PanelBuilder.dark_axis_style()). Now a plain function reading INK
    from this module: the class-level indirection existed only to reach a colour that already
    lives here, and OFF_WHITE is itself an alias of INK as of 2026-08-31.
    """
    return dict(
        showgrid=True,
        gridcolor=grid, # light transparent grid lines
        tickfont=dict(color=ink), # tick labels in off-white
        linecolor=ink, # axis lines in off-white, just like the ticks and labels
        zeroline=False,
        title_font=dict(color=ink), # axis title in off-white as well
    )


def apply_dark_theme(fig, # important: usually a now enriched figure object that we have created
                     height=None, # pixel height; None leaves it unset, so the figure fills its container
                     width=None, # pixel width; None likewise — see the note on responsiveness below
                     second_axis=False, # whether to apply the standard axis styling to a secondary y-axis (useful for the PCA waterfall plot where we have a secondary y axis for the cumulative variance)
                     ink=INK,
                     grid=PANEL_GRID,
                     **layout_overrides
                     # note that the ** syntax allows us to accept any number of additional keyword
                     #  arguments that will be collected into a dictionary called layout_overrides;
                     #  this is useful for allowing users to override or add to the base layout
                     #  settings when calling this method, without having to explicitly define every
                     #  possible layout parameter in the method signature
                     ):
    """
    Apply the standard dark transparent theme to *fig*.

    Extra keyword arguments are forwarded to ``fig.update_layout()``.

    CHANGED ON EXTRACTION (2026-08-31): ``height`` and ``width`` default to None rather than
    700/1200. A fixed pixel size is right for a Dash panel and wrong for a static page, which
    should fill the browser window; ``PanelBuilder.apply_dark_theme`` passes the old defaults, so
    its figures are unaffected. The play/animate button moved to that wrapper too — it is
    PanelBuilder's animation machinery, not part of a palette.
    """
    # ---- 1. Base Layout ----
    # we start by defining a base layout dict with the standard dark theme settings: we use the "plotly_dark"
    # template for overall styling,
    # the 'theme' being dark means that the default colors for text, axes, and gridlines will be light/off-white,
    #  which provides good contrast against the dark background;
    # and we set both the paper and plot background colors to transparent so that it can blend seamlessly
    # when embedded in the portfolio site, which has its own dark background
    #   (the portfolio site only has this dark background because the plots have transparent backgrounds while the
    #   rest of the site design is light on dark (due to the fact that we specify the theme as "plotly_dark"))
    base = dict(
        template="plotly_dark",
        paper_bgcolor='rgba(0,0,0,0)', # transparent background for embedding in the portfolio site, which has its own dark background; this way we get a seamless look without a black box around the plot
        plot_bgcolor='rgba(0,0,0,0)',
        # The three text roles plotly treats separately. Added on extraction: the original relied
        # on plotly_dark's own font colour for these, which is NOT this repo's ink.
        font=dict(color=ink),
        title_font=dict(color=ink),
        legend=dict(font=dict(color=ink)),
    )
    # Only pin a pixel size if the caller asked for one — see the docstring note.
    if height is not None:
        base['height'] = height
    if width is not None:
        base['width'] = width

    # The below allows us to override any of the base layout settings by passing additional keyword
    # arguments when calling apply_dark_theme.
    # note that base is a dictionary and using the .update() method allows us to update it with
    # the key-value pairs from layout_overrides, (e.g., if we have showlegend=True, the base dict
    #  will be updated to include that setting)
    base.update(layout_overrides)

    # in the belwo syntax, we apply the possibly overridden base layout settings to the figure
    # even though base is a dict, and fig_update_layout() accepts keyword arguments, the ** syntax allows us
    #  to unpack the key-value pairs in the base dictionary and pass them as keyword arguments to
    # fig.update_layout();
    fig.update_layout(**base)

    # ----- 2. Axis Styling ----

    # apply standard dark styling to all axes. NOTE — the two comments here previously described
    # the opposite of what the code does ("grid lines on x-axes only"); corrected on extraction
    # rather than carried across wrong. The code has always turned the x grid OFF and left the y
    # grid ON, i.e. HORIZONTAL rules only, which is the right default for a time series: you read
    # a level off the y-axis, and vertical rules just add noise.
    axis_style = dark_axis_style(ink=ink, grid=grid)

    # x-axes: same style, grid suppressed
    x_axis_style = {**axis_style, 'showgrid': False}
    fig.update_xaxes(x_axis_style)

    # y-axes keep the grid.
    # update_yaxes applies to EVERY y-axis in the figure (yaxis, yaxis2, etc.)
    # overwrite=False only affects nested dict properties (e.g. title=dict(...)): it merges
    # the existing nested dict with the update rather than replacing it wholesale.
    # for flat scalar properties (showgrid, gridcolor, tickfont, linecolor, etc.) the flag has
    # no effect — update_yaxes always overwrites them, including on yaxis2
    fig.update_yaxes(axis_style, overwrite=False)

    # Because update_yaxes above replaced any yaxis2-specific settings BESIDES nested dict properties
    # (i.e., title, overlyaing and side, unchanged, but showgrid and tickfont.color were replaced) that were written
    # in update_layout(**base) (step 1 above), we re-apply them here for the secondary axis.
    # merged = axis_style defaults overridden by whatever the caller passed as yaxis2 in layout_overrides
    # (e.g. range, title, overlaying, side, tickformat).
    # fig.update_layout(yaxis2=merged) MERGES into the existing yaxis2 object — it does NOT
    # wipe and replace it. Only the keys present in merged are touched; any other properties
    # already on yaxis2 (written by earlier calls) survive untouched.
    if second_axis:
        merged = {**axis_style, **layout_overrides.get('yaxis2', {})}
        fig.update_layout(yaxis2=merged)

    return fig


# ============================================================================
# EXPORT THEMING
# ============================================================================

# ---------------------------------------------------------------------------
# SPACING ON A FIGURE THAT CARRIES A SECONDARY (RIGHT-HAND) Y-AXIS.
# Moved here from pipelines/option_probe_figures.py on 2026-09-20: these are
# presentation numbers, and presentation numbers belong beside the palette they
# are tuned against rather than in whichever pipeline needed them first.
#
# One builder serves BOTH the interactive window and the published page, and the
# page renders the figure much wider. `legend.x` is a fraction of the PLOT AREA's
# width while the margin is in pixels, so the GAP between the plot's right edge
# and the legend is `(x - 1.0) * plot_width` PIXELS — it scales with the render.
#
# CORRECTED 2026-09-20. The reasoning here was previously inverted: it claimed a
# single x was "too tight once the page stretches the plot", but stretching the
# plot makes the same fraction a WIDER pixel gap, not a narrower one. The
# consequence of that inversion was a real bug — the NARROW inline render was
# given the SMALL fraction (1.04) and the wide export the large one (1.10), i.e.
# exactly backwards. What has to fit in the gap is the y2 tick labels (~22px),
# the title standoff (24px) and the rotated y2 title: about 60px. Inline, with a
# ~880px plot area, 1.04 bought only ~35px, so the y2 title rendered straight
# through the legend; the export's ~1180px plot area at 1.10 bought ~118px and
# looked fine, which is why the bug showed up inline ONLY.
#
# Both values are now 1.10, which clears 60px at either width (88px inline,
# 118px on the page). They stay as two constants — rather than collapsing into
# one — so the page value can still be tuned independently if a longer series
# name ever needs a different gap there; `apply_export_spacing` keeps swapping.
# ---------------------------------------------------------------------------

# Legend's left edge INLINE, as a fraction of the plot area's width (1.0 = the plot's right edge).
# Larger than it looks it should be ON PURPOSE: the inline plot area is the NARROW one, so it needs
# the bigger fraction to buy the same pixel gap. See the correction note above.
SECONDARY_AXIS_LEGEND_X = 1.10

# Legend's left edge in the EXPORTED figure (standalone page and report page). Applied only by
# `apply_export_spacing`, so changing it cannot affect what the interactive window shows.
SECONDARY_AXIS_LEGEND_X_EXPORT = 1.10

# Right margin in pixels — the strip the y2 ticks, the y2 title and the legend share.
SECONDARY_AXIS_MARGIN_R = 340

# Gap in pixels between the y2 tick labels and the rotated y2 title.
SECONDARY_AXIS_TITLE_STANDOFF = 24

# ---------------------------------------------------------------------------
# SIDE LEGEND FOR A FIGURE WITH NO SECONDARY AXIS.
#
# WHY THIS EXISTS SEPARATELY FROM THE BLOCK ABOVE. `apply_secondary_axis_spacing`
# solves a collision between a legend and a RIGHT-HAND AXIS, and it reserves 340px
# because three things share that strip: y2 ticks, the rotated y2 title and the
# legend. A stacked figure with no y2 has only the legend out there, so it needs a
# narrower strip — and it must not go through that function at all, whose own
# auto-detection would (correctly) decline to do anything.
#
# WHY NOT A HORIZONTAL LEGEND ACROSS THE TOP, which is what `fig_ladder` uses and
# what `fig_moneyness_stack` copied from it. That works at SEVEN entries and breaks
# at TEN: one series per moneyness level, plus the underlying, plus the real-IV
# path, plus the three lifecycle shape keys wraps onto a second row, and the second
# row renders straight through the figure title and its sub-line. Measured on the
# four-strike panels, 2026-10-17. A vertical legend grows DOWNWARD into space that
# is already reserved, so it cannot collide with the title however many entries it
# carries.
#
# `SIDE_LEGEND_X` is a fraction of the PLOT AREA's width, exactly like
# SECONDARY_AXIS_LEGEND_X — see the correction note above for why that unit makes
# the inline and exported values differ in meaning. It is deliberately NOT equal to
# SECONDARY_AXIS_LEGEND_X, so `apply_export_spacing`'s identity test does not fire
# on these figures: there is no y2 here whose ticks the gap would need to clear, and
# widening it on export would only steal width from three stacked panels.
# ---------------------------------------------------------------------------
SIDE_LEGEND_X = 1.02

# Right margin in pixels, reserved for the legend alone. Raise this if a longer
# series name is ever clipped — the legend grows rightwards into this strip.
SIDE_LEGEND_MARGIN_R = 260

# ---------------------------------------------------------------------------
# STACKED-SUBPLOT HEIGHT. Plotly's default figure height is 450px regardless of how many rows
# `make_subplots` was given — it sizes the FIGURE, not the panels inside it. A 2- or 3-row stacked
# figure left at that default renders every row squeezed into a fraction of 450px, which is
# unreadable once `.figure` (build_report._CSS) stretches the same figure to ~1600px wide on a
# published page: the chart gets wider and wider while staying exactly as short.
#
# Keyed by row count so a new stacked figure picks its height by asking "how many rows do I have"
# rather than by choosing a number: `fig_overlay_values` (2 rows) and `fig_put_paths_market` /
# `fig_ladder` (3 rows) all read from here. Values are the ones already in use across the repo,
# centralised here rather than left as three separate literals that could drift.
STACKED_FIGURE_HEIGHT = {2: 820, 3: 900, 4: 1080}


def _is_secondary_axis(fig, key):
    # `overlaying` names whichever axis is underneath, which is "y" on a single-panel figure but
    # "y3" for a secondary axis inside a subplot row — so test that it is SET, not that it is "y".
    return (key.startswith("yaxis") and key != "yaxis"
            and getattr(fig.layout, key).overlaying not in (None, ""))


def apply_secondary_axis_spacing(fig, *, enabled=None):
    """Clear the legend of a right-hand axis, in place, and return the figure.

    Plotly puts the legend immediately right of the plot area and does NOT count a right-hand axis
    as something to clear, so on a two-axis figure the y2 tick labels and its title render straight
    through the legend text. Pushing the legend further right, reserving margin for it and pushing
    the y2 title clear of its own ticks separates the three.

    Called during construction, so the interactive window and the export agree on everything but
    the one value `apply_export_spacing` changes.

    ``enabled`` overrides the auto-detection, which asks only WHETHER a secondary axis exists, not
    whether it is anywhere near the legend: on a stacked subplot the legend is anchored to the top
    of the figure, so a secondary axis in a lower row never reaches it and the reserved strip would
    only steal width from every panel. ``pipelines.option_probe_figures.fig_overlay_values`` passes
    its own data-driven flag for exactly that reason.
    """
    has_secondary = (any(_is_secondary_axis(fig, key) for key in fig.layout)
                     if enabled is None else enabled)
    if not has_secondary:
        return fig

    fig.update_layout(
        # Fraction of the PLOT AREA's width, not pixels. Anchored left so the legend grows
        # rightwards into the margin reserved below.
        legend=dict(x=SECONDARY_AXIS_LEGEND_X, xanchor="left", y=1.0, yanchor="top"),
        # The margin, in PIXELS, that the legend now lives in. Too small and the legend is
        # clipped; this is the number to raise if a longer series name is ever cut off.
        margin=dict(r=SECONDARY_AXIS_MARGIN_R),
    )
    # Push the y2 TITLE clear of its own tick labels. Plotly's default standoff assumes there is
    # nothing to its right, so on a wide render the rotated title drifts into the legend.
    for key in fig.layout:
        if _is_secondary_axis(fig, key):
            fig.layout[key].title.standoff = SECONDARY_AXIS_TITLE_STANDOFF
    return fig


def _date_axes(fig):
    """``(names, days)``: the bottom axes that carry dates (``x``, ``x2``), read off the traces themselves,
    and the longest stretch of days any one series covers."""
    found, days = set(), 0
    for tr in fig.data:
        x = getattr(tr, "x", None)
        if x is None or not len(x):
            continue
        first = next((v for v in x if v is not None), None)
        if getattr(getattr(x, "dtype", None), "kind", "") == "M" or hasattr(first, "year") or (
                isinstance(first, str) and re.match(r"\d{4}-\d{2}-\d{2}", first)):
            found.add(tr.xaxis or "x")
            ends = [str(v)[:10] for v in (first, x[-1])]
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", ends[1]):
                days = max(days, (date.fromisoformat(ends[1]) - date.fromisoformat(ends[0])).days)
    return found, days


def dates_on_every_panel(fig):
    """Month and year along every date axis, and beneath every panel of a stack (2026-12-27, user).

    A stack normally labels its last panel only. Each gap between its panels grows to hold the labels,
    and the figure grows by as much, so the panels keep their height. A chart without dates is returned
    as it was. Idempotent, as one figure is often written to two pages.
    """
    dated, days = _date_axes(fig)
    # A chart of a few weeks is labelled by the day, on two lines, and needs more room for them.
    gap_px = 40 if days < 120 else 24
    axes = [ax for ax in fig.select_xaxes() if ax.plotly_name.replace("axis", "") in dated]
    # Days appear only on a chart of a few weeks, or once a reader has zoomed in past a month, where month
    # labels would repeat. Plotly prints the part after the line break only where it changes.
    stops = [dict(dtickrange=["M1", None], value="%b %Y"), dict(dtickrange=[None, "M1"], value="%d %b\n%Y")]
    # Only a stack hides the labels of its upper panels, and only those panels need room for them.
    hidden = any(ax.showticklabels is False for ax in axes)
    for ax in axes:
        ax.update(showticklabels=True, tickformatstops=stops)
    panels = {tuple(ax.domain) for ax in fig.select_yaxes() if ax.domain and not ax.overlaying}
    if not hidden or len(panels) < 2:
        return fig
    margin, height = fig.layout.margin, fig.layout.height or 450
    # Plotly's own defaults where a margin or a height was never set.
    old = height - (100 if margin.t is None else margin.t) - (80 if margin.b is None else margin.b)
    # Every panel but the lowest has a gap beneath it. A height on the paper moves up by the gaps below it.
    gaps = sorted({low for low, _ in panels})[1:]
    new = old + gap_px * len(gaps)
    move = lambda y: (y * old + gap_px * sum(y >= g - 1e-9 for g in gaps)) / new  # noqa: E731
    for ax in fig.select_yaxes():
        if ax.domain:
            ax.domain = [move(y) for y in ax.domain]
    for ann in fig.layout.annotations:
        if ann.yref == "paper":
            ann.y = move(ann.y)
    for shape in fig.layout.shapes:
        if shape.yref == "paper":
            shape.y0, shape.y1 = move(shape.y0), move(shape.y1)
    # A legend below the plot keeps its distance from it.
    for name in [n for n in fig.layout.to_plotly_json() if re.fullmatch(r"legend\d*", n)]:
        legend = fig.layout[name]
        if legend.y is not None:
            legend.y = move(legend.y)
    fig.update_layout(height=height + new - old)
    return fig


def apply_export_spacing(fig):
    """Widen the legend gap for a figure about to be SAVED, in place, and return it.

    The one layout difference between what the interactive window shows and what is published.
    Every colour, font and grid line is already identical because both go through
    ``apply_export_theme``; spacing has to differ because ``legend.x`` is a fraction of the plot
    area's width, so the same number is a narrower gap inline than on the full-width page.

    Only figures that went through ``apply_secondary_axis_spacing`` carry a legend x at all, which
    is exactly the set this needs to touch — hence the identity test against the inline constant
    rather than a flag threaded through every caller. Idempotent.

    Every published figure passes through here last, so its dates are labelled here too.
    """
    dates_on_every_panel(fig)
    if fig.layout.legend.x == SECONDARY_AXIS_LEGEND_X:
        fig.update_layout(legend=dict(x=SECONDARY_AXIS_LEGEND_X_EXPORT))
    return fig


def apply_side_legend(fig, *, margin_r=SIDE_LEGEND_MARGIN_R, x=SIDE_LEGEND_X):
    """Put the legend down the RIGHT-HAND SIDE and reserve room for it, in place.

    For a figure with many series and NO secondary axis — a stacked multi-series panel, where a
    horizontal legend across the top wraps onto a second row and renders through the title.
    Anchored top-left so it grows downward and rightwards into the margin reserved here, never
    upward into the title.

    Called during construction, like ``apply_secondary_axis_spacing``, so the interactive window
    and the export agree. ``apply_export_spacing`` deliberately does NOT touch these figures —
    see ``SIDE_LEGEND_X``'s own note for why widening the gap on export would be wrong here.
    """
    fig.update_layout(
        legend=dict(orientation="v", x=x, xanchor="left", y=1.0, yanchor="top"),
        margin=dict(r=margin_r),
    )
    return fig


# Names that keep their capital in a sentence-case title. Anything with two capitals or a digit in it
# (SPY, QQQ, GFC, B-spline) keeps its form without being listed.
# Names made of ordinary words, which take capitals only together.
PROPER_PHRASES = ("Great Financial Crisis",)
PROPER_NOUNS = frozenset(
    "January February March April May June July August September October November December "
    "Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec "
    "Quant Guild Iran Israel Nvidia Anthropic Huang Jensen Hormuz".split())
_CAPITALISED = re.compile(r"(?<![A-Za-z&])[A-Z][a-z]+(?![A-Za-z])")


def sentence_case(text):
    """``text`` with a capital for its first word and for proper nouns only (2026-12-27, user).

    The first word is the first one with nothing but tags and punctuation before it, so a title that
    opens on a number or a ticker continues in lower case."""
    named = [m.span() for phrase in PROPER_PHRASES for m in re.finditer(re.escape(phrase), text or "")]

    def lower(m):
        if any(a <= m.start() < b for a, b in named):
            return m[0]
        before = re.sub(r"<[^>]*>", "", text[:m.start()])
        first = not re.search(r"[A-Za-z0-9]", before)
        return m[0] if first or m[0] in PROPER_NOUNS else m[0].lower()
    return _CAPITALISED.sub(lower, text) if text else text


def apply_sentence_case(fig):
    """Put every title a finished figure carries in sentence case: title, panels, axes, colour bar,
    legend and buttons.

    Done in one place at the point of export, so that a page cannot mix the two styles whichever
    builder drew the chart. The sub-title is prose and is left alone, and so are the names of dated
    events, which hold proper nouns of their own."""
    if fig.layout.title.text:
        # The sub-title starts at the first <sub>, and a long title is wrapped with <br> before it.
        head, mark, tail = fig.layout.title.text.partition("<br><sub>")
        fig.layout.title.text = sentence_case(head) + mark + tail
    for axis in (*fig.select_xaxes(), *fig.select_yaxes()):
        if axis.title.text:
            axis.title.text = sentence_case(axis.title.text)
    for ann in fig.layout.annotations:
        # Panel titles are placed on the paper. A note tied to a date or a value is not a title.
        if ann.xref == "paper" and ann.yref == "paper" and not ann.showarrow:
            ann.text = sentence_case(ann.text)
    for menu in fig.layout.updatemenus:
        for button in menu.buttons:
            button.label = sentence_case(button.label)
    if fig.layout.meta and fig.layout.meta.get("tab"):
        fig.layout.meta = {**fig.layout.meta, "tab": sentence_case(fig.layout.meta["tab"])}
    for trace in fig.data:
        bar = getattr(trace, "colorbar", None)
        if bar is not None and bar.title.text:
            bar.title.text = sentence_case(bar.title.text)
        if (trace.legendgroup or "").startswith("event: "):
            continue
        if trace.name:
            trace.name = sentence_case(trace.name)
        if trace.legendgrouptitle.text:
            trace.legendgrouptitle.text = sentence_case(trace.legendgrouptitle.text)
    return fig


def apply_export_theme(fig, *, ink=INK, grid=GRID, paper=PAPER_BG, plot=PLOT_BG):
    """Stamp the dark palette onto a FINISHED figure, in place, and return it.

    Called immediately before ``write_html``. Applied to a completed figure rather than threaded
    through figure construction on purpose: the ``fig_*`` builders in
    ``pipelines/rebalance_study.py`` serve BOTH the pipeline (which saves HTML) and
    ``research/rebalancing/rebalance_realisation.py`` (which shows the same figures inline). Theming at the
    point of export means one implementation serves both, with no ``theme=`` argument to thread
    through five signatures and no change to what the interactive window sees.

    Only presentation attributes are touched — never traces, never data.
    """
    fig.update_layout(
        # Opaque backgrounds. This is the actual fix for white standalone HTML: the saved document
        # has no page div behind it, so the figure has to bring its own surface.
        paper_bgcolor=paper,
        plot_bgcolor=plot,
        # Global font, then the specific roles. Plotly does not reliably inherit the global font
        # colour into axis tick labels, so each role is set explicitly rather than assumed.
        font=dict(color=ink),
        title_font=dict(color=ink),
        legend=dict(font=dict(color=ink)),
    )
    # Axes are updated separately because update_layout's xaxis/yaxis keys would clobber, rather
    # than merge with, whatever tick configuration the figure already carries.
    fig.update_xaxes(
        gridcolor=grid, zerolinecolor=grid, linecolor=grid, tickcolor=grid,
        title_font=dict(color=ink), tickfont=dict(color=ink),
    )
    fig.update_yaxes(
        gridcolor=grid, zerolinecolor=grid, linecolor=grid, tickcolor=grid,
        title_font=dict(color=ink), tickfont=dict(color=ink),
    )
    return fig


# ============================================================================
# THE PAGE SURFACE — CSS, not Plotly attributes.
#
# `apply_export_theme` above darkens the FIGURE. It cannot darken the PAGE: a document written by
# `fig.write_html(full_html=True)` carries a bare `<body>` with no background of its own, so the
# margin around the figure div is whatever the browser paints — white. The figure is then a dark
# rectangle on a white sheet, which is the half-fixed version of the failure the module docstring
# records.
#
# These live HERE rather than in either pipeline because BOTH produce pages off the same palette:
# `pipelines/option_probe_figures.write_index` and `research/put_option_hedging/option_hedge_structures_probe`'s
# GFC index. Two copies of "what colour is the page" is two things to forget to change.
# ============================================================================

# The minimum rule that makes a page dark: the surface behind the figure, the default text colour
# for anything the figure does not draw, and no body margin (Plotly's own div manages its spacing).
BODY_CSS = f"html,body{{background:{PAGE_BG};color:{INK};margin:0}}"

# The same rule as a complete <style> element, ready to inject into a document that already has a
# <head>. Kept as a constant rather than built per call so `darken_page`'s idempotence check below
# is an exact string comparison.
BODY_STYLE_TAG = f"<style>{BODY_CSS}</style>"


def darken_page(html):
    """Inject the page background into an already-written HTML document, before ``</head>``.

    Post-processing the document rather than assembling it by hand: ``fig.write_html`` owns the
    script tags, the div id and the config JSON, and re-implementing all of that just to add one
    ``<style>`` would be a second thing to keep in step with Plotly's output format.

    Idempotent — a document that already carries the tag is returned unchanged, so re-running an
    export does not grow the file. Returns the HTML rather than writing it, so the caller keeps
    control of encoding and of the path.
    """
    if BODY_STYLE_TAG in html:
        return html
    return html.replace("</head>", f"{BODY_STYLE_TAG}</head>", 1)


def page_css(max_width="46rem"):
    """The full stylesheet body for a HAND-ROLLED page — an index, a narrative report.

    Everything `BODY_CSS` covers, plus the typographic and link treatment those pages share:
    readable measure, system font stack, links in the first categorical colour (so a link and the
    first series on the page below it are the same hue), `MUTED` for caveat lines, `GRID` for
    table rules — the same tone the gridlines inside the figures use, so a table and a chart on
    one page do not disagree about what a faint line looks like.

    `max_width` is the one thing that legitimately varies: a link list wants a narrow measure, a
    page with a wide summary table wants more. Returned WITHOUT the enclosing <style> tag so a
    caller can append its own page-specific rules.
    """
    return (
        f"body{{background:{PAGE_BG};color:{INK};"
        "font:16px/1.6 system-ui,-apple-system,sans-serif;"
        f"max-width:{max_width};margin:0 auto;padding:3rem 1.5rem}}"
        f"a{{color:{CATEGORICAL[0]}}}"
        "li{margin:.5rem 0}"
        f"p.note,.note{{color:{MUTED};font-size:.9rem}}"
        "table{border-collapse:collapse}"
        f"td,th{{border:1px solid {GRID};padding:.35rem .6rem;text-align:right}}"
        "th:first-child,td:first-child{text-align:left}"
    )
