---
description: "Plan 09-03 design — scripted Gmail newsletter ingestion"
phase: 09-commentary-ingestion
type: Design
about: "Portfolio-Manager"
---

# Gmail newsletter ingestion, scripted

PAUL phase 9, milestone v0.3 (see [ROADMAP](../../ROADMAP.md)). Moved here from `.claude/plans/` on 2026-12-14; this copy is canonical.
**Use this when the user says "let's do the Gmail thing, scripted".** Until then, newsletters are pulled by hand through the Gmail connector in a Claude session and saved to `data/raw/commentary/newsletters/` (as on 2026-12-14). Linked from [theme-scoring-console.md](../17-theme-scoring-console/CONTEXT.md).

Status: **design, not started**.

## Goal

A pipeline, `src/pipelines/ingest_newsletters.py`, that runs unattended on the user's machine. It pulls new market newsletters from Gmail and writes each one as Markdown to `data/raw/commentary/newsletters/<source>/<date>_<slug>.md`, in the same format the podcast pipeline uses (front matter, then `## Body`), so `build_passages.py` and the perspectives page take them with no changes.

## Senders in scope (as of 2026-12-14)

| Newsletter | Sender | Cadence |
|---|---|---|
| Morning Bid Europe | morningbid@thomsonreuters.com | Weekday mornings |
| Trading Day (Jamie McGeever) | tradingday@thomsonreuters.com | Weekdays |
| The Week in Breakingviews | breakingviews@thomsonreuters.com | Saturdays |
| Artificial Intelligencer | reuters_ai@thomsonreuters.com | Wednesdays |
| Power Up | powerup@thomsonreuters.com | Twice weekly |
| Sustainable Finance | sustainablefinance@thomsonreuters.com | Weekly |
| Daily Briefing | dailybriefing@thomsonreuters.com | 5 days a week |
| The Week Ahead | weekahead@thomsonreuters.com | Mondays |
| FT newsletters (Unhedged etc.) | to be confirmed once subscribed | — |

Sign-up confirmations ("Are you ready for…", "Welcome to…") are skipped.

## Setup the user does once

1. **Gmail filter.** In Gmail settings, add a filter on the senders above that applies the label `pm-commentary`. The script reads only that label, so it never sees personal mail.
2. **Google Cloud project.** Enable the Gmail API, create an OAuth client of type "Desktop app", and download its `credentials.json`.
3. **Store the secret.** Put `credentials.json` outside the repo (or in a gitignored path) and point `.env` at it: `GMAIL_OAUTH_CLIENT_FILE=...` and `GMAIL_TOKEN_FILE=...`. Both are read through `portutils.utils.config`, never `os.getenv` in the pipeline.
4. **First run.** `python src/pipelines/ingest_newsletters.py --auth` opens a browser for consent. Request the **read-only** scope `https://www.googleapis.com/auth/gmail.readonly`. The refresh token lands in `GMAIL_TOKEN_FILE`; later runs need no browser.

Alternative, simpler but blunter: IMAP with a Google app password (requires 2-step verification). The plan prefers the API because the read-only scope cannot send or delete mail.

## The code

| File | Role |
|---|---|
| `config/sources.yaml` | New `newsletters:` block: source key, sender address, display name, skip-subject patterns |
| `src/portutils/ingestion/newsletters.py` | Pure: Gmail message JSON → (date, title, author, clean body text). Strips Reuters' table layout, tracking links (`newslink.reuters.com`), footers, unsubscribe blocks, and any line containing the user's email address |
| `src/pipelines/ingest_newsletters.py` | Side effects: OAuth, list messages under the label since the newest file on disk, fetch each, write Markdown, skip files that already exist |
| `pyproject.toml` | New optional extra `gmail = ["google-api-python-client", "google-auth-oauthlib"]` |
| `tests/test_newsletters.py` | Cleaning on saved sample bodies (kept out of git; tests skip when absent) |

## Rules carried over

- The written files are gitignored (`data/raw/commentary/`): the repo is public and the text is third-party copyright.
- Never write the user's email address into any file. Reuters bodies embed it in unsubscribe links; the cleaner must drop those lines.
- Append-only: an existing file is never rewritten.

## Progress Log

| Date | Step | Status | Note |
|---|---|---|---|
| 2026-12-14 | Plan | done | Two Reuters newsletters pulled by hand via the connector meanwhile |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-14 | Gmail API with read-only scope over IMAP | The scope cannot send or delete mail; no app password to manage |
| 2026-12-14 | Read one label (`pm-commentary`) only | The script never sees personal mail |
