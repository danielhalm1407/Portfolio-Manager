"""
Copy Reuters article notes from the Obsidian vault into data/raw/commentary/articles/.

The companion of import_vault_transcripts.py, for articles. An article note holds a summary and
short quotations, not the article's text (see portutils.ingestion.vault_articles), and it is keyed
by the article's address. A DRY RUN IS THE DEFAULT; --apply writes missing articles only, never
over an existing file. The vault is only read, and the output folder is gitignored.

Usage:
    python src/pipelines/import_vault_articles.py                               # dry run, every note
    python src/pipelines/import_vault_articles.py --note "Dollar outlook"       # part of a note's file name
    python src/pipelines/import_vault_articles.py --note "Dollar outlook" --apply

Exit code: 0 when clean, 1 when a note needs a person or a check failed.
"""

import argparse
import pathlib
import sys
from collections import Counter

# Repo root is two levels up from src/pipelines/, so data/ resolves regardless of the
# working directory the script is launched from.
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "src" / "pipelines"))

import yaml  # noqa: E402

from import_vault_transcripts import is_ignored  # noqa: E402
from portutils.ingestion import vault_articles as va  # noqa: E402
from portutils.ingestion.vault_transcripts import body_hash, normalise_body  # noqa: E402
from portutils.utils.config import SETTINGS  # noqa: E402

OUT_DIR = REPO / "data" / "raw" / "commentary" / "articles"


def read_imported(path: pathlib.Path) -> tuple[str, str]:
    """(address, body hash) of an imported article, hashed from its text rather than its label."""
    _, front, rest = path.read_text(encoding="utf-8").split("---", 2)
    body = rest.split("\n## Transcript\n", 1)[1]
    return yaml.safe_load(front)["guid"], body_hash(normalise_body(body))


def main() -> int:
    ap = argparse.ArgumentParser(description="Import Reuters article notes from the Obsidian vault.")
    default = (SETTINGS.get("commentary") or {}).get("vault_articles")
    ap.add_argument("--vault", type=pathlib.Path, default=pathlib.Path(default).expanduser() if default else None,
                    help="article notes folder (default: commentary.vault_articles in config/settings.yaml)")
    ap.add_argument("--note", action="append", help="only notes whose file name contains this; repeatable")
    ap.add_argument("--apply", action="store_true", help="write the missing articles (default: dry run)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.vault is None or not args.vault.is_dir():
        print(f"article notes folder not found: {args.vault}")
        return 1

    paths = [p for p in sorted(args.vault.glob("*.md"))
             if not args.note or any(n.lower() in p.name.lower() for n in args.note)]
    if not paths:
        print("no notes matched")
        return 1
    notes = [va.parse_article(p.read_text(encoding="utf-8-sig"), p.name) for p in paths]
    files = sorted(OUT_DIR.rglob("*.md")) if OUT_DIR.exists() else []
    items = va.plan(notes, dict(read_imported(p) for p in files),
                    {p.relative_to(OUT_DIR).as_posix().lower() for p in files})

    for status, a in items:
        kinds = Counter(kind for kind, _, _ in a.blocks)
        print(f"  {status:<10}{'full read' if a.complete else 'excerpts ':<11}"
              f"{kinds[va.SUMMARY]:>2} summary {kinds[va.QUOTATION]:>2} quotation  {a.path}"
              + (f": {a.error}" if a.error else ""))
    print(" · ".join(f"{n} {s}" for s, n in Counter(s for s, _ in items).items()))
    bad = any(s not in ("copy", "have") for s, _ in items)
    copies = [a for s, a in items if s == "copy"]

    if not args.apply:
        print(f"dry run: {len(copies)} to copy, nothing written")
        return int(bad)
    # The same public-repo guard as the transcript import: stop unless git would ignore the file.
    if copies and not is_ignored(OUT_DIR / copies[0].dest):
        print("STOPPED: git would not ignore the output; nothing written")
        return 1
    done = 0
    for a in copies:
        path = OUT_DIR / a.dest
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as f:       # "x": never overwrites
            f.write(va.render(a))
        # Read it back: the address and the text must be what the vault note holds.
        if read_imported(path) == (a.url, body_hash(a.body)):
            done += 1
        else:
            print(f"  FAILED    {a.dest}")
    print(f"wrote and verified {done} of {len(copies)}")
    return int(bad or done != len(copies))


if __name__ == "__main__":
    sys.exit(main())
