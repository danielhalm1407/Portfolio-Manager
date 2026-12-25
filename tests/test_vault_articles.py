"""Tests for the vault article import: telling quotations from summaries, and the duplicate rules."""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from portutils.ingestion import vault_articles as va  # noqa: E402
from portutils.ingestion.vault_transcripts import body_hash  # noqa: E402
from portutils.research.passages import split_passages  # noqa: E402

NOTE = """---
display_name: "Dollar: a strong year"
source_url: "https://www.reuters.com/markets/dollar-2026-12-24/"
summary: "One line."
checked_gmt: "2026-12-24 16:49:22"
access: body-read-through-credits
---

# Dollar: a strong year

Jane Doe · 24 December 2026 · [Reuters original](https://www.reuters.com/markets/dollar-2026-12-24/)

## Article summary

**A softer day.** The index slipped, which one trader called “noise”. ^dollar

## Source history

**24 December.** Read in Chrome, with no block id, so not evidence.

**Truce** · “a six-month extension” ^truce
"""


def test_blocks_keep_their_kind_and_id():
    a = va.parse_article(NOTE, "n.md")
    assert not a.error
    assert a.blocks == [
        (va.SUMMARY, "dollar", "A softer day. The index slipped, which one trader called “noise”."),
        (va.QUOTATION, "truce", "“a six-month extension”")]
    assert (a.author, a.date, a.complete) == ("Jane Doe", "2026-12-24", True)
    assert a.dest == "reuters/2026-12-24_dollar-a-strong-year.md"


def test_document_splits_into_labelled_passages():
    a = va.parse_article(NOTE, "n.md")
    doc = va.render(a)
    assert str(yaml.safe_load(doc.split("---", 2)[1])["published"]) == "2026-12-24"
    ps = split_passages(doc, "articles/reuters/x")
    assert [p.speaker for p in ps] == [va.SUMMARY, va.QUOTATION]
    assert "Read in Chrome" not in " ".join(p.text for p in ps)


def test_plan_statuses():
    a = va.parse_article(NOTE, "a.md")
    again = va.parse_article(NOTE, "b.md")
    assert [s for s, _ in va.plan([a, again], {}, set())] == ["copy", "duplicate"]
    assert va.plan([a], {a.url: body_hash(a.body)}, set())[0][0] == "have"
    assert va.plan([a], {a.url: "old"}, set())[0][0] == "changed"
    assert va.plan([a], {}, {a.dest.lower()})[0][0] == "collision"
    assert va.plan([va.parse_article("nothing", "c.md")], {}, set())[0][0] == "invalid"
