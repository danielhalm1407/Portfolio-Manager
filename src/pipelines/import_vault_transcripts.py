"""
Copy podcast transcripts the Obsidian vault already holds into data/raw/commentary/podcasts/.

Why this exists: the vault's market agents archive transcripts every day, so most episodes the
theme scoring needs are already on this laptop as text. Fetching them again would cost feed
requests and, for shows without a published transcript, minutes of local Whisper per episode.
ingest_podcasts.py stays the route for episodes the vault does not have.

A DRY RUN IS THE DEFAULT. --apply writes. Either way:
  1. every *.txt under the vault's Transcripts/ folder is read, in both of its branches;
  2. each is compared with the files already imported, by source and GUID, and on transcript
     text alone (show notes and front matter are ignored);
  3. changed transcripts, invalid files, name collisions, vault duplicates and unregistered
     sources are listed separately. None of them is ever written.
With --apply, only missing episodes are written, never over an existing file, and each new file
is read back and its transcript hash checked against the vault's.

The vault is only ever read. Output is gitignored: the repo is public, and these are other
publishers' copyrighted transcripts. Printed lines carry file names and counts, no transcript text.

Usage:
    python src/pipelines/import_vault_transcripts.py                          # dry run
    python src/pipelines/import_vault_transcripts.py --source daybreak_asia   # one source
    python src/pipelines/import_vault_transcripts.py --apply
    python src/pipelines/import_vault_transcripts.py --expect-none            # fails if any copy is left

Exit code: 0 when clean, 1 when something needs a person (see PROBLEMS) or a check failed.
"""

import argparse
import pathlib
import subprocess
import sys
from collections import Counter

# Repo root is two levels up from src/pipelines/, so data/ resolves regardless of the
# working directory the script is launched from.
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from portutils.ingestion import vault_transcripts as vt  # noqa: E402
from portutils.utils.config import PODCAST_SOURCES, SETTINGS  # noqa: E402

OUT_DIR = REPO / "data" / "raw" / "commentary" / "podcasts"

# Statuses a person has to look at. "have" and "copy" are the normal outcomes.
PROBLEMS = ("changed", "collision", "duplicate", "unregistered", "invalid")


def default_vault() -> pathlib.Path | None:
    """The transcripts folder from config/settings.yaml, with ~ expanded; None if not set."""
    path = (SETTINGS.get("commentary") or {}).get("vault_transcripts")
    return pathlib.Path(path).expanduser() if path else None


def read_folder(root: pathlib.Path, pattern: str) -> list[vt.TranscriptFile]:
    # utf-8-sig also reads plain UTF-8; it only drops a byte-order mark if an editor added one.
    # Read as bytes first so an undecodable file becomes one "invalid" line, not a crash.
    out = []
    for path in sorted(root.rglob(pattern)):
        rel = path.relative_to(root).as_posix()
        try:
            out.append(vt.parse_transcript(path.read_bytes().decode("utf-8-sig"), rel))
        except UnicodeDecodeError:
            out.append(vt.TranscriptFile(rel, error="not UTF-8 text"))
    return out


def is_ignored(path: pathlib.Path) -> bool:
    # ============================================================================
    # PUBLIC REPO GUARD. Asks git itself whether a file at `path` would be ignored,
    # so an edit to .gitignore that exposed transcripts stops the import before the
    # first write. Any failure (git missing, not a repo) counts as "not ignored".
    # ============================================================================
    try:
        return subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=REPO).returncode == 0
    except OSError:
        return False


def write_items(items: list[vt.PlanItem], out_dir: pathlib.Path) -> list[str]:
    # ============================================================================
    # WRITE EVERY "copy" ITEM, THEN PROVE IT. Mode "x" refuses to open a file that
    # exists, so even a file that appeared since the plan was made is safe. Reading
    # each file back through the same parser checks what the theme pipeline will
    # see, not what this script meant to write. Returns the failures.
    # ============================================================================
    failures = []
    for item in items:
        path = out_dir / item.dest
        source = item.record.meta["source"]
        text = vt.render(item.record, PODCAST_SOURCES[source].get("name", source))
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
        except OSError as exc:
            failures.append(f"{item.dest}: {exc.__class__.__name__}")
            continue
        back = vt.parse_transcript(path.read_text(encoding="utf-8"), item.dest)
        if back.error or back.key != item.record.key or back.body_hash != item.record.body_hash:
            failures.append(f"{item.dest}: written file does not match the vault")
    return failures


def print_plan(items: list[vt.PlanItem], verbose: bool) -> None:
    # One row per source, then every problem by name. Copies are listed only with --verbose:
    # several hundred file names would bury the lines that need attention.
    by_source: dict[str, Counter] = {}
    for i in items:
        by_source.setdefault(str(i.record.meta.get("source") or "?"), Counter())[i.status] += 1
    print(f"{'source':<26}" + "".join(f"{s:>13}" for s in vt.STATUSES))
    for source, counts in sorted(by_source.items()):
        print(f"{source:<26}" + "".join(f"{counts[s]:>13}" for s in vt.STATUSES))
    total = Counter(i.status for i in items)
    print(f"{'TOTAL':<26}" + "".join(f"{total[s]:>13}" for s in vt.STATUSES))
    for i in items:
        if i.status in PROBLEMS or (verbose and i.status == "copy"):
            print(f"  {i.status:<13}{i.record.path}" + (f": {i.detail}" if i.detail else ""))


def main() -> int:
    ap = argparse.ArgumentParser(description="Import missing podcast transcripts from the Obsidian vault.")
    ap.add_argument("--vault", type=pathlib.Path, default=default_vault(),
                    help="transcripts folder (default: commentary.vault_transcripts in config/settings.yaml)")
    ap.add_argument("--source", action="append", help="only this source key; repeatable (default: all)")
    ap.add_argument("--apply", action="store_true", help="write the missing episodes (default: dry run)")
    ap.add_argument("--expect-none", action="store_true", help="fail if any episode is still to copy")
    ap.add_argument("--verbose", action="store_true", help="also list every episode to copy")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if args.vault is None or not args.vault.is_dir():
        # An unreachable vault must not look like "nothing to import".
        print(f"vault transcripts folder not found: {args.vault}")
        return 1
    vault = read_folder(args.vault, "*.txt")
    if args.source:
        # A file too damaged to name its source is kept, so filtering can never hide it.
        vault = [r for r in vault if r.meta.get("source") in args.source or not r.meta.get("source")]
    if not vault:
        print("no transcripts matched")
        return 1
    existing = read_folder(OUT_DIR, "*.md") if OUT_DIR.exists() else []

    items = vt.plan_import(vault, existing, set(PODCAST_SOURCES))
    print_plan(items, args.verbose)
    # An imported file that no longer parses could hide a duplicate, so it is reported as well.
    broken = [r for r in existing if r.error]
    for r in broken:
        print(f"  damaged      {r.path} (already imported): {r.error}")
    copies = [i for i in items if i.status == "copy"]
    bad = bool(broken) or any(i.status in PROBLEMS for i in items)

    if args.apply and copies:
        # One real destination per source folder is enough, and keeps this to a few git calls.
        samples = {i.dest.split("/")[0]: i.dest for i in copies}
        exposed = [dest for dest in samples.values() if not is_ignored(OUT_DIR / dest)]
        if exposed:
            print(f"STOPPED: git would not ignore {exposed[0]}; nothing written")
            return 1
        failures = write_items(copies, OUT_DIR)
        for line in failures:
            print(f"  FAILED       {line}")
        print(f"wrote and verified {len(copies) - len(failures)} of {len(copies)}")
        bad = bad or bool(failures)
    elif args.apply:
        print("nothing to copy")
    else:
        print(f"dry run: {len(copies)} to copy, nothing written")
        bad = bad or (args.expect_none and bool(copies))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
