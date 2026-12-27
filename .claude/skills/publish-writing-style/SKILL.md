---
name: publish-writing-style
description: Write in Daniel's own published-page voice. Use automatically whenever writing, rewriting, editing or reviewing front-facing prose in Portfolio-Manager that ends up on the published site — the write-ups in research/put_option_hedging/*.md, the hub pages in research/site/*.md, the repo README.md, page titles, section headings, card blurbs, figure lead-ins, chart and axis titles, page header/footer notes in the pipelines that build docs/ — and whenever the user asks to write "in my style", "in my voice", or to tidy the language of a page. Not for code comments, commit messages, plans or chat replies.
---

# Publish writing style

Prose that will be published on the site must read as if Daniel wrote it. The style itself lives in
[STYLE.md](STYLE.md), built from their own edits; this file says how to apply it.

## Before writing

1. Read [STYLE.md](STYLE.md) in full. It is short on purpose, and every rule in it came from text
   Daniel wrote or a correction they made.
2. Find the most recent wording Daniel chose for the file you are about to edit. They protect their
   own edits with git commits rather than markers, so their last committed wording is approved text:
   - `git log -p -3 -- <file>` shows recent changes to it; a commit WITHOUT a
     `Co-Authored-By: Claude` trailer, or one whose subject says "hand edits", is theirs.
   - `git diff -- <file>` shows anything they have changed and not yet committed. Treat it as theirs.
   Keep that wording. Change it only where the request requires, and if a number inside it has
   gone stale, say so in chat rather than rewording their sentence.
3. If the file contains `<!-- user:start -->` / `<!-- user:end -->` blocks (an older convention),
   never edit inside them.

## While writing

- Apply STYLE.md's rules for the element in hand: a page title, a section heading, a hub card blurb,
  body prose and a figure lead-in each have their own pattern there.
- Match the register of the surrounding paragraphs in the same file before matching the general
  guide. A page's own voice wins when the two disagree; note the disagreement for the
  `learn-writing-style` skill.
- Sharp before elegant, elegant before plain: cut every word that carries nothing, but where one
  well-chosen phrase replaces a clumsy clause, use it. Never pad to sound formal.

## Committing beside Daniel's hand edits

Commit only when Daniel asks. When a file holds both their edits and yours, keep them in separate commits, in this order, so that each can be read or undone on its own:

1. **Daniel's edits alone,** exactly as they wrote them, before you edit the file. Put "hand edits" in the subject and leave out the `Co-Authored-By: Claude` trailer, as `learn-writing-style` uses both to recognise their writing.
2. **Your other changes.**
3. **Any change to Daniel's own wording,** only where you feel it is really needed. Give the reason in the commit message, and show the old and new wording in the reply.

If your own uncommitted edits are already in a file that Daniel wants to edit by hand, offer to commit yours first, so that the two do not mix. A pull request is not needed to see the diff: `git show <hash> --word-diff` shows it locally. If one is opened, keep the commits separate and do not squash them when merging.

## After writing

- Re-read each changed paragraph against the STYLE.md checklist at the bottom of that file.
- Rebuild the page with its command (table in STYLE.md) so the published HTML matches.
- In the reply, name the sections whose wording changed, so Daniel can review them with
  `git diff` before committing.
