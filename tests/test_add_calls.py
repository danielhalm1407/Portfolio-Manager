"""The Add calls page and its feed check: what a feed publishes, and why a show is greyed out.

No network: the RSS text is made up here and stands in for the download.
"""

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src" / "pipelines")]

import check_sources as cs  # noqa: E402

_RSS = """<?xml version="1.0"?><rss version="2.0" xmlns:podcast="https://podcastindex.org/namespace/1.0"
 xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>Show</title><item>
 <title>Episode one</title><guid>g1</guid><pubDate>Thu, 31 Dec 2026 10:00:00 GMT</pubDate>
 <description>{notes}</description><enclosure url="https://x.test/a.mp3" type="audio/mpeg" length="1"/>{extra}
 </item></channel></rss>"""
_TAG = '<podcast:transcript url="https://x.test/a.txt" type="text/plain"/>'


@pytest.fixture
def check(monkeypatch, tmp_path):
    def run(methods, notes="Short notes", extra="", ready=None):
        cfg = {"name": "Show", "feed_url": "https://x.test/rss", "transcript": methods,
               "select": {"mode": "latest", "count": 1}, "marker": "-- Transcript --"}
        monkeypatch.setattr(cs, "PODCAST_SOURCES", {"show": cfg})
        monkeypatch.setattr(cs, "OUT_DIR", tmp_path)
        monkeypatch.setattr(cs, "_whisper_ready", lambda: ready)
        feed = _RSS.format(notes=notes, extra=extra).encode()
        monkeypatch.setattr(cs, "_get", lambda url: feed if url.endswith("rss") else b"Hello there, this is the text.")
        return cs.check_source("show")
    return run


def test_audio_only_names_the_missing_tool(check):
    # Every audio-only show said "no transcript method works", which read as a broken feed (2027-01-02).
    res = check(["feed_tag", "whisper"], ready="ffmpeg is not installed")
    assert not res["ok"] and res["carries"] == "Audio only"
    assert res["error"] == "Cannot be transcribed on this computer: ffmpeg is not installed"


def test_audio_only_works_once_the_tools_are_there(check):
    res = check(["feed_tag", "whisper"])
    assert res["ok"] and res["working_method"] == "whisper" and res["carries"] == "Audio only"


def test_a_transcript_file_in_the_feed_is_named(check):
    res = check(["feed_tag", "whisper"], extra=_TAG, ready="ffmpeg is not installed")
    assert res["ok"] and res["working_method"] == "feed_tag" and res["carries"] == "Audio + transcript file"


def test_a_transcript_in_the_notes_is_named(check):
    res = check(["show_notes"], notes="Intro &lt;p&gt;-- Transcript --&lt;/p&gt; &lt;p&gt;The words spoken.&lt;/p&gt;")
    assert res["ok"] and res["carries"] == "Audio + transcript in the notes"


def test_a_feed_that_will_not_open_still_has_its_link(monkeypatch, check):
    check(["whisper"])

    def fail(_url):
        raise OSError("no route")
    monkeypatch.setattr(cs, "_get", fail)
    res = cs.check_source("show")
    assert res["error"].startswith("feed:") and res["feed_url"] == "https://x.test/rss"


@pytest.mark.parametrize("installed", [True, False])
def test_the_tick_box_says_what_scoring_needs(monkeypatch, installed):
    sys.path.insert(0, str(ROOT))
    importlib.import_module("app.main")     # registers the pages
    page = next(m for n, m in sys.modules.items() if n.endswith("add_calls") and hasattr(m, "layout"))
    monkeypatch.setattr(page.data, "claude_available", lambda: installed)

    def find(node, wanted):
        if getattr(node, "id", None) == wanted:
            return node
        kids = getattr(node, "children", None)
        for kid in kids if isinstance(kids, (list, tuple)) else [kids]:
            hit = find(kid, wanted) if kid is not None and not isinstance(kid, str) else None
            if hit is not None:
                return hit
        return None

    box = find(page.layout(), "addc-score")
    assert box.options[0]["disabled"] is not installed
    assert ("Install it" in box.options[0]["label"]) is not installed
