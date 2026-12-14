"""Append edits made in the offline playground to the real score ledger.

    python src/pipelines/import_playground_edits.py perspectives_edits.jsonl            # dry run
    python src/pipelines/import_playground_edits.py perspectives_edits.jsonl --apply    # append

WHY THIS EXISTS
---------------
The playground (export_perspectives_html.py) is a static file: its Approve, flag, re-score and
source edits live in the browser that made them. "Export edits" downloads them as ledger rows.
This script is the other half: it checks each row and appends it to
data/processed/theme_scores/scores.jsonl, where supersession makes it the current judgement
(the older row stays as history). Run without --apply first to see what would change.

CHECKS, per row
---------------
- it parses as a ScoreRow and its cell (commentator | document | sub-question) is in the ledger
- the score is within -100..+100 and the status is one the ledger knows
- every passage id exists in that document's passage file (sources cannot be invented)
- it is not already in the ledger (re-importing the same export is harmless)
Rows that fail are reported and skipped; nothing is written unless every check is reported.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))

import console_data as data                                   # noqa: E402
from portutils.research.scores import ScoreRow, latest_scores # noqa: E402

STATUSES = {"proposed", "accepted", "edited", "rejected"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("edits", type=Path)
    ap.add_argument("--apply", action="store_true", help="append the accepted rows (default: dry run)")
    args = ap.parse_args()

    ledger = data.load_theme_scores()
    current = latest_scores(ledger)
    seen = {json.dumps(asdict(r), sort_keys=True) for r in ledger}
    ok, bad = [], []
    for n, line in enumerate(args.edits.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            # Display-only fields the playground carried (converted targets) never enter the ledger.
            if isinstance(raw.get("outcome"), dict):
                raw["outcome"].pop("implied", None)
            row = ScoreRow.from_json(raw)
        except Exception as e:                     # noqa: BLE001 - report and skip any malformed line
            bad.append((n, f"not a ledger row: {e}"))
            continue
        why = []
        if row.cell_key not in {r.cell_key for r in ledger}:
            why.append("no such cell in the ledger")
        if not -100 <= row.score <= 100:
            why.append(f"score {row.score} out of range")
        if row.status not in STATUSES:
            why.append(f"unknown status {row.status!r}")
        known = set(data.load_passage_texts(row.doc_id))
        missing = [p for p in row.passage_ids if p not in known]
        if known and missing:
            why.append(f"unknown passages {missing}")
        if json.dumps(asdict(row), sort_keys=True) in seen:
            why.append("already in the ledger")
        if why:
            bad.append((n, "; ".join(why)))
            continue
        before = current.get(row.cell_key)
        change = []
        if before:
            for f in ("score", "confidence", "status", "flagged", "passage_ids"):
                if getattr(before, f) != getattr(row, f):
                    change.append(f"{f} {getattr(before, f)!r} -> {getattr(row, f)!r}")
        ok.append(row)
        print(f"  ok   line {n}: {row.commentator} · {row.sub_theme_id} · {', '.join(change) or 'no field change'}")
    for n, why in bad:
        print(f"  skip line {n}: {why}")
    if args.apply and ok:
        for r in ok:
            data.append_score_row(r)
        print(f"appended {len(ok)} row(s) to the ledger")
    else:
        print(f"{len(ok)} row(s) would be appended" + ("" if args.apply else " — rerun with --apply"))


if __name__ == "__main__":
    main()
