"""
Ingest podcast transcripts into data/raw/commentary/podcasts/ for the theme scan.

Why this exists: the research half (Phase 9) needs the week's market commentary as text.
Scraping news sites in a browser hits bot detection and costs tokens; podcast feeds do not,
because an RSS feed exists precisely so programs can read it. For each source in
config/sources.yaml this pipeline:

  1. downloads the feed and picks episodes by the source's `select:` rule;
  2. skips any episode already on disk (append-only raw data, keyed by date + title slug);
  3. gets a transcript by the first method in the source's `transcript:` list that works —
     the feed's own transcript link, the show notes, or local Whisper on the MP3;
  4. writes one Markdown file per episode, YAML front matter first.

Side-effecting by design (network + file writes), hence a pipeline and not library code
(src/CLAUDE.md). Parsing, selection and text cleaning live in portutils.ingestion.podcasts,
local transcription in portutils.ingestion.transcribe.

Output is gitignored: the repo is public, and these are other publishers' copyrighted
transcripts — they stay on the machine that ran the pipeline.

Usage:
    python src/pipelines/ingest_podcasts.py                       # every source
    python src/pipelines/ingest_podcasts.py --source bloomberg_surveillance
    python src/pipelines/ingest_podcasts.py --source gs_the_markets --dry-run
"""

import argparse
import pathlib
import sys
import tempfile

import requests

# Repo root is two levels up from src/pipelines/, so data/ resolves regardless of the
# working directory the script is launched from.
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from portutils.ingestion import podcasts as pod  # noqa: E402
from portutils.utils.config import PODCAST_SOURCES, WHISPER_SETTINGS  # noqa: E402

OUT_DIR = REPO / "data" / "raw" / "commentary" / "podcasts"

# A generic client name: feed hosts log the User-Agent, and some reject an empty one.
_HEADERS = {"User-Agent": "portutils-podcast-ingest/0.1"}
_TIMEOUT = 60


def _get(url: str) -> bytes:
    """GET a URL and return the body, raising on any HTTP error."""
    r = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT)
    r.raise_for_status()
    return r.content


def _transcript_for(ep: pod.Episode, cfg: dict) -> tuple[str, str]:
    # ============================================================================
    # TRY EACH CONFIGURED METHOD IN ORDER; RETURN (text, method name).
    # A method that yields nothing (no link, no marker, failed download) falls
    # through to the next. Only when every method fails does this raise.
    # ============================================================================
    errors = []
    for method in cfg.get("transcript", []):
        try:
            if method == "feed_tag":
                # The host's own transcript: exact and free.
                url = pod.pick_transcript_link(ep)
                if url:
                    text = pod.clean_feed_transcript(_get(url).decode("utf-8", errors="replace"))
                    if text:
                        return text, method
            elif method == "show_notes":
                # Transcript pasted below a marker line in the episode description.
                text = pod.transcript_from_show_notes(ep, cfg["marker"])
                if text:
                    return text, method
            elif method == "whisper":
                # Last resort: download the MP3 and transcribe it locally.
                if not ep.audio_url:
                    continue
                from portutils.ingestion.transcribe import transcribe_audio
                # The MP3 only lives for the duration of the transcription; raw audio is not
                # worth keeping once the text exists.
                with tempfile.TemporaryDirectory() as tmp:
                    mp3 = pathlib.Path(tmp) / "episode.mp3"
                    mp3.write_bytes(_get(ep.audio_url))
                    text = transcribe_audio(
                        mp3,
                        model=WHISPER_SETTINGS.get("model", "small.en"),
                        compute_type=WHISPER_SETTINGS.get("compute_type", "int8"),
                        beam_size=int(WHISPER_SETTINGS.get("beam_size", 1)),
                    )
                if text:
                    return text, method
            else:
                errors.append(f"{method}: unknown method")
        except Exception as exc:  # noqa: BLE001 — record and fall through to the next method
            errors.append(f"{method}: {exc}")
    raise RuntimeError("no transcript method succeeded — " + "; ".join(errors or ["none configured"]))


def run_source(key: str, dry_run: bool = False, days: int | None = None,
               count: int | None = None, guids: list[str] | None = None) -> list[pathlib.Path]:
    # ============================================================================
    # ONE SOURCE: fetch feed -> select -> skip existing -> transcribe -> write.
    # Returns the paths written this run (empty on a dry run or nothing new).
    # ============================================================================
    cfg = PODCAST_SOURCES[key]
    print(f"\n== {cfg.get('name', key)} ==")
    episodes = pod.parse_feed(_get(cfg["feed_url"]), source=key)
    # A one-off backfill widens the window without editing config/sources.yaml: --days overrides
    # a daily_pair rule's day count, --count a latest rule's episode count. Episodes already on
    # disk are still skipped below, so a backfill only fetches what is missing.
    rule = dict(cfg.get("select") or {})
    if days is not None:
        rule["days"] = days
    if count is not None:
        rule["count"] = count
    # Named episodes (the Add calls page's individual picker) replace the source's own rule.
    chosen = [e for e in episodes if e.guid in set(guids)] if guids else pod.select_episodes(episodes, rule)

    out_dir = OUT_DIR / key
    written: list[pathlib.Path] = []
    for ep in chosen:
        # Date + title slug is unique per show in practice and readable in a file listing.
        path = out_dir / f"{ep.market_date}_{ep.slug}.md"
        mins = f"{ep.duration_s / 60:.0f} min" if ep.duration_s else "? min"
        if path.exists():
            print(f"  skip (have it)  {ep.market_date}  {mins:>6}  {ep.title}")
            continue
        if dry_run:
            print(f"  would fetch     {ep.market_date}  {mins:>6}  {ep.title}")
            continue
        try:
            text, method = _transcript_for(ep, cfg)
        except RuntimeError as exc:
            # One bad episode must not stop the rest of the run.
            print(f"  FAILED          {ep.market_date}  {ep.title}: {exc}")
            continue
        summary = pod.show_notes_summary(ep, cfg.get("marker"))
        out_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(pod.episode_markdown(ep, cfg.get("name", key), text, method, summary),
                        encoding="utf-8")
        print(f"  wrote [{method:10}] {ep.market_date}  {len(text.split()):>5} words  {ep.title}")
        written.append(path)
    return written


def main():
    parser = argparse.ArgumentParser(description="Ingest podcast transcripts.")
    parser.add_argument("--source", action="append", choices=sorted(PODCAST_SOURCES),
                        help="source key from config/sources.yaml; repeatable (default: all)")
    parser.add_argument("--days", type=int,
                        help="backfill: override a daily_pair source's number of days")
    parser.add_argument("--count", type=int,
                        help="backfill: override a latest source's number of episodes")
    parser.add_argument("--guid", action="append",
                        help="pull only the episode with this feed GUID; repeatable, with one --source")
    parser.add_argument("--dry-run", action="store_true",
                        help="list the episodes that would be fetched, write nothing")
    args = parser.parse_args()
    if args.guid and len(args.source or []) != 1:
        parser.error("--guid needs exactly one --source")

    for key in args.source or list(PODCAST_SOURCES):
        run_source(key, dry_run=args.dry_run, days=args.days, count=args.count, guids=args.guid)


if __name__ == "__main__":
    main()
