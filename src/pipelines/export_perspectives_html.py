"""Export the theme perspectives page as ONE self-contained HTML file to play with offline.

    python src/pipelines/export_perspectives_html.py            # -> data/processed/commentary/perspectives_playground.html
    python src/pipelines/export_perspectives_html.py --out x.html

WHY A STATIC EXPORT
-------------------
The Dash page (app/pages/themes.py) needs the app running. This file bakes the current ledger,
the research taxonomy, the commentators and the passages of every scored call into one HTML page
whose own JavaScript redraws the grid, the sidebar, the frequency charts and the call view. It
opens in any browser, or in Claude's file preview, with nothing running behind it.

Edits made on the page (approve, flag, re-score, change sources) stay in that browser. "Export
edits" downloads them as ledger rows (JSONL) so they can be appended to the real ledger later;
the export itself never writes to the ledger.

PUBLIC REPO WARNING
-------------------
The output embeds transcript text, so it is written under data/processed/commentary/, which is
gitignored. Never point --out at a tracked path.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The app's loaders already know where the ledger, passages and raw documents live; reuse them
# so this export can never disagree with the Dash page about what the data is.
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))

import console_data as data                                  # noqa: E402
from portutils.research.scores import latest_scores          # noqa: E402
from portutils.utils import config                           # noqa: E402

TEMPLATE = ROOT / "app" / "export" / "perspectives_playground.html"
DEFAULT_OUT = ROOT / "data" / "processed" / "commentary" / "perspectives_playground.html"


def build_payload() -> dict:
    # ============================================================================
    # EVERYTHING THE PAGE NEEDS, as plain JSON.
    # Only the LATEST row per cell is shipped (supersession already applied), because
    # the page layers its own local edits on top and treats the newest as current.
    # Passages are shipped for scored documents only: those are the calls a source
    # card or the call view can open, and it keeps the file to a couple of MB.
    # ============================================================================
    rows = data.load_theme_scores()
    cells = latest_scores(rows)
    # Level targets carry their implied returns (from the call-date level and from today's),
    # computed here from the cached reference closes so the page needs no price data of its own.
    scored = [r.to_json() for r in data.with_implied_returns(list(cells.values()))]

    # One entry per scored document: its metadata plus every passage in order, so the
    # call view can show the whole transcript with the quoted passage highlighted.
    docs = {}
    for r in cells.values():
        if r.doc_id in docs:
            continue
        meta = data.load_document(r.doc_id) or {}
        docs[r.doc_id] = {
            "doc_id": r.doc_id,
            "title": r.doc_title,
            "date": r.doc_date,
            "source": r.source_label,
            "link": meta.get("link") or meta.get("url") or "",
            "passages": [{"id": p["passage_id"], "speaker": p.get("speaker", ""), "text": p["text"]}
                         for p in data.load_passages(r.doc_id)],
        }

    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "themes": config.RESEARCH_THEMES,
        "commentators": config.COMMENTATORS,
        "rows": scored,
        "docs": docs,
    }


def render(payload: dict) -> str:
    # The payload sits in a <script type="application/json"> block; "</" is escaped so a
    # transcript that happens to contain "</script>" cannot end the block early.
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*__PAYLOAD__*/", blob)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    payload = build_payload()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(payload), encoding="utf-8")
    n_pass = sum(len(d["passages"]) for d in payload["docs"].values())
    print(f"wrote {args.out} — {len(payload['rows'])} answers, {len(payload['docs'])} calls, "
          f"{n_pass} passages, {args.out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
