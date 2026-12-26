"""
THE COMPARISON TABLES OF THE PUT-HEDGE PAGES, DRAWN AS CHARTS (2026-12-26, user).

Appendices C and D compared strikes and selling rules in wide tables, in which no pattern could be
seen. Each function here takes the tables those pages already compute and returns one figure per table,
through the shared builder ``option_grid_figures.fig_levels``: one panel per measure, one position per
strategy or strike, and SPY as the line to beat.

THE TABLE STAYS THE SOURCE. The numbers are read back from the same Markdown the pages used to print,
so a chart cannot show a value that differs from the ones quoted in the text, and the hover gives each
value exactly as the table worded it. A changed column heading fails the build (``Table.col``).

A write-up places a figure with ``<!--FIGURE:levels-name-->`` where the table stood.

Pure: no IO and no simulation.
"""

import re

import pipelines.option_grid_extension as ext
import pipelines.option_grid_figures as gridfig
from portutils.viz import theme

NAMES = {rule: label for rule, (label, _) in theme.PUT_HEDGES.items()}
RULE_COLOUR = {label: colour for label, colour in theme.PUT_HEDGES.values()}
SPY_ONLY, GUILD = "SPY only", "Quant Guild rule"
COLOURS = {SPY_ONLY: theme.CATEGORICAL[0], **RULE_COLOUR,
           **dict(zip((GUILD, f"{GUILD}, puts at modelled prices"), theme.QUANT_GUILD_COLOURS))}
FADED = (NAMES["blind roll"],)
INTO_SPY, INTO_CASH = RULE_COLOUR[NAMES["all at 8%, SPY"]], RULE_COLOUR[NAMES["V1, cash"]]
HEDGE = theme.CATEGORICAL[1]
UNDERLYING = {"SPY": theme.CATEGORICAL[0], "QQQ": theme.CATEGORICAL[6], "SMH": theme.CATEGORICAL[2]}
IN_SAMPLE = "IN-SAMPLE. " + gridfig.MARK_CAVEAT + "."
SPY_LINE = "Dashed line = SPY held alone. "


def num(cell):
    """The number in one table cell, or None. Percentages come back as fractions."""
    m = re.match(r"^[*$]*([+−-]?[\d.,]+)\s*(%?)", str(cell).strip())
    if not m:
        return None
    x = float(m.group(1).replace("−", "-").replace(",", ""))
    return x / 100 if m.group(2) else x


def sales(cell):
    """``[(multiple, words)]`` from "30 March at 1.25×, 20 November at 8.62×"."""
    return [(float(m), f"{m}× cost on {d}") for d, m in re.findall(r"(\d{1,2} \w+(?: \d{4})?) at ([\d.]+)×", cell)]


class Table:
    """One of the pages' Markdown tables, by column heading."""

    def __init__(self, text):
        lines = [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines()]
        self.head, self.rows = lines[0], lines[2:]

    def col(self, name, nth=0):
        """The words of one column. ``nth`` picks between columns that share a heading."""
        at = [i for i, h in enumerate(self.head) if h == name]
        if len(at) <= nth:
            raise KeyError(f"no column {name!r} (number {nth}) among {self.head}")
        return [r[at[nth]].replace("**", "") for r in self.rows]

    def start(self, prefix):
        """The headings that begin with ``prefix``, in order."""
        return [h for h in dict.fromkeys(self.head) if h.startswith(prefix)]

    def where(self, name, value):
        out = Table.__new__(Table)
        i = self.head.index(name)
        out.head, out.rows = self.head, [r for r in self.rows if r[i] == value]
        return out


def ser(words, name="", **more):
    """One series from a column's words."""
    return dict(name=name, values=[num(w) for w in words], text=words, **more)


def with_spy(series, words):
    """The same series with SPY's value taken from its own row, the first in the strategy tables."""
    return {**series, "spy": num(words[0]), "spy_text": words[0]}


def flat(value, words=None, name="SPY"):
    """SPY's line at one value."""
    return dict(spy=value, spy_text=words or f"{value:g}", spy_name=name)


def strike_colours(labels):
    return {s: theme.put_strike_colour(num(s)) for s in labels}


# ============================================================================
# THE SELLING RULES, for Appendix C and Appendix D alike
# ============================================================================
def rule_figure(names, panels, title, sub="", closed=()):
    return gridfig.fig_levels(names, panels, title, sub, colours=COLOURS, faded=FADED,
                              closed=[c for c in closed if c in names], switch="Strategy")


def cost_basis_levels(md, span, closed=()):
    """What each unit of SPY has cost, the return, and the deepest fall, on two days."""
    t = Table(md)
    names, heads = t.col("Rule"), t.start("Effective Cost Basis, ")
    days = [h.split(", ", 1)[1] for h in heads]
    look = [dict(group="Measured on", hollow=i == 0) for i in (0, 1)]
    basis = [with_spy(ser(t.col(h), d, **k), t.col(h)) for h, d, k in zip(heads, days, look)]
    ret = [with_spy(ser(t.col("Return", i), days[i], **look[i]), t.col("Return", i)) for i in (0, 1)]
    dd = t.col("Maximum Drawdown")
    return rule_figure(names, [
        dict(title="Effective cost basis", axis="Cost per Unit of SPY", tick="$.0f", down=True, series=basis),
        dict(title="Return since the start", axis="Return", tick="+.0%", series=ret),
        dict(title="Maximum drawdown over the whole period", axis="Maximum Drawdown", tick=".0%", down=True,
             series=[with_spy(ser(dd), dd)])],
        f"Cost Basis, Return and Drawdown by Strategy, {span}",
        f"75% budget. In-sample. Rings = {days[0]}, the low of SPY. Filled circles = {days[1]}. "
        "Lines = SPY held alone, on the same two days. Higher is better in every panel.", closed)


def recovery_levels(md, closed=()):
    """What each rule held at the low of SPY, and what it earned from there."""
    t = Table(md)
    names = t.col("Rule")
    col = lambda head, name, group, hollow: ser(t.col(head), name, group=group, hollow=hollow)  # noqa: E731
    of_spy = lambda s: with_spy(s, s["text"])  # noqa: E731
    days = t.col("Trading Days to Recover Half")
    reached = [None if w.startswith("Not") else w for w in days]
    never = [re.search(r"\d+", w).group(0) if w.startswith("Not") else None for w in days]
    speed = [with_spy(dict(ser([w or "" for w in reached], "Half recovered", group="Time to recover"),
                           hollow=False), days)]
    if any(never):
        # Never reached: a ring at the last day followed, which is the least it could have taken.
        speed.append(dict(name="Not by the last day", group="Time to recover", hollow=True,
                          values=[float(n) if n else None for n in never],
                          text=[f"not within {n} trading days" if n else "" for n in never]))
    return rule_figure(names, [
        dict(title="Held at the low, per unit of SPY at the start", axis="Units", tick=".1f", series=[
            of_spy(col("SPY Units at the Low", "SPY", "Units held", True)),
            col("Puts at the Low", "Puts", "Units held", False)]),
        dict(title="Where the return came from", axis="Points of Value at the Low", tick="+.0f", series=[
            of_spy(col("Return from SPY", "From SPY", "Return", True)),
            col("Return from Puts", "From puts", "Return", False)]),
        dict(title="Total return, and share of the loss recovered", axis="Percent", tick=".0%", series=[
            of_spy(col("Total Return", "Total return", "Recovery", True)),
            of_spy(col("Share of the Loss Recovered", "Share of loss recovered", "Recovery", False))]),
        dict(title="Trading days until half the loss was recovered", axis="Trading Days", tick=".0f", down=True,
             series=speed)],
        "The Recovery by Strategy, March 2009 to December 2010",
        "75% budget. In-sample. Counted from the low of SPY, with each strategy holding what it held by "
        "then. Lines = SPY held alone. The last panel is drawn downwards, so that a faster recovery is higher.", closed)


# ============================================================================
# APPENDIX C
# ============================================================================
def appendix_c(v):
    """``{stem: figure}`` from Appendix C's values."""
    figs = {"levels-basis": cost_basis_levels(v["m_basis_table"], "October 2007 to December 2010"),
            "levels-recovery": recovery_levels(v["m_recovery_table"])}
    levels = gridfig.fig_levels
    blind, armed = Table(v["blind_table"]), Table(v["armed_table"])
    spy = {h: blind.where("Strike", "SPY").col(h)[0] for h in ("Return", "Maximum Drawdown")}
    gfc = {h: flat(num(w), w) for h, w in spy.items()}

    # ---- the assumptions, one at a time ----
    t = Table(v["restatement_table"])
    heads = lambda start: [ser(t.col(h), k, group="Strike", colour=theme.put_strike_colour(num(k)))  # noqa: E731
                           for h in t.start(start) for k in [h.rsplit(", ", 1)[1]]]
    crisis, year = heads("Crisis Return"), heads("Median One-Year Score")
    crisis[0].update(gfc["Return"]), year[0].update(flat(1.0))
    figs["levels-assumptions"] = levels(
        t.col("Change, Added to Those Above"),
        [dict(title="Return through the 2007 to 2009 crisis", axis="Return", tick=".0%", series=crisis),
         dict(title="Median score over the one-year windows", axis="Score (SPY = 1)", tick=".2f", series=year)],
        "The Effect of Each Change in Assumptions", "Each step keeps the changes to its left, and the last is "
        "the strategy tested here. " + SPY_LINE + "In-sample.", lines=True, panel_px=280)

    # ---- the strikes in the crisis ----
    def by_strike(table, title, more=()):
        some = [r for r in table.col("Strike") if r != "SPY"]
        pick = lambda h: table.col(h)[:len(some)]  # noqa: E731
        return levels(some, [
            dict(title="Return", tick=".0%", series=[ser(pick("Return"), **gfc["Return"])]),
            dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True,
                 series=[ser(pick("Maximum Drawdown"), **gfc["Maximum Drawdown"])]),
            dict(title="Score", axis="Score (SPY = 1)", tick=".1f", series=[ser(pick("Score"), **flat(1.0))]),
            *({"title": t, "axis": a, "tick": ".2f", "series": [ser(pick(h), **flat(1.0))]} for t, a, h in more)],
            title, SPY_LINE + "Higher is better in every panel. " + IN_SAMPLE, colours=strike_colours(some),
            axis_title="Strike", panel_px=190)
    figs["levels-blind"] = by_strike(blind, "Four Strikes Held to Expiry, October 2007 to March 2009")
    figs["levels-armed"] = by_strike(armed, "Four Strikes Sold Early, October 2007 to March 2009",
                                     [("Units of SPY held at the end", "SPY Units", "SPY Units at the End")])
    t = Table(v["compare_table"])
    names = t.col("Strike")
    pair = lambda h: [ser(t.col(f"{h}, Rolled"), "Held to expiry", group="Puts", hollow=True, **gfc[h]),  # noqa: E731
                      ser(t.col(f"{h}, Sold Early"), "Sold early", group="Puts")]
    figs["levels-compare"] = levels(
        names, [dict(title="Return", tick=".0%", series=pair("Return")),
                dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True,
                     series=pair("Maximum Drawdown"))],
        "Holding to Expiry against Selling Early, at Two Strikes",
        SPY_LINE + "Higher is better in both panels. " + IN_SAMPLE, colours=strike_colours(names), axis_title="Strike")

    # ---- the six named windows ----
    t, s, r, sold = (Table(v[k]) for k in ("window_dd_table", "window_score_table", "window_ret_table",
                                           "window_sales_table"))
    windows, strikes = t.col("Window"), s.head[1:]
    per = lambda table, **first: [  # noqa: E731
        ser(table.col(k), k, group="Strike", colour=theme.put_strike_colour(num(k)), **(first if i == 0 else {}))
        for i, k in enumerate(strikes)]
    each = lambda words: dict(spy=[num(w) for w in words], spy_text=words)  # noqa: E731
    fired = []
    for k in dict.fromkeys(sold.col("Strike")):
        cells = dict(zip(sold.where("Strike", k).col("Window"), sold.where("Strike", k).col(sold.head[2])))
        fired.append(dict(name=k, group="Strike", colour=theme.put_strike_colour(num(k)),
                          values=[sales(cells[w]) for w in windows]))
    fired[0].update(flat(1.0, name="Cost"))
    figs["levels-windows"] = levels(windows, [
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True, dodge=.17,
             series=per(t, **each(t.col("SPY Maximum Drawdown")))),
        dict(title="Score", axis="Score (SPY = 1)", tick=".1f", dodge=.17, series=per(s, **flat(1.0))),
        dict(title="Value of the puts at each early sale", axis="Multiple of Cost", tick=".0f", dodge=.17,
             series=fired)],
        "Drawdown, Score and Early Sales in the Six Named Windows",
        "Blue lines = SPY in that window. The last panel shows the deepest and the nearest strike, and is empty "
        "where no put was sold. " + IN_SAMPLE)
    figs["levels-window-returns"] = levels(windows, [
        dict(title="Return", tick=".0%", dodge=.17, series=per(r, **each(r.col("SPY"))))],
        "Return in the Six Named Windows", "Blue lines = SPY in that window. " + IN_SAMPLE, panel_px=360)

    # ---- 2026 ----
    t = Table(v["y2026_table"])
    base = {u: t.where("underlying", u).where("strategy", "unhedged") for u in UNDERLYING}
    picks = [x for x in t.where("underlying", "SPY").col("strategy") if x != "unhedged"]

    def by_underlying(table, name_col, names, head, source=None):
        out = []
        for u, colour in UNDERLYING.items():
            some = table.where("underlying", u)
            cells = dict(zip(some.col(name_col), some.col(head)))
            words = base[u].col(source or head)[0]
            out.append(dict(ser([cells[n] for n in names], u, group="Underlying", colour=colour),
                            **flat(num(words), words, f"{u} alone"), spy_colour=colour))
        return out
    shade = "Dashed, dotted and dash-dotted lines = SPY, QQQ and SMH held alone. "
    figs["levels-2026"] = levels(picks, [
        dict(title="Return", tick=".0%", series=by_underlying(t, "strategy", picks, "return")),
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True,
             series=by_underlying(t, "strategy", picks, "max drawdown")),
        dict(title="Maximum drawdown, without the days of doubtful volatility data", axis="Maximum Drawdown",
             tick=".0%", down=True, series=by_underlying(t, "strategy", picks, t.head[-1]))],
        "Return and Drawdown over 2026, by Strike and Underlying", shade + IN_SAMPLE, axis_title="Strike")
    t = Table(v["energy_table"])
    short = {"0.95× put hedge": "0.95× put hedge", "energy diversifier": "XLE bought with the premium"}
    t.rows = [[r[0], short.get(r[1], "80/20 split with XLE" if "fixed" in r[1] else r[1]), *r[2:]] for r in t.rows]
    names = [x for x in t.where("underlying", "SPY").col("strategy") if x != "unhedged"]
    figs["levels-energy"] = levels(names, [
        dict(title="Return", tick=".0%", series=by_underlying(t, "strategy", names, "return")),
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True,
             series=by_underlying(t, "strategy", names, "max drawdown"))],
        "Put Hedge against an Energy Holding, 2026", shade + IN_SAMPLE)
    t = Table(v["cross_table"])
    alone, t.rows = t.rows[0], t.rows[1:]
    names = t.col("portfolio")
    of = dict(zip(t.head, alone))
    figs["levels-cross"] = levels(names, [
        dict(title="Return", tick=".0%", series=[ser(t.col("return"), **flat(num(of["return"]), of["return"]))]),
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".1%", down=True,
             series=[ser(t.col("max drawdown"), **flat(num(of["max drawdown"]), of["max drawdown"]))]),
        dict(title="Value of the puts at each sale", axis="Multiple of Cost", tick=".0f", series=[
            dict(name="", values=[sales(x) for x in t.col("monetised")], **flat(1.0, name="Cost"))])],
        "SPY Hedged with Puts on SPY, QQQ or SMH, 2026", SPY_LINE + IN_SAMPLE,
        colours={n: UNDERLYING[re.search(r"\+ (\w+)", n).group(1)] for n in names})
    t = Table(v["trigger_table"])
    names = list(dict.fromkeys(f"{u} {k}" for u, k in zip(t.col("underlying"), t.col("strike"))))
    under = [n.split()[0] for n in names]

    def by_trigger(head, reader, **first):
        out = []
        for i, trig in enumerate(dict.fromkeys(t.col("trigger"))):
            words = t.where("trigger", trig).col(head)
            out.append(dict(name=f"Sold at {trig}", group="Trigger", hollow=i > 0,
                            values=[reader(w) for w in words], text=words, **(first if i == 0 else {})))
        return out
    unhedged = lambda h: each([base[u].col(h)[0] for u in under])  # noqa: E731
    figs["levels-triggers"] = levels(names, [
        dict(title="Return", tick=".0%", series=by_trigger("return", num, **unhedged("return"))),
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True,
             series=by_trigger("max drawdown", num, **unhedged("max drawdown"))),
        dict(title="Value of the puts at each sale", axis="Multiple of Cost", tick=".0f", dodge=.14,
             series=by_trigger("monetised", sales, **flat(1.0, name="Cost")))],
        "An 8% against a 10% Trigger over 2026", "Colour = underlying. Blue lines = the underlying held alone. "
        + IN_SAMPLE, colours={n: UNDERLYING[u] for n, u in zip(names, under)})
    for fig in (figs["levels-triggers"],):
        # The short lines are each put's own underlying here, and not SPY.
        for tr in fig.data:
            if tr.name == "SPY":
                tr.name = "Underlying alone"
                if tr.text is not None:
                    tr.text = [x.replace("<br>SPY ", "<br>underlying alone ") for x in tr.text]

    t = Table(v["attribution_table"])
    names = t.col("strike")
    parts = zip(("spot", "vol level", "skew slide", "time"), ext.FACTOR_STYLE.values())
    figs["levels-attribution"] = levels(names, [
        dict(title="Overall value of the put", axis="Multiple of Premium", tick=".0f", series=[
            ser(t.col("value, × premium"), "Overall value", group="Put value", colour=HEDGE, **flat(1.0, name="Cost")),
            ser(t.col("value with full tenor"), "Had the full tenor been left", group="Put value", colour=HEDGE,
                hollow=True)]),
        dict(title="Contribution of each input", axis="Multiples of Premium", tick="+.0f", dodge=.12, series=[
            ser(t.col(h), name, group="Contribution from", colour=colour) for h, (name, colour) in parts])],
        "What Moved Each Put by the March Trough, SPY, 2026",
        "The overall value is 1 plus the four contributions. IN-SAMPLE, model marks.", axis_title="Strike", panel_px=270)

    # ---- the one-year windows ----
    t = Table(v["best_trigger_table"])
    score = [ser(t.col("Its Median Score"), "Best trigger", group="Median score", colour=theme.INK, hollow=True,
                 **flat(1.0)),
             ser(t.col(t.start("Median Score at")[0]), "Sold at 8%", group="Median score", colour=INTO_SPY),
             ser(t.col("Median Score, Held to Expiry"), "Held to expiry", group="Median score", colour="#a0461f")]
    figs["levels-best-trigger"] = levels(t.col("Strike"), [
        dict(title="Median score", axis="Score (SPY = 1)", tick=".2f", series=score),
        dict(title="The best trigger at each strike", axis="Trigger", tick=".0%",
             series=[ser(t.col("Best Trigger"), "Best trigger", group="Median score", colour=theme.INK, hollow=True)])],
        "The Best Trigger at Each Strike", SPY_LINE + f"{v['grid_n']} one-year windows. " + IN_SAMPLE, lines=True,
        axis_title="Strike", panel_px=270)
    kinds = {"All": theme.INK, **{k.capitalize(): c for k, c in gridfig.KIND_COLOUR.items()}}
    t = Table(v["spread_table"])
    names = [f"{k} ({n})" for k, n in zip(t.col("Type of Window"), t.col("Windows"))]
    figs["levels-spread"] = levels(names, [dict(title="Median score", axis="Score (SPY = 1)", tick=".2f", series=[
        ser(t.col("Highest Median"), "Best combination", group="Median score", **flat(1.0)),
        ser(t.col("Lowest Median"), "Worst combination", group="Median score", hollow=True)])],
        "The Best and Worst Combination, by Type of Window", SPY_LINE + "Early sales only. " + IN_SAMPLE,
        colours={n: kinds[n.split(" (")[0]] for n in names}, panel_px=330)
    t = Table(v["optima_table"])
    names, tied = t.col("Type of Window"), []
    for w in t.col("Best Trigger Tested"):
        ends = [int(x) for x in re.findall(r"(\d+)%", w)]
        tied.append([(x / 100, w) for x in range(ends[0], ends[-1] + 1)])
    top = [w.split(" / ") for w in t.col("Top of the Fitted Surface")]
    best, fitted = (dict(name="Best tested", group="Optimum"),
                    dict(name="Top of the fitted surface", group="Optimum", hollow=True))
    figs["levels-optima"] = levels(names, [
        dict(title="Strike", tick=".2f", series=[{**ser(t.col("Best Strike Tested")), **best},
                                                 {**ser([a for a, _ in top]), **fitted}]),
        dict(title="Trigger", tick=".0%", series=[{**best, "values": tied}, {**ser([b for _, b in top]), **fitted}]),
        dict(title="Median score", axis="Score (SPY = 1)", tick=".2f", series=[
            {**ser(t.col("Median Score")), **best, **flat(1.0)},
            ser(t.col(t.head[-1]), "0.90× sold at 8%", group="Followed", hollow=True)])],
        "The Best Strike and Trigger, by Type of Window",
        "Several filled circles in the second panel = triggers that tie to two decimal places. " + SPY_LINE + IN_SAMPLE,
        colours=kinds)
    t = Table(v["fall_table"])
    trig = [ser(t.col(h), f"Sold at {h.rsplit(' ', 1)[1]}", group="Trigger", colour=c, **(flat(1.0) if i == 0 else {}))
            for i, (h, c) in enumerate(zip(t.head[2:], theme.BLUE_STEPS))]
    figs["levels-falls"] = levels(t.col("First Sale at 8%"), [
        dict(title="Number of one-year windows in which the 8% trigger first sold during this fall", axis="Windows",
             tick=".0f", px=90, series=[ser(t.col("Windows"), colour=theme.MUTED, bar=True)]),
        dict(title="Median score of those same windows, under each trigger", axis="Score (SPY = 1)", tick=".1f",
             # Side by side, as two triggers that sold on the same days have the same score.
             px=380, dodge=.16, series=trig)],
        "Three Triggers in the Windows around Each Fall",
        "A fall is named after the month in which the 8% trigger first sold in it. Darker = a deeper trigger. "
        + SPY_LINE + "0.90× strike. " + IN_SAMPLE, axis_title="Fall, by the Month of the First Sale at 8%")
    t = Table(v["saved_table"])
    # Circles for the crises, darker the more recent, and squares for all of them together.
    looks = [dict(colour=c) for c in theme.BLUE_STEPS] + [
        dict(colour=theme.INK, symbol="square"), dict(colour=theme.INK, symbol="square", hollow=True, dash="dot", off=True)]
    figs["levels-saved"] = levels(t.col("Strike"), [dict(
        title="Loss avoided at the low of SPY", axis="Points of Starting Value", tick=".0f",
        series=[ser(t.col(h), h, group="Median over", **k, **(flat(0.0) if i == 0 else {}))
                for i, (h, k) in enumerate(zip(t.head[1:], looks))])],
        "Loss Avoided at the Low of Each Crisis, by Strike", "Sold at 8%, with the same premium at every strike. "
        "Circles = one crisis, darker the more recent. Squares = all of them. " + IN_SAMPLE, lines=True, axis_title="Strike", panel_px=420)

    # ---- when to sell, and whether to step down ----
    t = Table(v["sell_table"])
    uses = [("into SPY", INTO_SPY, False), ("into Cash", INTO_CASH, True)]
    two = lambda h, **first: [ser(t.col(f"{h}, {u}"), f"Proceeds {u.lower().replace('spy', 'SPY')}",  # noqa: E731
                                  group="Use of proceeds", colour=c, hollow=o,
                                  **(first if i == 0 else {})) for i, (u, c, o) in enumerate(uses)]
    bad = flat(num(v["sell_spy_bad"]), v["sell_spy_bad"])
    figs["levels-sell"] = levels(t.col("Trigger"), [
        dict(title="One-year windows with a sale, and the separate falls they come from", axis="Windows", tick=".0f",
             px=120, right="Falls", series=[
                 ser(t.col("Windows with a Sale"), "Windows with a sale (left axis)", group="Sales", colour=theme.MUTED, bar=True),
                 ser(t.col("Separate Falls"), "Separate falls (right axis)", group="Sales", colour=theme.INK, right=True)]),
        dict(title="Median days without a put after a sale", axis="Trading Days", tick=".0f", px=120, series=[
            ser(t.col("Days Unhedged after a Sale"), "Either use (days without a put)", group="Use of proceeds",
                colour=INTO_SPY, hatch=True)]),
        dict(title="Median score", axis="Score (SPY = 1)", tick=".2f", series=two("Median Score", **flat(1.0))),
        dict(title="Median cost", axis="Points a Year", tick=".0f", down=True, series=two("Median Cost")),
        dict(title="Bad drawdown", axis="Drawdown", tick=".0%", down=True, series=two("Bad Drawdown", **bad))],
        "Every Trigger at the 0.90× Strike, by Use of the Proceeds",
        SPY_LINE + "Higher is better in the last three panels. The use of the proceeds does not affect the first two. " + IN_SAMPLE, lines=True, axis_title="Trigger", panel_px=210)
    t = Table(v["step_table"])
    rules = [("Sell All at 8%", NAMES["all at 8%, SPY"]), ("Step Down at 5%", NAMES["step down, SPY"]),
             ("Step Down at 8%", NAMES["step 8%, SPY"])]
    three = lambda h, **first: [ser(t.col(f"{h}, {k}"), n, group="Strategy", colour=RULE_COLOUR[n],  # noqa: E731
                                    **(first if i == 0 else {})) for i, (k, n) in enumerate(rules)]
    figs["levels-step"] = levels(t.col("Strike"), [
        dict(title="Median score", axis="Score (SPY = 1)", tick=".2f", series=three("Median Score", **flat(1.0))),
        dict(title="Median cost", axis="Points a Year", tick=".1f", down=True, series=three("Median Cost")),
        dict(title="Bad drawdown", axis="Drawdown", tick=".0%", down=True, series=three("Bad Drawdown", **bad))],
        "Selling Every Put against Stepping Down, by Strike", SPY_LINE + "Higher is better in every panel. " + IN_SAMPLE,
        lines=True, axis_title="Strike", panel_px=250)

    # ---- the chosen hedge ----
    t = Table(v["days_table"])
    names = t.col("Best Days Removed")
    figs["levels-days"] = levels(names, [dict(title="Final value relative to SPY", axis="Ahead of SPY", tick="+.0%",
                                              bar=True, series=[ser(t.col(t.head[1]), **flat(0.0))])],
                                 "The Long-Run Lead without Its Best Days", "0.90× sold at 8%, from 2006. " + IN_SAMPLE,
                                 colours=dict.fromkeys(names, INTO_SPY), axis_title="Best Days Removed", panel_px=300)
    t = Table(v["y26_table"])
    names = [f"{k} at {x}" for k, x in zip(t.col("Strike"), t.col("Trigger"))]
    line = lambda k: flat(num(v[k]), v[k])  # noqa: E731
    figs["levels-2026-triggers"] = levels(names, [
        dict(title="Return", tick=".0%", series=[ser(t.col("Return"), **line("latest_spy_ret"))]),
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True,
             series=[ser(t.col("Max Drawdown"), **line("latest_spy_dd"))]),
        dict(title="Score", axis="Score (SPY = 1)", tick=".1f", series=[ser(t.col("Score"), **flat(1.0))]),
        dict(title="Value of the puts at each sale", axis="Multiple of Cost", tick=".0f", series=[
            dict(name="", values=[sales(x) for x in t.col(t.head[-1])], **flat(1.0, name="Cost"))])],
        "The Hedge Started in January 2026, by Strike and Trigger", SPY_LINE + IN_SAMPLE,
        colours={n: theme.put_strike_colour(num(n)) for n in names}, axis_title="Strike and Trigger", panel_px=190)
    t = Table(v["reference_table"])
    names = t.col("Window")
    figs["levels-reference"] = levels(names, [
        dict(title="Return", tick=".0%", series=[ser(t.col("Return"), colour=HEDGE, **each(t.col("SPY Return")))]),
        dict(title="Maximum drawdown", axis="Maximum Drawdown", tick=".0%", down=True, series=[
            ser(t.col("Maximum Drawdown"), colour=HEDGE, **each(t.col("SPY Maximum Drawdown")))]),
        dict(title="Score", axis="Score (SPY = 1)", tick=".1f", series=[ser(t.col("Score"), colour=HEDGE, **flat(1.0))])],
        "A Budget of 5% of the Portfolio a Year, in the Six Named Windows",
        "Blue lines = SPY in that window. 0.90× sold at 8%. " + IN_SAMPLE)
    return figs


# ============================================================================
# APPENDIX D
# ============================================================================
def appendix_d(v):
    """``{stem: figure}`` from Appendix D's values."""
    base = "75% budget. In-sample. "
    figs = {"levels-basis": cost_basis_levels(v["basis_table"], "October 2007 to December 2010", closed=(GUILD,)),
            "levels-recovery": recovery_levels(v["recovery_table"], closed=(GUILD,)),
            "levels-basis-2022": cost_basis_levels(v["basis_table_2022"], "January 2022 to December 2026")}
    t = Table(v["rule_table"])
    of_spy = lambda s: with_spy(s, s["text"])  # noqa: E731
    figs["levels-rules"] = rule_figure(t.col("Rule"), [
        dict(title="Median cost in a year", axis="Points a Year", tick=".0f", down=True, series=[
            ser(t.col("Median Cost"), "All periods", group="Cost over"),
            ser(t.col("Median Cost with No Sale"), "Periods without an early sale", group="Cost over", hollow=True)]),
        dict(title="Drawdown", axis="Drawdown", tick=".0%", down=True, series=[
            of_spy(ser(t.col("2007 to 2009 Drawdown"), "2007 to 2009", group="Drawdown")),
            of_spy(ser(t.col("Bad Drawdown"), "Exceeded in one period in ten", group="Drawdown", hollow=True))]),
        dict(title="Return, 2006 to 2026", axis="Return", tick=".0%", series=[of_spy(ser(t.col("2006 to 2026 Return")))])],
        "Cost, Drawdown and Long-Run Return by Strategy", base + "Lines = SPY held alone. Higher is better in every panel.")
    t = Table(v["crisis_sales"])
    figs["levels-crisis-sales"] = rule_figure(t.col("Rule"), [
        dict(title="Early sales to 20 November", axis="Count", tick=".0f", series=[ser(t.col("Early Sales to 20 Nov"))]),
        dict(title="Daily volatility to 20 November", axis="Daily Volatility", tick=".1%", down=True,
             series=[ser(t.col("Daily Volatility to 20 Nov"))]),
        dict(title="Realised on the puts", axis="Points", tick="+.0f", series=[
            ser(t.col("Realised on Puts to 20 Nov"), "To 20 November", group="Realised", hollow=True),
            ser(t.col("Realised on Puts to 2 Jan"), "To 2 January", group="Realised")]),
        dict(title="Total to 2 January", axis="Points", tick="+.0f", series=[
            ser(t.col("Total on Puts to 2 Jan"), "Puts", group="Total to 2 January", hollow=True),
            ser(t.col("Portfolio to 2 Jan"), "Portfolio", group="Total to 2 January")])],
        "Selling Rules from September 2008 to January 2009", base + "Points of the October 2007 value.")
    t = Table(v["attribution_table"])
    heads = t.start("SPY Bought and Sold, to ")
    split = lambda i: [ser(t.col(heads[i]), "SPY bought and sold", group="Contribution from", hollow=True),  # noqa: E731
                       ser(t.col("Puts", i), "Puts", group="Contribution from")]
    end = [flat(num(v[k]) * 100, v[k]) for k in ("spy_crisis_ret", "spy_recovery_ret")]
    figs["levels-attribution"] = rule_figure(t.col("Rule"), [
        dict(title="Contributions to March 2009", axis="Points", tick="+.0f", series=split(0)),
        dict(title="Contributions to December 2010", axis="Points", tick="+.0f", series=split(1)),
        dict(title="Total return", axis="Points", tick="+.0f", series=[
            ser(t.col("Total Return", 0), "To March 2009", group="Total return", hollow=True, **end[0]),
            ser(t.col("Total Return", 1), "To December 2010", group="Total return", **end[1])])],
        "Where Each Return Came From, October 2007 to December 2010", base + "Points of starting value. The SPY held "
        "from the first day is part of the total only. Lines = SPY held alone.")
    t = Table(v["why_table"])
    figs["levels-premiums"] = rule_figure(t.col("Rule"), [
        dict(title="Early sales", axis="Count", tick=".0f", series=[ser(t.col("Early Sales"))]),
        dict(title="Median value at sale", axis="Multiple of Cost", tick=".1f", series=[ser(t.col(t.head[2]))]),
        dict(title="Share of the premium won back", axis="Share of Premium", tick=".0%",
             series=[ser(t.col(t.head[3]), **flat(1.0, "all of the premium", "Premium paid"))])],
        "What the Puts Returned by Strategy, 2006 to 2026", base)
    return figs
