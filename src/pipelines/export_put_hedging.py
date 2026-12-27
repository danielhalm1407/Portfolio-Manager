"""
EXPORT PUT HEDGING — copy the put-hedging research into its own public repository (13-09, 2026-12-26).

WHY THIS EXISTS
---------------
``danielhalm1407/equity-put-hedging`` holds this one project and nothing else from Portfolio-Manager.
The first copy was made by hand on 22 December 2026, and every later change would have had to be
repeated by hand too. This script is the copy, so it can be run again after each change here.

THE QUANT GUILD COMPARISON STAYS HERE (user). It is cut from the text, the figures, the code and the
tests on the way out. Every cut below names the exact words it expects, and stops if they have
changed. A final search then stops the export if any mention is left.

WHAT IT DOES NOT TOUCH
----------------------
The other repository keeps its own README, ``pyproject.toml``, package ``__init__`` files and
``config.py``, which are shorter than the ones here. Nothing is committed, pushed or deleted.

    python -m pipelines.export_put_hedging <path to a clone of equity-put-hedging>
"""

import re
import shutil
import sys
from pathlib import Path

from pipelines.site_paths import PROJECT_ROOT

SITE = "Hedging an equity portfolio with put options"

CODE = """
research/put_option_hedging/listed_put_prices_report.md
research/put_option_hedging/option_grid_scan.py
research/put_option_hedging/option_hedge_structures_probe.md
research/put_option_hedging/option_hedge_structures_probe.py
research/put_option_hedging/option_ladder_prices_probe.md
research/put_option_hedging/option_ladder_prices_probe.py
research/put_option_hedging/option_moneyness_optimisation.md
research/put_option_hedging/option_moneyness_optimisation.py
research/put_option_hedging/premium_funding_restatement.py
research/put_option_hedging/put_hedging_report.md
research/put_option_hedging/put_hedging_steps_report.md
research/put_option_hedging/put_hedging_v2_appendix.md
research/put_option_hedging/put_hedging_v2_report.md
research/put_option_hedging/self_financing_restatement.py
research/put_option_hedging/size_and_steps_comparison.py
src/pipelines/build_report.py
src/pipelines/listed_put_prices_report.py
src/pipelines/option_grid_extension.py
src/pipelines/option_grid_figures.py
src/pipelines/option_grid_sweep.py
src/pipelines/option_monetisation_batch.py
src/pipelines/option_probe_figures.py
src/pipelines/put_hedge_levels.py
src/pipelines/put_hedging_report.py
src/pipelines/put_hedging_steps_report.py
src/pipelines/put_hedging_v2_report.py
src/pipelines/site_paths.py
src/portutils/analysis/performance.py
src/portutils/analysis/put_price_check.py
src/portutils/analysis/returns.py
src/portutils/portfolio/book.py
src/portutils/portfolio/execution.py
src/portutils/portfolio/fills.py
src/portutils/portfolio/ledger.py
src/portutils/portfolio/narrow_ledger.py
src/portutils/portfolio/rules.py
src/portutils/portfolio/simulator.py
src/portutils/strategies/attribution.py
src/portutils/strategies/blotter.py
src/portutils/strategies/hedge_overlay.py
src/portutils/strategies/instruments/__init__.py
src/portutils/strategies/instruments/options.py
src/portutils/strategies/instruments/pricing.py
src/portutils/strategies/instruments/vol.py
src/portutils/strategies/rules/__init__.py
src/portutils/strategies/rules/options.py
src/portutils/strategies/schedule.py
src/portutils/strategies/scoring.py
src/portutils/strategies/surface.py
src/portutils/viz/legend_filters.py
src/portutils/viz/theme.py
tests/test_attribution.py
tests/test_book.py
tests/test_funded_policy.py
tests/test_hedge_overlay.py
tests/test_listed_put_prices_report.py
tests/test_narrow_ledger.py
tests/test_option_instruments.py
tests/test_option_monetisation.py
tests/test_option_rules.py
tests/test_premium_funding.py
tests/test_put_costs.py
tests/test_put_hedge_levels.py
tests/test_put_price_check.py
tests/test_put_price_split.py
tests/test_put_review.py
tests/test_put_steps.py
tests/test_put_steps_report.py
tests/test_put_surfaces.py
tests/test_put_surfaces.py
tests/test_put_windows.py
tests/test_scoring.py
tests/test_simulator.py
tests/test_strategy_blotter.py
tests/test_surface.py
""".split()

# Saved prices and results the pages are built from, so that a rebuild needs no account and no network.
# Each rule's daily decision history is left out: 37 MB that no page reads.
DATA = ("data/processed/iv_long_history.parquet", "data/processed/prices_long_history.parquet",
        "data/processed/listed_put_bars_20261207.parquet",
        "data/processed/prices_energy.parquet", "data/processed/prices_spy_kmlm.parquet",
        "data/processed/provenance_long_history.csv", "data/reference/events_2026_iran_war.csv",
        "data/raw/market/ibkr_XLE_adjusted_*.csv",
        "data/outputs/option_grid_funded/*.csv", "data/outputs/option_grid_funded/series/*",
        "data/outputs/option_grid_funded/blotter/*",
        "data/outputs/option_grid_funded/reference/portfolio_budget_[bs]*",
        "data/outputs/option_grid_extended_funded/*.csv", "data/outputs/option_grid_extended_funded/*.json",
        "data/outputs/put_hedge_v2/size_and_steps_13_07.csv")

# The main report is the front page there, and each address says what its page holds.
EVERYWHERE = (
    ("docs/put-hedging-v2-steps", "docs/step-down"), ('"docs" / "put-hedging-v2-steps"', '"docs" / "step-down"'),
    ("docs/put-hedging-v2-appendix", "docs/selling-rules-trades"), ("docs/put-hedging-v2", "docs/selling-rules"),
    ("docs/put-hedging/index.html", "docs/index.html"),
    ('"docs" / "put-hedging-v2-appendix"', '"docs" / "selling-rules-trades"'),
    ('"docs" / "put-hedging-v2"', '"docs" / "selling-rules"'),
    ('"docs" / "put-hedging" / "index.html"', '"docs" / "index.html"'),
    ("../put-hedging-v2/index.html", "../selling-rules/index.html"),
    ("../put-hedging/index.html", "../index.html"), ("(docs/put-hedging/)", "(docs/index.html)"),
    ("https://github.com/danielhalm1407/Portfolio-Manager", "https://github.com/danielhalm1407/equity-put-hedging"),
    ("— Portfolio Manager", f"— {SITE}"), ("Portfolio Manager — thematic-fundamental research engine.", f"{SITE}."),
    ("Portfolio Manager — testing", "Testing"), ('"Portfolio Manager. Put prices', '"Put prices'))

# What the 2022 section keeps once the comparison is gone: the same three rules over the same dates.
TEXT_2022 = """## In 2022, selling everything and buying SPY did better than stepping down

The hedges below begin on 3 January 2022, at the peak before a fall of {{spy_fall_2022}}, and are followed to {{last_day}}.

<!--FIGURE:levels-basis-2022-->

Selling everything at 8% and buying SPY returned {{all8_y2022_ret}}, against {{v1_y2022_ret}} for the cash rule, {{down_y2022_ret}} for the 5% step and {{spy_y2022_ret}} for SPY. It finished with {{all8_units22_end}} units at a cost basis of {{all8_basis22_end}}. The cash rule reached {{v1_basis22_end}} without adding a unit, as its gains stayed in cash and left less capital at risk.

From 2023, the puts cost the 5% step a net {{down_putcash_since_abs}} points of starting value, and earned the cash rule {{v1_putcash_since_abs}}.

"""


class Cut:
    """Remove from ``start`` up to, and not including, ``end``, and put ``new`` in its place."""

    def __init__(self, start, end, new=""):
        self.start, self.end, self.new = start, end, new

    def __call__(self, text, name):
        if text.count(self.start) != 1:
            raise ValueError(f"{name}: expected once, found {text.count(self.start)}: {self.start[:70]!r}")
        i = text.index(self.start)
        j = text.index(self.end, i + len(self.start))
        return text[:i] + self.new + text[j:]


def swap(old, new=""):
    return Cut(old, "", new)


D, D1 = "research/put_option_hedging/put_hedging_v2_report.md", "research/put_option_hedging/put_hedging_v2_appendix.md"
V2, LEVELS = "src/pipelines/put_hedging_v2_report.py", "src/pipelines/put_hedge_levels.py"
BLOT = "src/portutils/strategies/blotter.py"
EDITS = {
    D: [Cut(" The Quant Guild rule is explained [below]", "\n"),
        swap(" The Quant Guild rule can be added from the legend."),
        Cut("The Quant Guild rule never pays", "### Value and return attribution from the low"),
        Cut("## In 2022, a classroom version", "Under the 5% step the effective cost basis fell", TEXT_2022),
        Cut("Selling everything at 8% and buying SPY came closest", "### Value and return attribution from January 2022"),
        Cut("The first sale on 4 January realised a loss", "### Effective cost basis from January 2022",
            "Below, the cash rule, the 5% step and the 8% sale into SPY are compared. The lower panel shows how much of each "
            "return came from SPY and from the puts, with the shading used above.\n\n"),
        swap("The classroom rule at modelled prices, and the other selling rules, can be added from the legend.",
             "The other selling rules can be added from the legend."),
        swap("The lecture's start date favours any hedge", "The start date favours any hedge")],
    D1: [swap(" The two Quant Guild examples instead cover every initial unit of SPY."),
         Cut("Both Quant Guild examples", "### Blind roll, from January 2022"),
         Cut("### Quant Guild rule, from January 2022", None)],
    V2: [swap("from portutils.strategies.ratchet import ratchet_put\n"),
         Cut("# The lecture's rule, as taught", "# Shown when a path chart opens."),
         swap("# The Quant Guild chart's own dates: bought", "# Bought"),
         Cut("def guild(period", "def window_table("),
         swap("    # Classroom replicates have their own pricing conventions and no drawdown gate.\n"),
         Cut('    if "cash_held" in log:\n', '    if "detail" in log:'),
         swap("    # ---- cost basis, and the lecture's rule beside ours ----", "    # ---- cost basis ----"),
         swap(' | {GUILD: runs[(GUILD, "recovery")]}\n    v["basis_table"]', '\n    v["basis_table"]'),
         swap(' | {\n        g: runs[(g, "y2022")] for g in (GUILD, GUILD_PRICED)}'),
         swap('spot22 = runs[(GUILD, "y2022")]', 'spot22 = runs[("V1, cash", "y2022")]'),
         swap('names = {**{NAMES[r]: k for r, k in key.items()}, GUILD: "guild", GUILD_PRICED: "guildp"}',
              "names = {NAMES[r]: k for r, k in key.items()}"),
         Cut("    # The lecture's own total,", "    crisis_basis = cost_basis("),
         Cut("    for name, period, priced in ((GUILD", "    table = d.groupby("),
         swap("    # The lecture's rule sits beside ours on its own dates, and one click away in the crisis.\n"),
         swap("    colours |= GUILD_COLOUR\n"),
         swap(' | {GUILD: runs[(GUILD, "recovery")]}\n    since', "\n    since"),
         swap(' | {g: runs[(g, "y2022")] for g in (GUILD, GUILD_PRICED)}'),
         Cut("opened=start + [GUILD],\n        title=\"Effective", "\n", "opened=[NAMES[r] for r in OPEN],"),
         Cut("opened=start + [GUILD],\n        shaded", "\n", "opened=[NAMES[r] for r in OPEN],"),
         swap(" The Quant Guild rule stays on this page only.")],
    LEVELS: [swap('SPY_ONLY, GUILD = "SPY only", "Quant Guild rule"', 'SPY_ONLY = "SPY only"'),
             swap('**RULE_COLOUR,\n           **dict(zip((GUILD, f"{GUILD}, puts at modelled prices"), theme.QUANT_GUILD_COLOURS))}',
                  "**RULE_COLOUR}"),
             swap('"October 2007 to December 2010", closed=(GUILD,))', '"October 2007 to December 2010")'),
             swap('recovery_levels(v["recovery_table"], closed=(GUILD,))', 'recovery_levels(v["recovery_table"])')],
    "src/pipelines/option_grid_figures.py": [swap(", after the Quant Guild\n    chart in episode 116.", "")],
    "src/portutils/viz/theme.py": [swap('QUANT_GUILD_COLOURS = (CATEGORICAL[6], "#ec72ae")\n'),
                                    swap('"Quant Guild Iran', '"Iran')],
    BLOT: [swap(' With no cash it is the lecture\'s "effective basis": capital / units.', " With no cash it is capital / units."),
           swap(", *, guild_priced=None,\n                      gate=", ", *, gate="),
           swap("underlying, qty_digits=3 if guild_priced is not None else 2)", "underlying)"),
           Cut("    # The classroom swap has no expiry", "    reference = opened = flat = None"),
           Cut("        if guild:\n            if t.event ==", "        elif is_sale:"), swap("        elif is_sale:", "        if is_sale:"),
           Cut('        if guild and t.event == "STEP":\n', "        elif reference is not None and not guild:"),
           swap("elif reference is not None and not guild:", "if reference is not None:"),
           swap('"no expiry" if guild_priced is False else f"{expiry-bar} sessions left"', 'f"{expiry-bar} sessions left"'),
           Cut('        if guild and t.event == "STEP" and not guild_priced:', "        elif abs(t.units_traded) > 1e-9:"),
           swap("        elif abs(t.units_traded) > 1e-9:", "        if abs(t.units_traded) > 1e-9:"),
           Cut("        if guild:\n            # SPY bought at inception", "        reference = day if")],
    "src/pipelines/option_grid_sweep.py": [
        # The decision histories are not part of the copy.
        Cut('        hist = pd.read_csv(out_dir / "rule_history"', "        results[label] = "),
        swap('"blotter": blot, "history": hist,', '"blotter": blot,')],
    "src/pipelines/put_hedging_report.py": [
        swap('plotly_src="../assets/plotly.min.js"', 'plotly_src="assets/plotly.min.js"'),
        # That page is the front door, so it has no up-link.
        swap("        # This page IS the top of the research, so its up-link goes to the project's front door.\n",
             "        # This page is the site's front door, so it has no up-link.\n"),
        swap('hub_href="../index.html", hub_label="Portfolio Manager",', "hub_href=None,")],
    "tests/test_put_surfaces.py": [swap('    ("Quant Guild rule", "Quant Guild rule"),\n')],
    # The script needs a connection to IBKR and its notes cover a live account, so neither is copied.
    "research/put_option_hedging/listed_put_prices_report.md": [
        Cut("The listed prices were collected with", "\n", "The listed prices were collected from IBKR on 7 December 2026.")],
    "src/pipelines/build_report.py": [
        swap('GITHUB_BRANCH = "master"', 'GITHUB_BRANCH = "main"'),
        swap(f'        title = f"{{heading}} — {SITE}"',
             f'        site = "{SITE}"\n        title = heading if heading == site else f"{{heading}} — {{site}}"')],
    "tests/test_put_review.py": [Cut("def test_guild_explains", "\ndef ", "")],
    "tests/test_strategy_blotter.py": [
        swap("from portutils.strategies.ratchet import ratchet_put\n"),
        Cut("def test_ratchet_reproduces", "def test_cost_basis_figure_has_a_switch")],
}
# Nothing below may survive the cuts, in a text file or a built page.
FORBIDDEN = re.compile(r"guild|haqep|sgbEkAYAdwk|ratchet_put|classroom|\blecture", re.I)


def strip(name, text):
    """One file as the other repository should hold it."""
    for old, new in EVERYWHERE:
        text = text.replace(old, new)
    for edit in EDITS.get(name, []):
        if isinstance(edit, Cut) and edit.end is None:
            text = text[:text.index(edit.start)].rstrip() + "\n"
        else:
            text = edit(text, name)
    return text


def leftovers(target):
    """Every line in the target's own text files that still mentions the comparison."""
    found = []
    for path in sorted(p for d in ("src", "research", "tests", "docs", "data") for p in (target / d).rglob("*")):
        if path.suffix in (".py", ".md", ".html", ".csv", ".json") and path.is_file():
            hit = FORBIDDEN.search(path.read_text(encoding="utf-8", errors="ignore"))
            if hit:
                found.append(f"{path.relative_to(target)}: {hit.group(0)}")
    return found


def main(target):
    target = Path(target).resolve()
    if not (target / ".git").exists() or target == PROJECT_ROOT:
        raise SystemExit(f"{target} is not a clone of the other repository")
    for name in CODE:
        text = strip(name, (PROJECT_ROOT / name).read_text(encoding="utf-8"))
        if name.endswith(".py"):
            # A cut that took too much fails here and not in a build.
            compile(text, name, "exec")
        out = target / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
    for pattern in DATA:
        files = [p for p in PROJECT_ROOT.glob(pattern) if p.is_file()]
        if not files:
            raise FileNotFoundError(pattern)
        for path in files:
            out = target / path.relative_to(PROJECT_ROOT)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out)
    found = leftovers(target)
    print(f"copied {len(CODE)} text files to {target}")
    if found:
        raise SystemExit("still mentions the comparison:\n" + "\n".join(found))


if __name__ == "__main__":
    main(sys.argv[1])
