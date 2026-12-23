"""Checks on model score proposals (portutils.research.proposals, PAUL plan 17-05)."""

from portutils.research.passages import Passage
from portutils.research.proposals import check_proposal, peer_scores
from portutils.research.scores import ScoreRow

DOC = {"doc_id": "d", "doc_date": "2026-12-08", "doc_title": "t", "source_label": "s"}
PASSAGES = [
    Passage("d#p000", "d", 0, "Speaker 1", "Welcome back to the show, today we talk equities."),
    Passage("d#p001", "d", 1, "Speaker 2", "I think the multiples on some of those semis are very, very reasonable here."),
]
SUBS = {"semis": "ai_enablers"}


def _prop(**kw):
    base = dict(commentator="Rick Rieder", house="BlackRock", sub_theme_id="semis", score=35, horizon="3-12m",
                confidence="high", summary="Semis valuations reasonable.", best_passage_id="d#p001",
                quotes=[{"passage_id": "d#p001", "text": "the multiples on some of those semis are very, very reasonable"}])
    base.update(kw)
    return base


def _approved(score=60):
    return ScoreRow(commentator="Rick Rieder", house="BlackRock", doc_id="d", doc_date="2026-12-08", doc_title="t",
                    source_label="s", theme_id="ai_enablers", sub_theme_id="semis", score=score, horizon="3-12m",
                    confidence="high", summary="x", status="accepted", created="2026-12-14T00:00:00+00:00")


def test_real_quote_becomes_offsets_and_a_proposed_row():
    c = check_proposal(_prop(), doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={})
    assert c.row is not None and c.row.status == "proposed" and c.row.author == "model"
    i, j = c.row.quote_spans["d#p001"]
    assert PASSAGES[1].text[i:j].lower().startswith("the multiples")


def test_invented_quote_is_rejected_and_miscited_quote_is_corrected():
    bad = check_proposal(_prop(quotes=[{"passage_id": "d#p001", "text": "semis will triple next year for sure"}]),
                         doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={})
    assert bad.row is None and "no quote" in bad.reasons[0]
    moved = check_proposal(_prop(quotes=[{"passage_id": "d#p000", "text": "very, very reasonable here"}]),
                           doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={})
    assert moved.row is not None and list(moved.row.quote_spans) == ["d#p001"] and "re-cited" in moved.notes[0]


def test_malformed_and_unknown_question_rejected():
    assert check_proposal(_prop(score=150), doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={}).row is None
    assert check_proposal(_prop(sub_theme_id="nope"), doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={}).row is None
    assert check_proposal(_prop(horizon="soon"), doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={}).row is None


def test_approved_answer_is_never_superseded():
    prior = _approved()
    c = check_proposal(_prop(), doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={prior.cell_key: prior})
    assert c.row is None and c.differs_from_approved is prior


def test_user_regenerate_may_supersede_an_approved_answer():
    # Plan 17-10: only a regenerate the user started passes replace_approved; the new row is
    # still `proposed`, and the report notes what it replaces.
    prior = _approved()
    c = check_proposal(_prop(), doc=DOC, passages=PASSAGES, sub_theme_ids=SUBS, current={prior.cell_key: prior},
                       replace_approved=True)
    assert c.row is not None and c.row.status == "proposed"
    assert any("replaces your approved" in n for n in c.notes)


def test_peer_scores_exclude_this_call_and_carry_no_quotes():
    other = _approved()
    other.doc_id, other.doc_date = "e", "2026-12-01"
    same = _approved()
    peers = peer_scores({other.cell_key: other, same.cell_key: same}, "d", SUBS)
    assert len(peers["semis"]) == 1 and peers["semis"][0]["date"] == "2026-12-01"
    assert "quote_spans" not in peers["semis"][0] and "passage_ids" not in peers["semis"][0]
