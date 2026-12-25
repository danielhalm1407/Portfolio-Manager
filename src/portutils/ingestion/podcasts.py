"""Podcast feeds — parse an RSS feed, pick episodes, and turn transcripts into clean text.

PURE BY DESIGN. Nothing here touches the network or the disk: every function takes bytes or
text that the pipeline (src/pipelines/ingest_podcasts.py) already fetched, and returns data.
That keeps the selection rules and the text cleaning testable offline against a saved feed,
and keeps side effects in pipelines/ (src/CLAUDE.md).

WHAT AN RSS FEED GIVES US
-------------------------
A podcast feed is an XML file listing episodes. Each <item> carries a title, publish date,
duration, a stable <guid>, the show notes, and an <enclosure> linking to the MP3. The audio is
linked, never embedded. Some hosts add a <podcast:transcript> link (Podcasting 2.0); some
publishers paste the transcript into the show notes. Which of those a show offers decides how
cheaply we can get its text — see config/sources.yaml for the per-show method order.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

# XML namespaces used by podcast feeds. ElementTree needs the full URI in braces.
_ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
_PODCAST = "{https://podcastindex.org/namespace/1.0}"
_CONTENT = "{http://purl.org/rss/1.0/modules/content/}"

# Market days are New York days. A 21:30 UTC Fed special and a 14:30 UTC pre-open show are
# the same session, and grouping on the UTC date would split late-evening items wrongly.
_EASTERN = ZoneInfo("America/New_York")


@dataclass
class Episode:
    """One feed item, reduced to what the pipeline needs."""
    source: str                  # key in config/sources.yaml, e.g. "bloomberg_surveillance"
    title: str
    published: datetime          # timezone-aware, as the feed states it
    guid: str                    # stable id: the dedupe key across runs
    audio_url: str = ""
    duration_s: int | None = None
    show_notes_html: str = ""
    # Transcript links from <podcast:transcript>, as (mime type, url) pairs in feed order.
    transcript_links: list[tuple[str, str]] = field(default_factory=list)

    @property
    def market_date(self) -> str:
        """The US-Eastern calendar date, ISO format — the date the episode belongs to."""
        return self.published.astimezone(_EASTERN).date().isoformat()

    @property
    def slug(self) -> str:
        """A filesystem-safe short name built from the title."""
        s = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        return s[:70].rstrip("-") or "episode"


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_feed(xml_bytes: bytes, source: str) -> list[Episode]:
    # ============================================================================
    # FEED -> EPISODES.
    # Called once per source per run with the raw feed bytes. Returns episodes
    # newest first (the order every feed we use already has, re-sorted here so the
    # selection rules never depend on a publisher's ordering).
    # ============================================================================
    root = ET.fromstring(xml_bytes)
    episodes: list[Episode] = []
    for item in root.iter("item"):
        # pubDate is RFC 822 ("Fri, 11 Dec 2026 05:00:00 -0000"); an item without one cannot
        # be placed in time, so it can never be selected — skip rather than guess.
        raw_date = item.findtext("pubDate")
        if not raw_date:
            continue
        published = parsedate_to_datetime(raw_date.strip())
        # RFC 2822 reads a "-0000" offset as "timezone unknown" and returns a NAIVE datetime
        # (Art19 and Megaphone both write it). Naive times would later be converted from the
        # machine's local zone, so the same feed could land on different dates on different
        # machines. Feeds mean UTC by it in practice, so pin it.
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)

        # The enclosure is the audio file. Only needed by the whisper fallback.
        enc = item.find("enclosure")
        audio_url = enc.attrib.get("url", "") if enc is not None else ""

        # itunes:duration is seconds in our feeds, but the spec also allows HH:MM:SS.
        duration_s = _parse_duration(item.findtext(f"{_ITUNES}duration"))

        # content:encoded holds the full HTML show notes where present; <description> is the
        # fallback and is the same text in the feeds we read.
        notes = item.findtext(f"{_CONTENT}encoded") or item.findtext("description") or ""

        links = [
            (t.attrib.get("type", ""), t.attrib.get("url", ""))
            for t in item.findall(f"{_PODCAST}transcript")
            if t.attrib.get("url")
        ]

        episodes.append(Episode(
            source=source,
            # Bloomberg titles sometimes carry a stray leading space; normalise it away so the
            # tv_prefix match is exact.
            title=(item.findtext("title") or "").strip(),
            published=published,
            guid=(item.findtext("guid") or audio_url or raw_date).strip(),
            audio_url=audio_url,
            duration_s=duration_s,
            show_notes_html=notes,
            transcript_links=links,
        ))
    episodes.sort(key=lambda e: e.published, reverse=True)
    return episodes


def _parse_duration(raw: str | None) -> int | None:
    """itunes:duration as whole seconds, accepting '735' or '00:12:15'."""
    if not raw:
        return None
    raw = raw.strip()
    try:
        parts = [int(p) for p in raw.split(":")]
    except ValueError:
        return None
    # Fold H:M:S (or M:S) into seconds, left to right.
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------

def select_episodes(episodes: list[Episode], rule: dict) -> list[Episode]:
    # ============================================================================
    # APPLY A SOURCE'S `select:` RULE (config/sources.yaml).
    # Returns the chosen episodes newest first. Unknown modes raise, because a
    # silently empty selection would look like "nothing new today".
    # ============================================================================
    excluded = tuple(rule.get("exclude_title_prefixes") or ())
    # Exclusions apply before either mode, so an excluded show can never fill a slot.
    pool = [e for e in episodes if not (excluded and e.title.startswith(excluded))]

    mode = rule.get("mode", "latest")
    if mode == "latest":
        return pool[: int(rule.get("count", 1))]

    if mode == "daily_pair":
        tv_prefix = rule["tv_prefix"]
        days = int(rule.get("days", 1))
        # Group by New York date, preserving newest-first order of the dates.
        by_day: dict[str, list[Episode]] = {}
        for e in pool:
            by_day.setdefault(e.market_date, []).append(e)
        chosen: list[Episode] = []
        taken_days = 0
        for day, items in by_day.items():
            # Only days with a TV edition count: weekends and holidays carry specials, not the
            # daily pair, and should not use up one of the `days`.
            tv = [e for e in items if e.title.startswith(tv_prefix)]
            if not tv:
                continue
            # The radio edition is the EARLIEST non-TV item that day — it airs before the open.
            # Later same-day items (Fed reactions, interviews) are specials and are skipped.
            others = sorted((e for e in items if not e.title.startswith(tv_prefix)),
                            key=lambda e: e.published)
            # Newest first within the day: TV (afternoon) then radio (morning).
            chosen.append(tv[0])
            if others:
                chosen.append(others[0])
            taken_days += 1
            if taken_days >= days:
                break
        return chosen

    raise ValueError(f"unknown select mode {mode!r}")


# ---------------------------------------------------------------------------
# Transcript text
# ---------------------------------------------------------------------------

def pick_transcript_link(ep: Episode) -> str | None:
    """The best <podcast:transcript> URL: plain text first, then subtitles.

    Plain text from Omny is speaker-labelled and needs the least cleaning; SRT/VTT are cue
    files whose timing lines we would only strip again.
    """
    for wanted in ("text/plain", "text/vtt", "application/srt", "application/x-subrip"):
        for mime, url in ep.transcript_links:
            if mime == wanted:
                return url
    # Unknown type but a link exists: still worth trying.
    return ep.transcript_links[0][1] if ep.transcript_links else None


# A timestamp line in Omny's TextWithTimestamps format ("00:12:34"), or an SRT/VTT cue line.
_TS_LINE = re.compile(r"^\s*(\d{1,2}:)?\d{1,2}:\d{2}([.,]\d+)?(\s*-->.*)?\s*$")


def clean_feed_transcript(text: str) -> str:
    # ============================================================================
    # FEED TRANSCRIPT -> PLAIN TEXT.
    # Strips timestamps, cue numbers and the WEBVTT header, keeping speaker-labelled
    # paragraphs ("Speaker 2: ..."). Timestamps add nothing to theme extraction and
    # roughly a tenth of the tokens.
    # ============================================================================
    out: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        # Skip blank lines, the VTT header, bare SRT cue numbers and timestamp lines.
        if not s or s == "WEBVTT" or s.isdigit() or _TS_LINE.match(s):
            continue
        out.append(s)
    return "\n\n".join(out)


class _TextExtractor(HTMLParser):
    """Minimal HTML -> text: paragraph and line breaks become newlines, tags drop."""

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "div", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("p", "div", "li"):
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def html_to_text(fragment: str) -> str:
    """Show-notes HTML as plain text with one blank line between paragraphs."""
    parser = _TextExtractor()
    parser.feed(fragment)
    text = html.unescape("".join(parser.parts)).replace("\xa0", " ")
    # Collapse runs of blank lines left by empty <p><br></p> spacers.
    lines = [ln.strip() for ln in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def transcript_from_show_notes(ep: Episode, marker: str) -> str | None:
    """The text after `marker` in the show notes, or None if the marker is absent.

    Morgan Stanley's notes are a one-paragraph summary, a 'Read more' line, the marker, then
    the full transcript with speaker names in bold.
    """
    text = html_to_text(ep.show_notes_html)
    idx = text.find(marker)
    if idx < 0:
        return None
    body = text[idx + len(marker):].strip()
    return body or None


def show_notes_summary(ep: Episode, marker: str | None = None) -> str:
    """The show notes as text, cut at the transcript marker if one is configured."""
    text = html_to_text(ep.show_notes_html)
    if marker and marker in text:
        text = text[: text.find(marker)].strip()
    return text


def episode_markdown(ep: Episode, source_name: str, transcript: str, method: str,
                     summary: str, provenance: dict[str, str] | None = None) -> str:
    # ============================================================================
    # ONE EPISODE -> THE MARKDOWN FILE THE PIPELINE WRITES.
    # YAML front matter first, so theme_scan can read the metadata without parsing
    # prose, then the show-notes summary, then the transcript.
    # ============================================================================
    # Titles can contain quotes and colons; json-style double-quoting with escapes keeps the
    # front matter valid YAML.
    def q(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    front = [
        "---",
        f"source: {ep.source}",
        f"show: {q(source_name)}",
        f"title: {q(ep.title)}",
        f"published: {ep.published.isoformat()}",
        f"market_date: {ep.market_date}",
        f"duration_s: {ep.duration_s if ep.duration_s is not None else 'null'}",
        f"guid: {q(ep.guid)}",
        f"audio_url: {q(ep.audio_url)}",
        f"transcript_method: {method}",
    ]
    # Extra lines for text that did not come straight from the feed (the vault import records
    # where it was copied from). None for a feed episode, whose file is then unchanged.
    front += [f"{key}: {q(value)}" for key, value in (provenance or {}).items()]
    front.append("---")
    return "\n".join(front) + (
        f"\n\n# {ep.title}\n\n## Show notes\n\n{summary or '_None._'}"
        f"\n\n## Transcript\n\n{transcript}\n"
    )
