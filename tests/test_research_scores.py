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
