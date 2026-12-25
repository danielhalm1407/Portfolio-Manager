"""Vault transcripts: parse the Obsidian archive's TXT files and decide which ones to copy.

PURE BY DESIGN, like portutils.ingestion.podcasts: every function takes text that the pipeline
(src/pipelines/import_vault_transcripts.py) already read, and returns data. Nothing here touches
the disk, so the duplicate rules can be tested offline.

WHY IDENTITY IS (SOURCE, GUID) AND NOT THE FILE NAME
----------------------------------------------------
ingest_podcasts.py names a file by date + title slug, and a publisher can retitle an episode
after release. The GUID is the feed's own stable id, so it is what says "we already have this
one". The file NAME still matters, because it becomes the doc_id that the score ledger points at:
an imported call must land on exactly the name the feed pipeline would have given it, or a call
scored elsewhere (a cloud session) would look new and be scored twice.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

import yaml

from portutils.ingestion.podcasts import Episode, episode_markdown

# Front matter between two "---" lines. Anchored on whole lines, so a "---" inside a title or a
# URL can never end the block early.
_FRONT = re.compile(r"\A\ufeff?---[ \t]*\n(.*?)\n---[ \t]*\n", re.S)

# The heading that starts the transcript in Portfolio Manager files and in the vault's older
# snapshot of them. The vault's newer TXT files have no headings: the whole body is transcript.
_TRANSCRIPT_HEADING = re.compile(r"^## Transcript[ \t]*$", re.M)

# Every status plan_import can give a record. Only "copy" leads to a write; the rest are reported.
STATUSES = ("copy", "have", "changed", "collision", "duplicate", "unregistered", "invalid")


@dataclass
class TranscriptFile:
    """One transcript file, from the vault or from data/raw/commentary/podcasts/."""
    path: str                       # relative path, for reports only
    meta: dict = field(default_factory=dict)
    show_notes: str = ""
    body: str = ""                  # transcript text only, normalised
    error: str = ""                 # why the file cannot be used; "" when it can

    @property
    def key(self) -> tuple[str, str]:
        """(source, guid): the identity used for every duplicate check."""
        return str(self.meta.get("source") or ""), str(self.meta.get("guid") or "").strip()

    @property
    def body_hash(self) -> str:
        return body_hash(self.body)


@dataclass
class PlanItem:
    """What to do with one vault file."""
    status: str                     # one of STATUSES
    record: TranscriptFile
    dest: str = ""                  # "<source>/<date>_<slug>.md" under podcasts/
    detail: str = ""


def normalise_body(text: str) -> str:
    """Trimmed text with LF line endings: the form in which two transcripts are compared."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def body_hash(text: str) -> str:
    """SHA-256 of the normalised body, so an LF and a CRLF copy of one text match."""
    return hashlib.sha256(normalise_body(text).encode("utf-8")).hexdigest()


def parse_transcript(text: str, path: str) -> TranscriptFile:
    # ============================================================================
    # FILE TEXT -> TranscriptFile.
    # Reads all three layouts: the vault's new TXT (front matter, then transcript),
    # the vault's older TXT and Portfolio Manager's Markdown (front matter, title,
    # show notes, transcript). A file that cannot be used comes back with `error`
    # set rather than raising: one bad file must not hide the report on the others.
    # ============================================================================
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    m = _FRONT.match(text)
    if not m:
        return TranscriptFile(path, error="no front matter")
    try:
        meta = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return TranscriptFile(path, error="front matter is not valid YAML")
    if not isinstance(meta, dict):
        return TranscriptFile(path, error="front matter is not a mapping")

    # Split the transcript from the show notes. They are kept apart so that a difference in the
    # notes is never mistaken for a changed transcript.
    rest = text[m.end():]
    heading = _TRANSCRIPT_HEADING.search(rest)
    notes = ""
    if heading:
        before, body = rest[: heading.start()], rest[heading.end():]
        if "## Show notes" in before:
            notes = before.split("## Show notes", 1)[1].strip()
    else:
        body = rest
    rec = TranscriptFile(path, meta, notes, normalise_body(body))

    # Everything the destination file and the duplicate check depend on must be present.
    missing = [k for k in ("source", "guid", "title", "published") if not str(meta.get(k) or "").strip()]
    if missing:
        rec.error = "missing " + ", ".join(missing)
    elif not rec.body:
        rec.error = "empty transcript"
    else:
        try:
            if _published(meta).tzinfo is None:
                rec.error = "published time has no timezone"
        except ValueError:
            rec.error = "published time is not ISO format"
    return rec


def _published(meta: dict) -> datetime:
    # YAML already turns an unquoted timestamp into a datetime; the vault quotes its own.
    value = meta["published"]
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def to_episode(rec: TranscriptFile) -> Episode:
    """The record as a feed Episode, so its market date and slug come from the feed pipeline's code."""
    duration = rec.meta.get("duration_s")
    return Episode(
        source=str(rec.meta["source"]),
        title=str(rec.meta["title"]).strip(),
        published=_published(rec.meta),
        guid=str(rec.meta["guid"]).strip(),
        audio_url=str(rec.meta.get("audio_url") or ""),
        duration_s=int(duration) if duration is not None else None,
    )


def dest_for(rec: TranscriptFile) -> str:
    """Where the record belongs under podcasts/: the name ingest_podcasts.py would have used."""
    ep = to_episode(rec)
    return f"{ep.source}/{ep.market_date}_{ep.slug}.md"


def plan_import(vault: list[TranscriptFile], existing: list[TranscriptFile],
                registered: set[str]) -> list[PlanItem]:
    # ============================================================================
    # ONE DECISION PER VAULT FILE. Reads nothing and writes nothing.
    #   invalid       the file cannot be used (see TranscriptFile.error)
    #   unregistered  its source is not in config/sources.yaml
    #   duplicate     another vault file has the same source and GUID; the first
    #                 in path order is kept when the bodies match, and NEITHER is
    #                 copied when they differ, because code cannot say which is right
    #   have          already imported, same transcript
    #   changed       already imported, different transcript: reported, never replaced
    #   collision     its file name is taken by a different episode
    #   copy          missing: safe to write
    # ============================================================================
    have = {r.key: r for r in existing if not r.error}
    # Names compare case-insensitively: Windows would treat the two spellings as one file. A
    # damaged destination file still occupies its name, so files with errors are included here.
    taken = {r.path.lower() for r in existing}

    # Which GUIDs appear in more than one vault file, and whether those copies agree.
    bodies: dict[tuple[str, str], set[str]] = {}
    for r in vault:
        if not r.error:
            bodies.setdefault(r.key, set()).add(r.body_hash)
    # Names wanted by more than one NEW episode; neither can claim the name safely.
    wanted = Counter(dest.lower() for dest in {
        r.key: dest_for(r) for r in vault if not r.error and r.key not in have}.values())

    items, seen = [], set()
    for r in sorted(vault, key=lambda r: r.path):
        if r.error:
            items.append(PlanItem("invalid", r, detail=r.error))
            continue
        dest = dest_for(r)
        if r.meta["source"] not in registered:
            items.append(PlanItem("unregistered", r, dest, f"{r.meta['source']} is not in config/sources.yaml"))
        elif len(bodies[r.key]) > 1:
            items.append(PlanItem("duplicate", r, dest, "vault copies of this episode differ"))
        elif r.key in seen:
            items.append(PlanItem("duplicate", r, dest, "same episode and text as an earlier vault file"))
        elif r.key in have:
            old = have[r.key]
            same = old.body_hash == r.body_hash
            items.append(PlanItem("have" if same else "changed", r, old.path,
                                  "" if same else "transcript differs from the imported copy"))
        elif dest.lower() in taken or wanted[dest.lower()] > 1:
            items.append(PlanItem("collision", r, dest, "file name belongs to another episode"))
        else:
            items.append(PlanItem("copy", r, dest))
        seen.add(r.key)
    return items


def render(rec: TranscriptFile, show_name: str) -> str:
    # ============================================================================
    # RECORD -> THE MARKDOWN FILE TO WRITE, in the feed pipeline's own format.
    # `provenance` says where the text came from and when it was fetched, which the
    # feed pipeline does not need because it is its own source.
    # ============================================================================
    provenance = {"imported_from": "obsidian-vault", "vault_path": rec.path, "body_sha256": rec.body_hash}
    for key in ("episode_url", "transcript_url", "feed", "fetched", "text_fetched"):
        if rec.meta.get(key):
            provenance[key] = str(rec.meta[key])
    return episode_markdown(to_episode(rec), show_name, rec.body,
                            str(rec.meta.get("transcript_method") or "unknown"),
                            rec.show_notes, provenance=provenance)
