"""Split a commentary document into numbered passages with stable ids.

WHY PASSAGES
------------
A score on the perspectives page is backed by quotes, and the public repo must not carry
third-party transcript text. So the tracked ledger stores passage IDS, and the page rebuilds the
quote from the local passage file. That only works if the same document always splits into the
same passages: the split here is deterministic, depends only on the document's text, and numbers
passages in order.

THE SPLIT
---------
The body (everything under "## Transcript" or "## Body") is cut at blank lines. Three transcript
styles arrive:
  * Omny feed transcripts (Bloomberg): one paragraph per speaker turn, "Speaker 3: ...".
  * Show-notes transcripts (Morgan Stanley): one paragraph per turn, "Matthew Hornbach: ...".
  * Whisper transcripts (Goldman Sachs): one short segment per line, no blank lines, no names.
Very short paragraphs ("Thank you.") make useless quotes, so consecutive paragraphs from the same
speaker are merged until a passage reaches MIN_WORDS. Whisper's line-per-segment output is
treated as one paragraph per line and merged the same way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

# A passage shorter than this is merged with the next one from the same speaker. 40 words is
# about two sentences: long enough to stand alone as a quote, short enough to point at one claim.
MIN_WORDS = 40

# "Speaker 3: text" or "Matthew Hornbach: text". The name part is capped at five words so a
# sentence that happens to contain a colon ("The reason is simple: ...") is not read as a name.
_SPEAKER = re.compile(r"^((?:Speaker \d+)|(?:[A-Z][\w.'’-]*(?: [A-Z][\w.'’-]*){0,4})):\s+(.*)$", re.S)

# The headings the ingestion pipelines write before the body text.
_BODY_HEADINGS = ("## Transcript", "## Body")


@dataclass
class Passage:
    """One quotable unit of a document."""
    passage_id: str     # "<doc_id>#p007" — stable as long as the document text is unchanged
    doc_id: str         # path under data/raw/commentary/ without ".md"
    index: int
    speaker: str        # "Speaker 3", "Mike Wilson", or "" when the transcript has no labels
    text: str


def doc_id_for(rel_path: str) -> str:
    """Document id from a path relative to data/raw/commentary/: the path without '.md'."""
    p = PurePosixPath(rel_path.replace("\\", "/"))
    return str(p.with_suffix(""))


def _body(markdown: str) -> str:
    """The text under the first body heading, or the whole document if there is none."""
    for heading in _BODY_HEADINGS:
        idx = markdown.find(heading)
        if idx >= 0:
            return markdown[idx + len(heading):]
    return markdown


def _paragraphs(body: str) -> list[str]:
    # ============================================================================
    # BODY -> RAW PARAGRAPHS.
    # Blank-line separated text is split on blank lines. A body with no blank lines
    # at all (Whisper output) is split per line instead, so each segment becomes a
    # paragraph that the merge step below can join back into readable passages.
    # ============================================================================
    body = body.strip()
    if not body:
        return []
    if "\n\n" in body:
        parts = re.split(r"\n\s*\n", body)
    else:
        parts = body.splitlines()
    # Collapse internal line breaks: a passage is one line of text on the page.
    return [" ".join(p.split()) for p in parts if p.strip()]


def split_passages(markdown: str, doc_id: str) -> list[Passage]:
    # ============================================================================
    # DOCUMENT -> PASSAGES.
    # Called once per document by src/pipelines/build_passages.py. Merges short
    # paragraphs from the same speaker until each passage has MIN_WORDS words.
    # A speaker change always starts a new passage, so a quote never mixes voices.
    # ============================================================================
    passages: list[Passage] = []
    cur_speaker, cur_parts = None, []

    def flush():
        # Emit the accumulated paragraphs as one passage, numbered in order.
        nonlocal cur_parts
        if cur_parts:
            idx = len(passages)
            passages.append(Passage(
                passage_id=f"{doc_id}#p{idx:03d}",
                doc_id=doc_id,
                index=idx,
                speaker=cur_speaker or "",
                text=" ".join(cur_parts),
            ))
        cur_parts = []

    for para in _paragraphs(_body(markdown)):
        m = _SPEAKER.match(para)
        # A labelled paragraph names its speaker; an unlabelled one continues the current speaker
        # (show notes often split one person's turn into several paragraphs).
        speaker = m.group(1) if m else cur_speaker
        text = m.group(2) if m else para
        if speaker != cur_speaker:
            flush()
            cur_speaker = speaker
        cur_parts.append(text)
        # Long enough to stand alone: close it so passages stay pointed at one claim.
        if sum(len(p.split()) for p in cur_parts) >= MIN_WORDS:
            flush()
    flush()
    return passages


def normalise(text: str) -> str:
    """Whitespace- and quote-normalised text, for matching a quote against passages."""
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return " ".join(text.split()).lower()


def find_quote(passages: list[Passage], quote: str) -> tuple[Passage, int, int] | None:
    """(passage, start, end) of `quote` inside the first passage containing it, or None.

    The offsets index the passage's own text. normalise() only swaps curly quotes for straight
    ones (same length) and lowercases, and passage text is already whitespace-collapsed, so an
    offset in the normalised text is the same offset in the original. Storing offsets lets the
    tracked ledger point at the exact words without carrying the words themselves.
    """
    q = normalise(quote)
    for p in passages:
        i = normalise(p.text).find(q)
        if i >= 0:
            return p, i, i + len(q)
    return None


def find_passage(passages: list[Passage], quote: str) -> Passage | None:
    """The first passage containing `quote` (normalised), or None.

    Used to verify that a quote — typed by hand or proposed by a model — really is in the
    document. A quote that matches nothing is rejected, never stored.
    """
    q = normalise(quote)
    for p in passages:
        if q in normalise(p.text):
            return p
    return None
