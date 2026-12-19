"""Checking model score proposals before they reach the ledger (PAUL plan 17-05).

Pure: proposal dicts, passages and ledger rows in; ScoreRows and reasons out. The pipeline
src/pipelines/apply_proposals.py reads the files and appends; this module decides.

WHY EVERY CHECK IS IN CODE
--------------------------
A scorer is a model reading a transcript. It can mistype a question id, paraphrase a quote, or
score a cell the user has already settled. None of that may reach the ledger silently, so each
proposal is checked here and either becomes a `proposed` ScoreRow or is reported with its reason.
The format is .claude/skills/score-commentary/proposal.schema.json; the checks below are that
schema's rules written out, so the pipeline needs no schema library.

QUOTES
------
A quote must be found, word for word (case and curly quotes aside), in the passage it cites. If
it is not there but sits in another passage of the same call, the citation is corrected and
noted. If it is nowhere in the call, it is dropped. An answer left with no verified quote is
rejected: evidence must be the speaker's words, never the model's.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from portutils.research.passages import Passage, find_quote, normalise
from portutils.research.scores import ScoreRow, is_approved

HORIZONS = {"<=3m", "3-12m", "1-3y", "structural"}
CONFIDENCES = {"low", "medium", "high"}
_REQUIRED = ("commentator", "house", "sub_theme_id", "score", "horizon", "confidence", "summary",
             "quotes", "best_passage_id")


@dataclass
class Checked:
    """The result for one proposal: a row to append, or the reasons it was not."""
    proposal: dict
    row: ScoreRow | None = None
    reasons: list[str] = field(default_factory=list)      # why it was rejected (row is None)
    notes: list[str] = field(default_factory=list)        # corrections made on the way (row kept)
    differs_from_approved: ScoreRow | None = None         # the approved row this would have replaced


def _verify_quote(passages: list[Passage], by_id: dict[str, Passage], pid: str, text: str):
    # ============================================================================
    # ONE QUOTE -> (passage_id, start, end, note) or None.
    # First look in the passage the scorer cited; then anywhere in the call (a
    # mis-cited quote is corrected, not lost). Whitespace is collapsed first, since
    # passage text is stored whitespace-collapsed and offsets index that text.
    # ============================================================================
    q = " ".join((text or "").split()).strip(" \"'“”‘’")
    if len(q) < 8:
        return None
    cited = by_id.get(pid)
    if cited is not None:
        i = normalise(cited.text).find(normalise(q))
        if i >= 0:
            return cited.passage_id, i, i + len(q), ""
    hit = find_quote(passages, q)
    if hit is None:
        return None
    p, i, j = hit
    return p.passage_id, i, j, f"quote re-cited from {pid} to {p.passage_id}"


def check_proposal(prop: dict, *, doc: dict, passages: list[Passage], sub_theme_ids: dict[str, str],
                   current: dict[str, ScoreRow], now: str | None = None,
                   replace_approved: bool = False) -> Checked:
    # ============================================================================
    # ONE PROPOSAL -> Checked.
    #   doc            {doc_id, doc_date, doc_title, source_label} for the call
    #   passages       the call's passages (the only text a quote may come from)
    #   sub_theme_ids  sub_theme_id -> theme_id, from config/research_themes.yaml
    #   current        latest ledger row per cell key (supersession applied)
    # Gates, in order: required fields and value ranges; a known question; at least
    # one verified quote; and never replacing a row the user approved (that is
    # reported as a difference instead, AC-2).
    # ============================================================================
    out = Checked(proposal=prop)
    # Gate 1: the schema's required fields and enumerations.
    missing = [k for k in _REQUIRED if prop.get(k) in (None, "", [])]
    if missing:
        out.reasons.append(f"missing {', '.join(missing)}")
        return out
    score = prop["score"]
    if not isinstance(score, int) or not -100 <= score <= 100:
        out.reasons.append(f"score {score!r} not an integer in -100..100")
    if prop["horizon"] not in HORIZONS:
        out.reasons.append(f"horizon {prop['horizon']!r} not one of {sorted(HORIZONS)}")
    if prop["confidence"] not in CONFIDENCES:
        out.reasons.append(f"confidence {prop['confidence']!r} not one of {sorted(CONFIDENCES)}")
    # Gate 2: the question must exist in the taxonomy; an invented id would make an orphan row.
    theme_id = sub_theme_ids.get(prop["sub_theme_id"])
    if theme_id is None:
        out.reasons.append(f"unknown question {prop['sub_theme_id']!r}")
    if out.reasons:
        return out

    # Gate 3: quotes. Each verified quote becomes a passage id plus character offsets.
    by_id = {p.passage_id: p for p in passages}
    spans: dict[str, list[int]] = {}
    for q in prop["quotes"][:3]:
        hit = _verify_quote(passages, by_id, q.get("passage_id", ""), q.get("text", ""))
        if hit is None:
            out.notes.append(f"dropped a quote not found in the call: {q.get('text', '')[:60]!r}")
            continue
        pid, i, j, note = hit
        spans.setdefault(pid, [i, j])
        if note:
            out.notes.append(note)
    if not spans:
        out.reasons.append("no quote could be found in the call")
        return out
    best = prop["best_passage_id"] if prop["best_passage_id"] in spans else next(iter(spans))

    outcome = {k: v for k, v in (prop.get("outcome") or {}).items() if v not in (None, "")}
    if outcome and not any(k in outcome for k in ("low", "mid", "high")):
        outcome = {}
    row = ScoreRow(
        commentator=prop["commentator"].strip(), house=prop["house"].strip(),
        doc_id=doc["doc_id"], doc_date=doc["doc_date"], doc_title=doc["doc_title"],
        source_label=doc["source_label"], theme_id=theme_id, sub_theme_id=prop["sub_theme_id"],
        score=score, horizon=prop["horizon"], confidence=prop["confidence"],
        summary=" ".join(prop["summary"].split()), passage_ids=list(spans), best_passage_id=best,
        quote_spans=spans, outcome=outcome, status="proposed", flagged=False, author="model",
        created=now or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    # Gate 4: an answer the user approved is never superseded by a model proposal.
    # The one exception (plan 17-10): a regenerate the USER started on this answer's scope
    # (replace_approved=True). The new row is still only `proposed`; the approved row stays in the
    # append-only history, and the difference is noted so the report shows what moved.
    prior = current.get(row.cell_key)
    if prior is not None and is_approved(prior) and replace_approved:
        out.notes.append(f"replaces your approved {prior.score:+d} (you asked for this re-score)")
    elif prior is not None and is_approved(prior):
        out.differs_from_approved = prior
        out.reasons.append(f"you approved {prior.score:+d} for this answer; the proposal is {score:+d}")
        return out
    out.row = row
    return out


def peer_scores(current: dict[str, ScoreRow], doc_id: str, sub_theme_ids, cap: int = 12) -> dict[str, list[dict]]:
    # ============================================================================
    # PEER CONTEXT for one call's scorer: per question, the END SCORES other
    # commentators gave in OTHER calls (latest row per cell), newest first, capped.
    # Name, date, score, confidence and the one-line summary only: no quotes and no
    # transcript text, so a scorer can place relative statements without being
    # steered by anyone else's wording (rubric, "Other commentators' scores").
    # ============================================================================
    out: dict[str, list[dict]] = {}
    for r in current.values():
        if r.doc_id == doc_id or r.sub_theme_id not in sub_theme_ids:
            continue
        out.setdefault(r.sub_theme_id, []).append(
            {"commentator": r.commentator, "house": r.house, "date": r.doc_date, "score": r.score,
             "confidence": r.confidence, "status": r.status, "summary": r.summary})
    return {k: sorted(v, key=lambda d: d["date"], reverse=True)[:cap] for k, v in out.items()}
