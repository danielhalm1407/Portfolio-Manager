"""Vault article notes: turn an Obsidian Reuters note into a commentary document.

PURE BY DESIGN, like portutils.ingestion.vault_transcripts: text in, data out. The pipeline
(src/pipelines/import_vault_articles.py) does the reading and writing.

WHAT AN ARTICLE NOTE HOLDS
--------------------------
Not the article. Each note is made of blocks ending in an Obsidian block id ("^dollar"), of two
kinds that must never be confused:
  quotation   the block opens with a quotation mark: a few of Reuters' own words
  summary     the vault's paraphrase of a longer passage, written after a full read
Only some notes have summaries; the rest are one or two short quotations. The two kinds become two
speaker labels in the document, so a score's evidence always shows which kind it rests on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml

from portutils.ingestion.podcasts import Episode
from portutils.ingestion.vault_transcripts import body_hash

# Labels in the passage splitter's "Name: text" form, so each block carries its kind.
SUMMARY, QUOTATION = "Vault Summary", "Reuters Quotation"

_FRONT = re.compile(r"\A\ufeff?---[ \t]*\n(.*?)\n---[ \t]*\n", re.S)
# A block: one line that ends in " ^block-id".
_BLOCK = re.compile(r"^(?P<text>\S.*?)\s+\^(?P<id>[\w-]+)\s*$", re.M)
# "**Lead.** " or "**Poll** · " in front of a block's text.
_LEAD = re.compile(r"^\*\*(?P<lead>.+?)\*\*\s*(?:·\s*)?")
# Reuters puts the publication date at the end of the address: "...-2026-12-24/".
_URL_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})/?$")


@dataclass
class Article:
    """One vault article note."""
    path: str
    title: str = ""
    url: str = ""                       # the original address: the article's identity
    date: str = ""                      # publication date from the address, ISO
    author: str = ""
    version: str = ""                   # when the note's text was checked or captured
    complete: bool = False              # True when the article was read to its credits
    note: str = ""                      # the note's one-line summary
    blocks: list[tuple[str, str, str]] = field(default_factory=list)   # (kind, block id, text)
    error: str = ""

    @property
    def body(self) -> str:
        """The blocks as labelled paragraphs, each keeping its Obsidian block id."""
        return "\n\n".join(f"{kind}: {text} ^{bid}" for kind, bid, text in self.blocks)

    @property
    def dest(self) -> str:
        """'reuters/<date>_<slug>.md' under data/raw/commentary/articles/."""
        # The Episode class only for its slug rule, so every document is named the same way.
        slug = Episode("reuters", self.title, None, self.url).slug
        return f"reuters/{self.date}_{slug}.md"


def parse_article(text: str, path: str) -> Article:
    # ============================================================================
    # NOTE TEXT -> Article. A note that cannot be used comes back with `error` set.
    # ============================================================================
    text = text.replace("\r\n", "\n")
    m = _FRONT.match(text)
    try:
        meta = yaml.safe_load(m.group(1)) if m else None
    except yaml.YAMLError:
        meta = None
    if not isinstance(meta, dict):
        return Article(path, error="no readable front matter")
    rest = text[m.end():]

    url = str(meta.get("source_url") or "").strip()
    dated = _URL_DATE.search(url)
    art = Article(path, title=str(meta.get("display_name") or "").strip(), url=url,
                  date=dated.group(1) if dated else "", note=str(meta.get("summary") or "").strip(),
                  complete=meta.get("access") == "body-read-through-credits")

    # Byline: "Karen Brettell · 24 December 2026 · [Reuters original](...)". Excerpt notes start
    # that line with the link instead, and have no author.
    byline = next((ln for ln in rest.splitlines() if "[Reuters original]" in ln), "")
    if byline and not byline.startswith("["):
        art.author = byline.split(" · ", 1)[0].strip()
    captured = re.search(r"Captured on (.+)$", byline)
    art.version = str(meta.get("checked_gmt") or (captured.group(1).strip() if captured else ""))

    for b in _BLOCK.finditer(rest):
        lead = _LEAD.match(b["text"])
        words = b["text"][lead.end():].strip() if lead else b["text"].strip()
        if words.startswith("“"):
            # The lead is the vault's label for the quote, not Reuters' words: leave it out.
            art.blocks.append((QUOTATION, b["id"], words))
        else:
            art.blocks.append((SUMMARY, b["id"], (lead["lead"] + " " if lead else "") + words))

    missing = [n for n, v in (("title", art.title), ("source_url", url), ("date in the address", art.date)) if not v]
    if missing:
        art.error = "missing " + ", ".join(missing)
    elif not art.blocks:
        art.error = "no quotation or summary blocks"
    return art


def plan(notes: list[Article], existing: dict[str, str], taken: set[str]) -> list[tuple[str, Article]]:
    # ============================================================================
    # ONE (status, article) PER NOTE. `existing` maps an imported article's address
    # to its body hash; `taken` holds the imported file names.
    #   copy / have / invalid   as for transcripts
    #   changed     imported before, and the note's text has moved on: reported, not
    #               replaced, because existing scores quote the imported version
    #   duplicate   two notes for one address
    #   collision   another article already has the file name
    # ============================================================================
    out, seen = [], set()
    names = set(taken)
    for a in sorted(notes, key=lambda a: a.path):
        if a.error:
            status = "invalid"
        elif a.url in seen:
            status = "duplicate"
        elif a.url in existing:
            status = "have" if existing[a.url] == body_hash(a.body) else "changed"
        elif a.dest.lower() in names:
            status = "collision"
        else:
            status = "copy"
            names.add(a.dest.lower())
        seen.add(a.url)
        out.append((status, a))
    return out


def render(a: Article) -> str:
    # ============================================================================
    # Article -> the Markdown document. Same shape as a podcast file, so the passage
    # splitter, the scoring packs and the console read it without a special case.
    # `published` is a date with no time: the address gives the day only.
    # ============================================================================
    def q(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    front = ["---", "source: reuters", 'show: "Reuters"', f"title: {q(a.title)}", f"published: {a.date}",
             f"market_date: {a.date}", "duration_s: null", f"guid: {q(a.url)}", f"author: {q(a.author)}",
             f"version: {q(a.version)}", f"complete: {str(a.complete).lower()}", "transcript_method: vault_article",
             "imported_from: obsidian-vault", f"vault_path: {q(a.path)}", f"body_sha256: {body_hash(a.body)}", "---"]
    how = ("The article was read in full; the text below is the vault's summary of it plus short quotations."
           if a.complete else "Only short quotations were saved; the full article is not here.")
    by = f"Reuters article by {a.author}." if a.author else "Reuters article; no author recorded."
    return "\n".join(front) + (f"\n\n# {a.title}\n\n## Show notes\n\n{by} {how}\n\n{a.note}"
                               f"\n\n## Transcript\n\n{a.body}\n")
