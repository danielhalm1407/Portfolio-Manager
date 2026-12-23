"""Tests for the research layer: passage splitting, quote location, the score ledger and colours.

Pure functions only (portutils.research), so these run offline with no transcripts on disk.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from portutils.research.passages import find_quote, split_passages  # noqa: E402
from portutils.research.scores import ScoreRow, latest_scores, score_colour, theme_rollup  # noqa: E402

DOC = """---
title: "x"
---

## Show notes

Ignored.

## Transcript

Mike Wilson: Welcome. Today we discuss why the lows are in and why I would buy any dip after the Fed, because positioning is washed out and valuations have reset meaningfully.

Mike Wilson: The fat pitch is here.

Michael Gapen: Thanks, Mike. We expect hikes at the next three consecutive meetings, in January, March and April, with more conviction on the first two than on the third one.
"""


def _row(**kw):
    base = dict(commentator="Mike Wilson", house="Morgan Stanley", doc_id="d", doc_date="2026-12-07",
                doc_title="t", source_label="s", theme_id="ai_enablers", sub_theme_id="semis",
                score=60, horizon="3-12m", confidence="high", summary="x",
                created="2026-12-14T12:00:00+00:00")
    base.update(kw)
    return ScoreRow(**base)


def test_split_ignores_show_notes_and_keeps_speakers_apart():
    ps = split_passages(DOC, "d")
    assert all("Ignored" not in p.text for p in ps)
    # A speaker change always starts a new passage; short same-speaker turns are merged.
    assert [p.speaker for p in ps] == ["Mike Wilson", "Michael Gapen"]
    assert "fat pitch" in ps[0].text
    assert ps[1].passage_id == "d#p001"


def test_split_is_deterministic():
    assert [p.text for p in split_passages(DOC, "d")] == [p.text for p in split_passages(DOC, "d")]


def test_find_quote_offsets_and_curly_quotes():
    ps = split_passages(DOC.replace("I would", "I’d"), "d")
    hit = find_quote(ps, "why I'd buy any dip")
    assert hit is not None
    p, s, e = hit
    assert p.text[s:e] == "why I’d buy any dip"
    assert find_quote(ps, "a sentence nobody said") is None


def test_latest_row_wins_and_rejection_removes_cell():
    old = _row(score=40, created="2026-12-14T10:00:00+00:00")
    new = _row(score=60, created="2026-12-14T11:00:00+00:00")
    assert latest_scores([new, old])[new.cell_key].score == 60
    gone = _row(status="rejected", created="2026-12-14T12:00:00+00:00")
    assert latest_scores([old, new, gone]) == {}


def test_rollup_skips_unscored_subthemes():
    a = _row(sub_theme_id="semis", score=60)
    b = _row(sub_theme_id="nvidia", score=-20)
    cells = latest_scores([a, b])
    assert theme_rollup(cells, a.column_key, ["semis", "nvidia", "memory"]) == 20
    assert theme_rollup(cells, a.column_key, ["memory"]) is None


def test_colour_ramp_ends_and_middle():
    assert score_colour(0)[0] == "#ffffff"
    assert score_colour(-100)[0] == "#7f1d1d"
    assert score_colour(100)[0] == "#14532d"
    # Dark ends get white text; the pale middle gets dark text.
    assert score_colour(-100)[1] == "#ffffff" and score_colour(10)[1] != "#ffffff"


# ---- calls tracker helpers (portutils.research.calls) ----
from portutils.research.calls import parse_guests, same_person, speaker_names  # noqa: E402

NOTES = """The latest in finance.

Featuring:

1) Ted Mortonson, Managing Director: Technology at Baird, on the latest Nvidia news

Rick Rieder, Senior Managing Director & Chief Investment Officer: Global Fixed Income at BlackRock

See omnystudio.com/listener for privacy information.
"""


def test_parse_guests_numbered_and_plain_lines():
    g = parse_guests(NOTES)
    assert [x["name"] for x in g] == ["Ted Mortonson", "Rick Rieder"]
    assert g[0]["company"] == "Baird" and g[0]["role"] == "Managing Director: Technology"
    assert g[1]["company"] == "BlackRock"


def test_speaker_names_majority_vote_and_surname_match():
    a = _row(commentator="Rick Rieder", passage_ids=["d#p001", "d#p002"])
    b = _row(commentator="Gary Cohn", sub_theme_id="nvidia", passage_ids=["d#p002"])
    labels = {"d#p001": "Speaker 3", "d#p002": "Speaker 3"}
    assert speaker_names([a, b], labels) == {"Speaker 3": "Rick Rieder"}
    assert same_person("Bob Hormats", "Robert Hormats")


# ---- imputed returns (portutils.research.imputation) ----
from portutils.research.imputation import anchors, impute, kde, quantile_to_return, score_to_quantile  # noqa: E402


def test_score_maps_quantile_wise_onto_anchors():
    a = {"bear": -10.0, "base": 6.0, "bull": 20.0}
    for score, q in ((-100, 0.10), (0, 0.5), (100, 0.90)):
        assert abs(score_to_quantile(score) - q) < 1e-12
    assert abs(quantile_to_return(0.10, a) - a["bear"]) < 1e-9
    assert abs(quantile_to_return(0.50, a) - a["base"]) < 1e-9
    assert abs(quantile_to_return(0.90, a) - a["bull"]) < 1e-9
    # Quantile-wise, not linear: +50 lands less than half-way from base to bull.
    r50 = quantile_to_return(score_to_quantile(50), a)
    assert a["base"] < r50 < a["base"] + (a["bull"] - a["base"]) / 2


def test_anchors_and_stated_numbers_win():
    a_row = _row(score=35, outcome={"low": 10, "mid": 12.5, "high": 15, "unit": "% equity return"})
    b_row = _row(score=90, confidence="high", commentator="X")
    level = _row(score=50, commentator="Y", outcome={"mid": 10000, "unit": "KOSPI level"})
    a = anchors([a_row, b_row, level])
    assert a == {"bear": 10, "base": 12.5, "bull": 15, "n": 3}       # the level is not a return
    assert impute(a_row, a)[3] == "stated"
    lo, mid, hi, how = impute(b_row, a)
    assert how == "imputed" and lo < mid < hi and 12.5 < mid < 15
    assert anchors([b_row]) is None                                    # nothing stated, no anchors


def test_kde_integrates_to_count():
    grid = [x / 10 for x in range(-500, 501)]
    dens = kde([0, 1, 2], grid)
    area = sum(dens) * 0.1
    assert abs(area - 3) < 0.05


# ---- Offline playground export (PAUL plan 17-04) ----

def test_playground_render_escapes_script_end_and_fills_marker():
    # The payload sits inside a <script> block; a transcript containing "</script>" must not
    # be able to close it early, and the template's marker must be replaced exactly once.
    import importlib.util, pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("exp", root / "src/pipelines/export_perspectives_html.py")
    exp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exp)
    html = exp.render({"rows": [], "docs": {"d": {"passages": [{"text": "x </script> y"}]}}})
    assert "/*__PAYLOAD__*/" not in html
    assert "x </script> y" not in html and "x <\\/script> y" in html


# ---- Level targets -> implied returns (portutils.research.targets) ----

def test_target_return_from_call_level_and_from_now():
    # User's example: target 1,200 said at 1,000 is +20%; with the index now at 800 it is +50%.
    from portutils.research.targets import convert
    imp = convert({"mid": 1200, "unit": "index level, 12m"}, {"ticker": "X", "name": "X"},
                  ("2026-12-01", 1000.0), ("2026-12-14", 800.0), "2026-12-01")
    assert abs(imp["at_call"]["mid"] - 20) < 1e-9 and abs(imp["now"]["mid"] - 50) < 1e-9
    assert imp["years"] == 1.0 and abs(imp["now_pa"]["mid"] - 50) < 1e-9


def test_parse_years_ranges_months_and_named_years():
    from portutils.research.targets import parse_years
    assert parse_years("KOSPI level (floor), 3-5 years", "2026-12-11") == 4.0
    assert parse_years("% 12m return", "2026-12-01") == 1.0
    assert 1.0 < parse_years("$/bbl, 2027", "2026-12-04") < 1.1
    assert parse_years("% yield", "2026-12-04") is None


def test_enrich_uses_last_close_on_or_before_call_and_feeds_anchors():
    from portutils.research.imputation import anchors, impute
    from portutils.research.targets import enrich
    refs = [{"match": "KOSPI", "ticker": "^KS11", "name": "KOSPI"}]
    levels = {"^KS11": [("2026-12-10", 5000.0), ("2026-12-11", 5064.0), ("2026-12-14", 4000.0)]}
    k = _row(score=60, outcome={"mid": 10000, "unit": "KOSPI level (floor), 3-5 years"}, doc_date="2026-12-12")
    r = _row(score=20, outcome={"low": 10, "high": 15, "unit": "% equity return, 2027"}, commentator="B")
    out = enrich([k, r], refs, levels)
    imp = out[0].outcome["implied"]
    assert imp["level_then"] == 5064.0 and imp["level_now"] == 4000.0   # Friday's close for a Saturday call
    assert "implied" not in (k.outcome or {})                            # the ledger row is untouched
    a = anchors(out)
    assert a is not None and a["bull"] == imp["now_pa"]["mid"]         # 4y per-year return from 4,000
    assert impute(out[0], a)[3] == "target"
