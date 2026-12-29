"""Build the context pack each call-scorer reads (PAUL plan 17-05, skill score-commentary).

    python src/pipelines/scoring_context.py --list                       # unscored calls, newest first
    python src/pipelines/scoring_context.py --batch B --doc DOC [--doc DOC ...]
    python src/pipelines/scoring_context.py --batch B --unscored 3       # the 3 newest unscored calls

WHAT A PACK HOLDS
-----------------
One Markdown file per call, written to data/processed/commentary/packs/<batch>/<slug>.md:
  1. the call: id, date, title, source, and its show notes (who is on it)
  2. the questions: every sub-theme id and name, with the sign convention
  3. PEER END SCORES per question from other calls (portutils.research.proposals.peer_scores):
     name, date, score, confidence; never their quotes or transcripts
  4. the transcript as numbered passages: "[d#p012] Speaker 2: ..." so quotes can cite ids
A scorer reads the rubric and its pack, nothing else, so every call is scored from the same kind
of evidence and no call's wording leaks into another's score.

Packs contain transcript text, so they live under the gitignored data/processed/commentary/.
Deterministic: the same ledger and transcript give the same pack.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))

import console_data as data                                     # noqa: E402
from portutils.research.proposals import peer_scores            # noqa: E402
from portutils.research.scores import latest_scores             # noqa: E402
from portutils.utils import config                              # noqa: E402

PACKS = ROOT / "data" / "processed" / "commentary" / "packs"


def slug(doc_id: str) -> str:
    """A file name for a call: its id with folders joined by '__'."""
    return doc_id.replace("/", "__")


def unscored_calls() -> list[dict]:
    # Calls with a transcript on disk and passages built, but no ledger row yet; newest first.
    # A call scored before with no view found has no row either, and is not offered again.
    scored = {r.doc_id for r in data.load_theme_scores()} | data.no_view_documents()
    return [d for d in data.list_documents()
            if d["doc_id"] not in scored and data.load_passages(d["doc_id"])]


def build_pack(doc_id: str, scope: str = "") -> str:
    # ============================================================================
    # ONE CALL'S PACK as Markdown. Order matters: the call and its guests first (so
    # the scorer knows who is speaking), then the questions, then peers, then the
    # transcript last, where the bulk is.
    # scope: an optional "Scope of this run" section (portutils.research.jobs.scope_note)
    # for a targeted re-score started from the console (plan 17-10). It goes right after
    # the questions, so the scorer reads the restriction before the peers and transcript.
    # Empty for a normal pack, which is then byte-for-byte what it was before.
    # ============================================================================
    meta = data.call_meta(doc_id)
    doc = data.load_document(doc_id) or {}
    themes = config.RESEARCH_THEMES
    subs = {s["id"]: t["id"] for t in themes for s in t["sub_themes"]}
    peers = peer_scores(latest_scores(data.load_theme_scores()), doc_id, subs)

    lines = [f"# Context pack: {meta['doc_title']}", "",
             f"- doc_id: `{doc_id}`", f"- date: {meta['doc_date']}", f"- source: {meta['source_label']}", ""]
    if doc.get("show_notes"):
        lines += ["## Show notes", "", doc["show_notes"].strip(), ""]
    lines += ["## Questions (sub_theme_id: name)", "",
              "Positive = favourable to holding the exposure. US dollar: positive = dollar strength. "
              "Duration rows: positive = yields falling.", ""]
    for t in themes:
        lines.append(f"- **{t['name']}**: " + "; ".join(f"`{s['id']}` {s['name']}" for s in t["sub_themes"]))
    if scope:
        lines += ["", scope.rstrip()]
    lines += ["", "## Peer end scores on each question (other calls; context only, see the rubric)", ""]
    # Every score, without the sentence of reasoning beside it (2026-12-25): those sentences were most
    # of a pack, and no scorer in the December run said a peer had moved its score.
    for sid in subs:
        if sid in peers:
            lines.append(f"- `{sid}`: " + " | ".join(
                f"{p['commentator']} ({p['house']}, {p['date']}) {p['score']:+d} [{p['confidence']}]"
                for p in peers[sid]))
    lines += ["", "## Transcript (cite quotes by passage id)", ""]
    for p in data.load_passages(doc_id):
        lines.append(f"[{p['passage_id'].split('#')[1]}] {p.get('speaker') or 'Unlabelled'}: {p['text']}")
        lines.append("")
    return "\n".join(lines)


def build_question_pack(sub_id: str, batch_rows: list) -> str:
    # ============================================================================
    # ONE QUESTION'S PACK for the question-synthesist: every current answer on it
    # (the ledger's latest rows plus this batch's not-yet-applied proposals, which
    # win for their own cells) and the statistics computed by CODE, so the agent
    # reads the distribution rather than estimating it.
    # ============================================================================
    import statistics as st
    from portutils.research.imputation import anchors
    cells = latest_scores(data.load_theme_scores())
    for r in batch_rows:
        cells[r.cell_key] = r
    rows = sorted((r for r in cells.values() if r.sub_theme_id == sub_id), key=lambda r: r.doc_date)
    rows = data.with_implied_returns(rows)
    name = next((s["name"] for t in config.RESEARCH_THEMES for s in t["sub_themes"] if s["id"] == sub_id), sub_id)
    scores = [r.score for r in rows]
    batch_keys = {r.cell_key for r in batch_rows}
    lines = [f"# Question pack: {name} (`{sub_id}`)", "",
             "## Computed by code", "",
             f"- n = {len(scores)}, median = {st.median(scores):+.0f}, spread (sd) = {st.stdev(scores) if len(scores) > 1 else 0:.0f}",
             f"- bull (>= +20) {sum(v >= 20 for v in scores)}, neutral {sum(-20 < v < 20 for v in scores)}, bear (<= -20) {sum(v <= -20 for v in scores)}"]
    # CONSENSUS MOVE, computed here so every synthesis reads it the same way: the median
    # with this batch's answers against the median without them, by batch not by date (a
    # backfilled call can be older than answers already in the ledger). Moves of under
    # 10 points read as "no".
    before = [r.score for r in rows if r.cell_key not in batch_keys]
    if not before:
        moved = "new"
    else:
        d = st.median(scores) - st.median(before)
        moved = "up" if d >= 10 else "down" if d <= -10 else "no"
    lines.append(f"- consensus_moved = {moved} (median without this batch: "
                 f"{st.median(before):+.0f})" if before else "- consensus_moved = new (no earlier answers)")
    a = anchors(rows)
    if a:
        lines.append(f"- implied-return anchors: bear {a['bear']:.1f}%, base {a['base']:.1f}%, bull {a['bull']:.1f}%")
    lines += ["", "## Answers (oldest first; NEW = scored in this batch)", ""]
    for r in rows:
        o = {k: v for k, v in (r.outcome or {}).items() if k != "implied"}
        lines.append(f"- {'NEW ' if r.cell_key in batch_keys else ''}`{r.cell_key}` · {r.commentator} ({r.house}) · {r.doc_date} · "
                     f"{r.score:+d} · {r.status} · {r.confidence} · {r.horizon} · {r.summary}" + (f" · stated {o}" if o else ""))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--batch", help="batch name: packs go to packs/<batch>/")
    ap.add_argument("--doc", action="append", default=[])
    ap.add_argument("--unscored", type=int, default=0, help="take the N newest unscored calls")
    ap.add_argument("--questions", action="store_true",
                    help="after scoring: one question pack per question the batch's checked proposals touch")
    args = ap.parse_args()
    if args.questions:
        # The batch's proposals that passed the code checks (apply_proposals.check_batch) decide
        # which questions changed; their packs go to packs/<batch>/questions/.
        from apply_proposals import check_batch
        rows = [c.row for c in check_batch(args.batch)[0] if c.row]
        out = PACKS / args.batch / "questions"
        out.mkdir(parents=True, exist_ok=True)
        for sub_id in sorted({r.sub_theme_id for r in rows}):
            (out / f"{sub_id}.md").write_text(build_question_pack(sub_id, rows), encoding="utf-8")
            print(f"question pack {out / (sub_id + '.md')}")
        return
    if args.list:
        for d in unscored_calls():
            print(f"{str(d.get('market_date') or d.get('published'))[:10]}  {d['doc_id']}")
        return
    docs = list(args.doc) + [d["doc_id"] for d in unscored_calls()[:args.unscored]]
    if not args.batch or not docs:
        ap.error("give --batch and at least one --doc or --unscored N")
    out = PACKS / args.batch
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for doc_id in docs:
        path = out / f"{slug(doc_id)}.md"
        path.write_text(build_pack(doc_id), encoding="utf-8")
        manifest.append({"doc_id": doc_id, "pack": str(path)})
        print(f"pack {path} ({len(data.load_passages(doc_id))} passages)")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
