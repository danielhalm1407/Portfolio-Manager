"""
Split every commentary document into numbered passages for the theme perspectives page.

Why this exists: scores on the page are backed by quotes, but the public repo must not carry
transcript text. The tracked score ledger stores passage ids; this pipeline writes the passages
those ids point at, locally, under data/processed/commentary/passages/ (gitignored).

Deterministic: the same document always yields the same passage ids, so rerunning after new
transcripts arrive never breaks an existing score's quotes. Rewrites every passage file each run;
there is no state to preserve.

Usage:
    python src/pipelines/build_passages.py
"""

import json
import pathlib
import sys

# Repo root is two levels up from src/pipelines/, so data/ resolves regardless of the
# working directory the script is launched from.
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from portutils.research.passages import doc_id_for, split_passages  # noqa: E402

RAW = REPO / "data" / "raw" / "commentary"
OUT = REPO / "data" / "processed" / "commentary" / "passages"


def main():
    n_docs = n_pass = 0
    for md in sorted(RAW.rglob("*.md")):
        rel = md.relative_to(RAW).as_posix()
        doc_id = doc_id_for(rel)
        passages = split_passages(md.read_text(encoding="utf-8"), doc_id)
        # One JSONL per document, mirroring the raw folder layout so a passage file is easy to find.
        out = OUT / (doc_id + ".jsonl")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for p in passages:
                f.write(json.dumps(p.__dict__, ensure_ascii=False) + "\n")
        n_docs += 1
        n_pass += len(passages)
    print(f"{n_docs} documents -> {n_pass} passages in {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
