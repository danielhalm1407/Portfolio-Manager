"""Check every podcast source in config/sources.yaml without writing any data (PAUL plan 17-10, Task 0).

    python src/pipelines/check_sources.py                          # every source
    python src/pipelines/check_sources.py --source barclays_brief  # one source (repeatable)
    python src/pipelines/check_sources.py --json                   # machine-readable, for the Add calls page
    python src/pipelines/check_sources.py --whisper                # also transcribe one episode locally (slow)

WHY THIS EXISTS
---------------
Adding a show is a YAML edit, but a YAML edit can be wrong in ways that only show up at ingest time:
a moved feed, a selection rule that picks nothing, a transcript method the host never offers. This
script is the debug harness for that. Per source it:
  1. fetches the feed and parses it (HTTP status, episode count, newest episode);
  2. applies the source's `select:` rule and says how many episodes are new (not yet on disk);
  3. tries EACH configured transcript method on the newest selected episode, in order, and reports
     which one works and why the others failed;
  4. says what else the feed offers (a <podcast:transcript> tag, long show notes) so a better
     cheaper method can be configured.
Nothing is written to data/raw: the check is read-only, so it can run as often as needed.

Whisper is checked for READINESS by default (audio link present, faster-whisper importable, ffmpeg on
PATH) rather than run, because one episode costs minutes of CPU. --whisper runs it for real.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys
import tempfile

import requests

# Repo root is two levels up from src/pipelines/, so data/ resolves regardless of the
# working directory the script is launched from.
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from portutils.ingestion import podcasts as pod  # noqa: E402
from portutils.utils.config import PODCAST_SOURCES, WHISPER_SETTINGS  # noqa: E402

# The same folder ingest_podcasts.py writes to, read here only to count what is already on disk.
OUT_DIR = REPO / "data" / "raw" / "commentary" / "podcasts"

# A generic client name, as in ingest_podcasts.py: feed hosts log the User-Agent and some reject
# an empty one.
_HEADERS = {"User-Agent": "portutils-podcast-ingest/0.1"}
_TIMEOUT = 60


def _get(url: str) -> bytes:
    """GET a URL and return the body, raising on any HTTP error."""
    r = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT)
    r.raise_for_status()
    return r.content


def _whisper_ready() -> str | None:
    # ============================================================================
    # CAN THIS MACHINE TRANSCRIBE LOCALLY? None when yes, else the reason.
    # Checked without loading a model: faster-whisper importable (the `transcribe`
    # extra) and an ffmpeg binary on PATH (transcribe.py shells out to it).
    # ============================================================================
    try:
        import faster_whisper  # noqa: F401 — import is the check
    except ImportError:
        return "Whisper is not installed (pip install -e .[transcribe])"
    # The conda env keeps ffmpeg in Library/bin, which is on PATH only in an activated shell; the
    # console started from a shortcut still finds it there (regenerate_job.py adds it for ingest).
    conda_bin = str(pathlib.Path(sys.executable).parent / "Library" / "bin")
    if not (shutil.which("ffmpeg") or shutil.which("ffmpeg", path=conda_bin)):
        return "ffmpeg is not installed"
    return None


def check_source(key: str, run_whisper: bool = False) -> dict:
    # ============================================================================
    # ONE SOURCE -> a result dict the CLI prints and the Add calls page reads.
    #   ok          True when the feed parses AND at least one transcript method works
    #               (or, for whisper, is ready to work) on the newest selected episode.
    #   new         selected episodes not yet on disk: what an ingest would fetch.
    #   methods     per configured method: "ok", "ready" (whisper not run) or the reason it failed.
    #   offers      what the feed carries that the config does not use yet.
    #   carries     what the newest episode is published as: audio alone, or audio with its text.
    # Every failure is caught and recorded: one bad source must never stop the others.
    # ============================================================================
    cfg = PODCAST_SOURCES[key]
    res = {"key": key, "name": cfg.get("name", key), "ok": False, "error": "", "episodes": 0,
           "selected": 0, "new": 0, "newest": "", "newest_date": "", "on_disk_latest": "",
           "methods": {}, "working_method": "", "offers": [], "recent": [], "carries": "",
           "feed_url": cfg["feed_url"]}

    # Step 1: the feed. An HTTP or XML error ends the check for this source.
    try:
        episodes = pod.parse_feed(_get(cfg["feed_url"]), source=key)
    except Exception as exc:  # noqa: BLE001 — reported, not raised
        res["error"] = f"feed: {exc}"
        return res
    res["episodes"] = len(episodes)
    if not episodes:
        res["error"] = "feed parsed but holds no episodes"
        return res

    # Step 2: the selection rule, and how many of the selected are already on disk (same
    # date + slug file name that ingest_podcasts.py writes).
    chosen = pod.select_episodes(episodes, dict(cfg.get("select") or {}))
    res["selected"] = len(chosen)
    out_dir = OUT_DIR / key
    res["new"] = sum(1 for ep in chosen if not (out_dir / f"{ep.market_date}_{ep.slug}.md").exists())
    # The newest episodes not on disk yet, for the Add calls page's individual picker. 60 is about
    # three months of a daily show.
    res["recent"] = [{"guid": e.guid, "title": e.title, "date": e.market_date} for e in episodes[:60]
                     if not (out_dir / f"{e.market_date}_{e.slug}.md").exists()]
    on_disk = sorted(p.name[:10] for p in out_dir.glob("*.md")) if out_dir.exists() else []
    res["on_disk_latest"] = on_disk[-1] if on_disk else ""
    if not chosen:
        res["error"] = "selection rule picked no episode (check select: in sources.yaml)"
        return res
    ep = chosen[0]
    res["newest"], res["newest_date"] = ep.title, ep.market_date

    # Step 4 first, because it is cheap: what the newest episode offers beyond the config.
    if ep.transcript_links and "feed_tag" not in cfg.get("transcript", []):
        res["offers"].append("feed has <podcast:transcript>: add feed_tag before whisper")
    notes_words = len(pod.html_to_text(ep.show_notes_html).split()) if ep.show_notes_html else 0
    if notes_words > 800 and "show_notes" not in cfg.get("transcript", []):
        res["offers"].append(f"show notes are {notes_words} words: a transcript may be pasted there")

    # Step 3: each configured transcript method, in order, on the newest selected episode.
    for method in cfg.get("transcript", []):
        try:
            if method == "feed_tag":
                url = pod.pick_transcript_link(ep)
                if not url:
                    res["methods"][method] = "no <podcast:transcript> link on the episode"
                    continue
                text = pod.clean_feed_transcript(_get(url).decode("utf-8", errors="replace"))
                res["methods"][method] = "ok" if text else "link fetched but empty after cleaning"
            elif method == "show_notes":
                marker = cfg.get("marker")
                if not marker:
                    res["methods"][method] = "no marker: configured in sources.yaml"
                    continue
                text = pod.transcript_from_show_notes(ep, marker)
                res["methods"][method] = "ok" if text else f"marker {marker!r} not found in the show notes"
            elif method == "whisper":
                if not ep.audio_url:
                    res["methods"][method] = "episode has no audio link"
                    continue
                why = _whisper_ready()
                if why:
                    res["methods"][method] = why
                    continue
                if not run_whisper:
                    # Ready but not run: counts as working for the page, marked so the CLI says so.
                    res["methods"][method] = "ready"
                    continue
                from portutils.ingestion.transcribe import transcribe_audio
                with tempfile.TemporaryDirectory() as tmp:
                    mp3 = pathlib.Path(tmp) / "episode.mp3"
                    mp3.write_bytes(_get(ep.audio_url))
                    text = transcribe_audio(mp3, model=WHISPER_SETTINGS.get("model", "small.en"),
                                            compute_type=WHISPER_SETTINGS.get("compute_type", "int8"),
                                            beam_size=int(WHISPER_SETTINGS.get("beam_size", 1)))
                res["methods"][method] = "ok" if text else "transcribed to empty text"
            else:
                res["methods"][method] = "unknown method"
        except Exception as exc:  # noqa: BLE001 — record and try the next method
            res["methods"][method] = f"error: {exc}"

    # The first method that works is the one ingest would use; later ones are still checked so
    # the report shows the fallbacks too. Decided AFTER the loop: the `continue`s above skip
    # anything at the end of an iteration (the first version missed "ready" Whisper that way).
    res["working_method"] = next((m for m, v in res["methods"].items() if v in ("ok", "ready")), "")
    res["ok"] = bool(res["working_method"])
    res["carries"] = ("Audio + transcript file" if ep.transcript_links
                      else "Audio + transcript in the notes" if res["methods"].get("show_notes") == "ok"
                      else "Audio only" if ep.audio_url else "No audio or transcript")
    if not res["ok"] and not res["error"]:
        # The last method listed is the fallback, so its reason is the one to act on.
        why = list(res["methods"].values())[-1] if res["methods"] else "no method set in sources.yaml"
        res["error"] = (f"Cannot be transcribed on this computer: {why}" if res["carries"] == "Audio only"
                        else f"No transcript could be read: {why}")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", action="append", choices=sorted(PODCAST_SOURCES),
                    help="source key from config/sources.yaml; repeatable (default: all)")
    ap.add_argument("--json", action="store_true", help="print one JSON list instead of the report")
    ap.add_argument("--whisper", action="store_true", help="actually transcribe one episode per whisper source")
    args = ap.parse_args()
    # Windows consoles default to cp1252, which turns the report's "·" into junk; UTF-8 keeps
    # the output readable there and changes nothing elsewhere.
    sys.stdout.reconfigure(encoding="utf-8")

    results = [check_source(k, run_whisper=args.whisper) for k in (args.source or list(PODCAST_SOURCES))]
    if args.json:
        print(json.dumps(results, indent=1))
        return
    # One block per source: the verdict line first, then the detail that explains it.
    for r in results:
        print(f"{'OK  ' if r['ok'] else 'FAIL'} {r['name']} [{r['key']}]")
        if r["episodes"]:
            print(f"     feed: {r['episodes']} episodes · selected {r['selected']} · new {r['new']} · "
                  f"on disk up to {r['on_disk_latest'] or 'none'}")
        if r["newest"]:
            print(f"     newest selected: {r['newest_date']}  {r['newest']}")
        for m, v in r["methods"].items():
            print(f"     {m:10} {v}")
        for o in r["offers"]:
            print(f"     offer: {o}")
        if r["error"]:
            print(f"     error: {r['error']}")
    print(f"\n{sum(r['ok'] for r in results)}/{len(results)} sources OK")


if __name__ == "__main__":
    main()
