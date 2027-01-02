"""
Keep the call transcripts and the personal portfolio in step between computers, through the private
repo Portfolio-Manager-data.

Why this exists: this repo is public, the transcripts are other publishers' copyrighted text and the
personal book is personal, so git ignores them here and a fresh clone has none. The private repo
carries them instead:

    data/raw/commentary/        <->  raw/commentary/         transcripts and article notes
    data/processed/commentary/  <->  processed/commentary/   passages, scoring packs and proposals
    data/processed/saved_portfolios/personal/  <->  personal/processed/saved_portfolios/personal/
    data/processed/price_packets/              <->  personal/processed/price_packets/
    data/raw/market/personal_* and ibkr_personal_*  <->  personal/raw/market/

The score ledger (data/processed/theme_scores/) is tracked in THIS repo and is not handled here.

A DRY RUN IS THE DEFAULT. It compares this computer with the private repo's local clone as it stands,
and contacts nobody. --apply does the work:
  1. clone the private repo if it is not here yet, otherwise pull;
  2. copy files that only the private repo has into data/, and files that only this computer has out;
  3. commit and push whatever was copied out.

A file that differs between the two sides is settled by what each looked like at the last sync: the
side that changed wins. If both changed, or there is no record, it is reported and left alone. A
transcript in raw/ is never overwritten, because data/raw/ is append-only and scores quote it.
Deletions are not carried across: a file deleted on one computer comes back from the other.

Bank data cannot get in: only the folders above are read, only .md, .json and .jsonl files (and .csv
for the personal portfolio, whose files carry no bank details), and any path naming the Trading 212 export folder is refused. Before a push, the repo is also checked to
be private.

Usage:
    python src/pipelines/sync_private_data.py            # dry run
    python src/pipelines/sync_private_data.py --apply    # run on each computer, before and after work

Exit code: 0 when clean, 1 when something needs a person.
"""

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
from collections import Counter

import requests

# Repo root is two levels up from src/pipelines/, so data/ resolves regardless of the
# working directory the script is launched from.
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from portutils.utils.config import SETTINGS  # noqa: E402

# Folder in the private repo -> folder here. Nothing outside these is ever read or written.
FOLDERS = {
    "raw/commentary": REPO / "data" / "raw" / "commentary",
    "processed/commentary": REPO / "data" / "processed" / "commentary",
    # The personal portfolio (2027-01-02, user): untracked in this public repo from that day.
    "personal/processed/saved_portfolios/personal": REPO / "data" / "processed" / "saved_portfolios" / "personal",
    "personal/processed/price_packets": REPO / "data" / "processed" / "price_packets",
    # Shared with public price files, so allowed() takes only the personal download folders.
    "personal/raw/market": REPO / "data" / "raw" / "market",
}
# The download folders under data/raw/market that belong to the personal portfolio.
PERSONAL_PULLS = ("personal/raw/market/personal_", "personal/raw/market/ibkr_personal_")
# One made-up file per folder that git must ignore before anything is copied in (see sync).
MUST_BE_IGNORED = [
    "raw/commentary/check.md", "processed/commentary/check.md",
    "personal/processed/saved_portfolios/personal/check.csv", "personal/processed/price_packets/check.csv",
    "personal/raw/market/personal_check/check.csv", "personal/raw/market/ibkr_personal_check/check.csv",
]
# An allowlist, so a stray CSV or PDF statement dropped into a transcript folder stays behind.
SUFFIXES = {".md", ".json", ".jsonl"}
# The personal book and its prices are CSV files, so those folders alone may carry them.
PERSONAL_SUFFIXES = {".csv", ".json"}
# The Trading 212 exports carry bank details. Refused by name as a second guard.
DENIED = "portfolio history"
# The hashes at the last sync. Kept inside the clone's .git folder: it describes this computer's
# copy only, so it must not be committed.
RECORD = pathlib.Path(".git") / "commentary-sync.json"


def allowed(rel: str) -> bool:
    if DENIED in rel.lower():
        return False
    # data/raw/market also holds tracked, public price files: only the personal pulls leave it.
    if rel.startswith("personal/raw/") and not rel.startswith(PERSONAL_PULLS):
        return False
    suffixes = PERSONAL_SUFFIXES if rel.startswith("personal/") else SUFFIXES
    return pathlib.PurePosixPath(rel).suffix.lower() in suffixes


def hash_folder(root: pathlib.Path, prefix: str) -> dict[str, str]:
    """{path in the private repo: SHA-256 of the bytes} for every allowed file under `root`."""
    out = {}
    for path in sorted(root.rglob("*")) if root.is_dir() else []:
        rel = f"{prefix}/{path.relative_to(root).as_posix()}"
        if path.is_file() and allowed(rel):
            out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def plan(here: dict[str, str], repo: dict[str, str], base: dict[str, str]) -> dict[str, str]:
    # ============================================================================
    # ONE DECISION PER FILE: "same", "in" (repo -> here), "out" (here -> repo) or
    # "conflict". Pure: takes the two sides' hashes and the last sync's.
    # ============================================================================
    decisions = {}
    for rel in sorted(here.keys() | repo.keys()):
        h, r, b = here.get(rel), repo.get(rel), base.get(rel)
        if h == r:
            decisions[rel] = "same"
        elif h is None:
            decisions[rel] = "in"
        elif r is None:
            decisions[rel] = "out"
        elif rel.startswith(("raw/", "personal/raw/")):
            # Append-only: scores quote the transcript as first saved, so a person decides. Raw price
            # downloads are never edited either: each pull gets a new folder.
            decisions[rel] = "conflict"
        elif h == b:
            # Unchanged here since the last sync, so the change came from the other computer.
            decisions[rel] = "in"
        elif r == b:
            decisions[rel] = "out"
        else:
            decisions[rel] = "conflict"
    return decisions


def here_path(rel: str) -> pathlib.Path:
    # The private repo's path for a file -> its path under data/ on this computer.
    for prefix, root in FOLDERS.items():
        if rel.startswith(prefix + "/"):
            return root / rel[len(prefix) + 1:]
    raise ValueError(f"outside the synced folders: {rel}")


def copy(src: pathlib.Path, dest: pathlib.Path) -> None:
    # Written beside the target and then swapped in, so an interrupted copy never leaves half a
    # transcript that the next run would treat as a change. Bytes, not text: passage ids are
    # character offsets, so line endings must survive.
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(src.read_bytes())
    os.replace(part, dest)


def git(clone: pathlib.Path, *args: str) -> str:
    """Run git in the private repo's clone and return its output; raises CalledProcessError."""
    return subprocess.run(["git", *args], cwd=clone, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def is_ignored(path: pathlib.Path) -> bool:
    # The same check as import_vault_transcripts.is_ignored, repeated because importing that module
    # loads the broker library (ibapi), which a fresh install does not have. Any failure counts as
    # "not ignored", so nothing is written.
    try:
        return subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=REPO).returncode == 0
    except OSError:
        return False


def is_private(url: str) -> bool:
    # ============================================================================
    # PRIVACY CHECK BEFORE A PUSH. Asks GitHub for the repo's page without signing
    # in: a private repo answers 404, a public one 200. Any other answer, or no
    # network, counts as "not private", so the push does not happen.
    # ============================================================================
    try:
        return requests.get(url.removesuffix(".git"), timeout=20).status_code == 404
    except requests.RequestException:
        return False


def update_clone(clone: pathlib.Path, url: str) -> None:
    if not (clone / ".git").exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--quiet", url, str(clone)], check=True)
        return
    try:
        # Rebase, so a commit whose push failed last time goes on top of the other computer's.
        git(clone, "pull", "--quiet", "--rebase")
    except subprocess.CalledProcessError:
        # Leave the clone usable rather than half way through a rebase, then report the failure.
        subprocess.run(["git", "rebase", "--abort"], cwd=clone, capture_output=True)
        raise


def sync(clone: pathlib.Path, url: str, apply: bool) -> int:
    if apply:
        update_clone(clone, url)
    elif not (clone / ".git").exists():
        print(f"no clone at {clone} yet; --apply will create it")
        return 0

    here = {k: v for prefix, root in FOLDERS.items() for k, v in hash_folder(root, prefix).items()}
    repo = {k: v for prefix in FOLDERS for k, v in hash_folder(clone / prefix, prefix).items()}
    record = clone / RECORD
    base = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    decisions = plan(here, repo, base)

    counts = Counter(decisions.values())
    print(f"same {counts['same']} · into this computer {counts['in']} · "
          f"out to the private repo {counts['out']} · conflicts {counts['conflict']}")
    # File names only, never text: transcripts must not end up in a log.
    for rel, decision in decisions.items():
        if decision == "conflict":
            print(f"  conflict  {rel}")
    if not apply:
        print("dry run: nothing copied or sent")
        return 1 if counts["conflict"] else 0

    # PUBLIC REPO GUARD: stop if an edit to .gitignore would let git track what is about to land.
    if not all(is_ignored(here_path(rel)) for rel in MUST_BE_IGNORED):
        print("stopped: this public repo would track private files; restore its .gitignore lines")
        return 1
    # Checked before copying out, so nothing is even committed for a repo that has become public.
    if counts["out"] and not is_private(url):
        print("stopped: could not confirm that the data repo is private")
        return 1

    for rel, decision in decisions.items():
        if decision == "in":
            copy(clone / rel, here_path(rel))
        elif decision == "out":
            copy(here_path(rel), clone / rel)

    if counts["out"]:
        # Only the folders that exist: git refuses to add a path it cannot find.
        git(clone, "add", "--", *[p for p in FOLDERS if (clone / p).is_dir()])
        git(clone, "commit", "--quiet", "-m", f"data: sync {counts['out']} files")

    # What both sides now agree on. A conflict keeps its old entry, so it is still one next time.
    agreed = {rel: (repo if d == "in" else here)[rel] for rel, d in decisions.items() if d != "conflict"}
    record.write_text(json.dumps({**base, **agreed}), encoding="utf-8")

    # Compared with GitHub's copy rather than counts["out"], so a push that failed last time is retried.
    if git(clone, "rev-list", "--count", "@{upstream}..HEAD") != "0":
        if not is_private(url):
            print("stopped: could not confirm that the data repo is private; nothing was pushed")
            return 1
        git(clone, "push", "--quiet")
        print("pushed to the private repo")
    return 1 if counts["conflict"] else 0


def main() -> int:
    settings = SETTINGS.get("commentary") or {}
    ap = argparse.ArgumentParser(description="Sync transcripts and the personal portfolio with the private data repo.")
    ap.add_argument("--clone", type=pathlib.Path, default=settings.get("data_repo"),
                    help="the private repo's folder on this computer (default: commentary.data_repo)")
    ap.add_argument("--apply", action="store_true", help="pull, copy and push (default: dry run)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    url = settings.get("data_repo_url")
    if not args.clone or not url:
        print("set commentary.data_repo and commentary.data_repo_url in config/settings.yaml")
        return 1
    try:
        return sync(args.clone.expanduser().resolve(), url, args.apply)
    except subprocess.CalledProcessError as exc:
        print(f"git failed: {' '.join(exc.cmd[:2])}: {(exc.stderr or '').strip()}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
