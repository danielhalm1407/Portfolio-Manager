"""Check scorer output and append it to the ledger as `proposed` (PAUL plan 17-05).

    python src/pipelines/apply_proposals.py --batch B            # dry run: report only
    python src/pipelines/apply_proposals.py --batch B --apply    # append the rows that pass

Reads every data/processed/commentary/proposals/<batch>/*.json (one per call, the format in
.claude/skills/score-commentary/proposal.schema.json), runs each proposal through
portutils.research.proposals.check_proposal, and writes report.md beside them:
  - rows that would be appended (score, question, verified quotes, any corrections)
  - rejections with their reasons (bad format, unknown question, no verifiable quote)
  - "differs from your approved score": cells you approved where the model would score otherwise
Only --apply touches the ledger, and only with rows that passed. Nothing is ever overwritten:
rows are appended, and an approved answer is never superseded by a proposal, except with
--replace-approved, which only a user-started regenerate passes (plan 17-10).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))

import console_data as data                                         # noqa: E402
from portutils.research.passages import Passage                     # noqa: E402
from portutils.research.proposals import check_proposal             # noqa: E402
from portutils.research.scores import latest_scores                 # noqa: E402
from portutils.utils import config                                  # noqa: E402

PROPOSALS = ROOT / "data" / "processed" / "commentary" / "proposals"


def check_batch(batch: str, replace_approved: bool = False, model: str = ""):
    # ============================================================================
    # EVERY PROPOSAL IN A BATCH -> (checked results, report lines). One timestamp
    # for the whole batch, so its rows sort together in the ledger's history.
    # replace_approved: only for a regenerate the user started (plan 17-10); lets a
    # proposal supersede an approved answer in that scope (check_proposal, gate 4).
    # model: the Claude model id that scored the batch, recorded on each row.
    # ============================================================================
    subs = {s["id"]: t["id"] for t in config.RESEARCH_THEMES for s in t["sub_themes"]}
    current = latest_scores(data.load_theme_scores())
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results, report = [], [f"# Proposals report: batch {batch}", ""]
    for f in sorted((PROPOSALS / batch).glob("*.json")):
        payload = json.loads(f.read_text(encoding="utf-8"))
        doc_id = payload.get("doc_id", "")
        meta = data.call_meta(doc_id)
        if meta is None:
            report += [f"## {f.name}", "", f"- REJECTED: unknown call {doc_id!r}", ""]
            continue
        passages = [Passage(p["passage_id"], p["doc_id"], p["index"], p.get("speaker", ""), p["text"])
                    for p in data.load_passages(doc_id)]
        report += [f"## {meta['doc_title']} ({meta['doc_date']})", ""]
        if payload.get("speaker_names"):
            report.append("Speakers: " + ", ".join(f"{k} = {v}" for k, v in payload["speaker_names"].items()))
            report.append("")
        for prop in payload.get("proposals", []):
            c = check_proposal(prop, doc=meta, passages=passages, sub_theme_ids=subs, current=current, now=now,
                               replace_approved=replace_approved)
            results.append(c)
            who = f"{prop.get('commentator', '?')} · {prop.get('sub_theme_id', '?')} · {prop.get('score', '?'):+}" \
                if isinstance(prop.get("score"), int) else f"{prop.get('commentator', '?')} · {prop.get('sub_theme_id', '?')}"
            if c.row:
                r = c.row
                r.model = model
                report.append(f"- OK {who} [{r.horizon}, {r.confidence}] {r.summary}")
                for pid, (i, j) in r.quote_spans.items():
                    text = next(p.text for p in passages if p.passage_id == pid)[i:j]
                    report.append(f"  - {pid.split('#')[1]}: “{text}”")
                if r.outcome:
                    report.append(f"  - stated: {r.outcome}")
                if prop.get("peer_note"):
                    report.append(f"  - peers: {prop['peer_note']}")
            else:
                tag = "DIFFERS FROM YOUR APPROVED SCORE" if c.differs_from_approved else "REJECTED"
                report.append(f"- {tag} {who}: {'; '.join(c.reasons)}")
            for n in c.notes:
                report.append(f"  - note: {n}")
        report.append("")
    ok = [c for c in results if c.row]
    report.insert(2, f"{len(ok)} to append · {sum(1 for c in results if c.differs_from_approved)} differ from approved · "
                     f"{sum(1 for c in results if not c.row and not c.differs_from_approved)} rejected")
    report.insert(3, "")
    return results, report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--batch", required=True)
    ap.add_argument("--apply", action="store_true", help="append the rows that pass (default: report only)")
    ap.add_argument("--syntheses", action="store_true", help="with --apply, also append the batch's syntheses")
    ap.add_argument("--replace-approved", action="store_true",
                    help="a user-started regenerate: proposals may supersede approved answers (kept in history)")
    ap.add_argument("--model", default="", help="the Claude model id that scored the batch, recorded on each row")
    args = ap.parse_args()
    results, report = check_batch(args.batch, replace_approved=args.replace_approved, model=args.model)
    out = PROPOSALS / args.batch / "report.md"
    out.write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report[:4]))
    print(f"report: {out}")
    if args.apply:
        for c in results:
            if c.row:
                data.append_score_row(c.row)
        print(f"appended {sum(1 for c in results if c.row)} proposed row(s)")
        if args.syntheses:
            # One row per question per batch, append-only like the ledger; the page shows the latest.
            # Model-written prose, no transcript text (the synthesist's rules), so it may be tracked.
            path = ROOT / "data" / "processed" / "theme_scores" / "syntheses.jsonl"
            n = 0
            with path.open("a", encoding="utf-8") as f:
                for sf in sorted((PROPOSALS / args.batch / "syntheses").glob("*.json")):
                    row = json.loads(sf.read_text(encoding="utf-8"))
                    if not {"sub_theme_id", "read", "disagreement", "would_change", "consensus_moved"} <= row.keys():
                        print(f"skipped {sf.name}: missing fields")
                        continue
                    # The consensus move is the CODE's number (question pack), never the agent's
                    # reading: the 2026-12-15 dry run showed agents disagree on it.
                    qpack = ROOT / "data" / "processed" / "commentary" / "packs" / args.batch / "questions" / f"{sf.stem}.md"
                    if qpack.exists():
                        import re
                        m = re.search(r"consensus_moved = (\w+)", qpack.read_text(encoding="utf-8"))
                        if m:
                            row["consensus_moved"] = m.group(1)
                    row.update(batch=args.batch, author="model", model=args.model,
                               created=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n += 1
            print(f"appended {n} synthesis row(s)")


if __name__ == "__main__":
    main()
