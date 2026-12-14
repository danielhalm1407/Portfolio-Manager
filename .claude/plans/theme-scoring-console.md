# Theme scoring console: source × theme scores with supporting quotes

A page in the portfolio console where each source's stance on each theme is scored from −100 to +100. Every score is backed by quotes the user picked from the transcript or article. Clicking a score opens the evidence; hovering shows the summary and the best quote.

This is the step before [views-to-weights.md](views-to-weights.md). Most commentary is qualitative and rarely gives a return forecast, so the scores, not return numbers, are the first quantitative layer. Calibrating scores into returns or scenario weights is the later plan's job.

Status: **design, not started**.

## Why an interview, not a fully automatic scan

An LLM can propose scores, but the evidence has to be the user's. The page works like an interview over each new document:

1. Does this source speak to this theme at all?
2. Which way, and how strongly?
3. Which passages support it?
4. Over what horizon?

The model proposes an answer to each question, and the user accepts, edits or rejects it. Over time the accepted and edited scores become training and calibration data for the proposals.

## The score scale

Anchors, so that +35 means the same thing next month:

| Score | Meaning | Example from the 30 Nov – 11 Dec window |
|---|---|---|
| 0 | No view, or balanced | — |
| ±15 | Mentioned with a lean, no argument | A host's aside |
| ±35 | A clear directional view with a reason | Rieder: "the multiples on some of those semis are very, very reasonable" |
| ±60 | A strong view with a mechanism and numbers | MS Wilson: EPS +14% against −6% priced |
| ±80 | An explicit recommendation or trade | GS Mitchell: long the 5-year |
| ±100 | Maximum-conviction call | Wilson: "The fat pitch is here… It's go time" |

Each score also carries a **horizon** (≤3m, 3–12m, 1–3y, structural) and an **extraction confidence** (how sure the scorer is that the score reads the source correctly, not how confident the source is).

## Data model

Three layers, split by whether they may be public. The repo is public; transcripts are third-party copyright.

| Layer | Location | Tracked in git | Content |
|---|---|---|---|
| Documents | `data/raw/commentary/` | No | Transcripts and newsletters, written by the ingestion pipelines |
| Passages | `data/processed/commentary/passages/<doc>.jsonl` | No | Each document split into numbered passages with stable ids (document, index, character offsets) and a speaker |
| Scores | `data/processed/theme_scores/scores.jsonl` | Yes | One row per (document, source, theme): score, horizon, extraction confidence, summary in the user's words, ids of the supporting passages, status (`proposed` / `accepted` / `edited` / `rejected`), author (`model` / `user`), timestamps |

The tracked ledger holds **passage ids, not quote text**. The page rebuilds quotes from the local passages, so the public repo never carries transcript text. The ledger is append-only: an edit writes a new row that supersedes the old one, so the history of each judgement survives.

**Sources** are people, with their house attached ("Mike Wilson, Morgan Stanley"), because the views-to-weights merge works at house level while track records work at person level. Bloomberg transcripts label speakers only by number, so the page has a speaker-naming step: the model proposes "Speaker 3 = Rick Rieder" from the show notes and introductions, and the user confirms.

**Themes** come from [config/themes.yaml](../../config/themes.yaml), plus sub-themes. A score can attach to a theme or a sub-theme. Scores also need to reach themes the book does not hold (neoclouds, housing), so the plan needs a decision on adding a `research_only` flag to themes.yaml.

## The page

A new Dash page, `app/pages/scores.py`, at `/scores`. It reads and writes only through `app/console_data.py`, per the console's rule. Its layout:

- **Grid.** Rows are themes; columns are sources, grouped by house; each cell is a coloured chip (diverging scale, −100 red to +100 green) showing the score. The column on the right is the theme's consensus (see below), with a dispersion bar.
- **Hover.** The summary and the best supporting quote.
- **Click.** A side panel opens with:
  - a score slider and the horizon and confidence selectors;
  - the summary, editable;
  - the document's passages, with the proposed supporting ones ticked. The user ticks or unticks, can search within the document, and marks one passage as the best quote;
  - accept, edit and reject buttons, and the cell's history.
- **Queue.** A tab listing documents with unreviewed proposals, newest first. It is the interview's to-do list.
- **Filters.** Date window, house, horizon.

**Consensus per theme:** average within each house first, then a weighted mean across houses. The weights start equal and later come from track records. The page shows the number of houses behind each consensus, so ten Morgan Stanley pieces are visibly one voice.

## The proposal step

`src/pipelines/propose_scores.py` sends each new document's passages and the theme list to the Claude API. It asks for a JSON list of (source, theme, score, horizon, confidence, summary, supporting passage ids, best passage id).

Every returned passage id is checked against the stored passages, and any quote text must match a passage exactly. Proposals that fail the check are dropped, so the model cannot invent a quote.

The API key goes in `.env` and is read through `portutils.utils.config`. Without a key, the page still works: the user scores from blank cells.

## Files

| File | Role |
|---|---|
| `src/portutils/research/__init__.py` | New package |
| `src/portutils/research/passages.py` | Pure: split a document into passages, assign speakers, stable ids |
| `src/portutils/research/scores.py` | Pure: ledger rows, supersession, latest score per cell, consensus and dispersion |
| `src/pipelines/build_passages.py` | Writes passages for new documents |
| `src/pipelines/propose_scores.py` | Model proposals, quote verification, appends `proposed` rows |
| `config/score_rubric.yaml` | Scale anchors, horizons, consensus weights |
| `app/pages/scores.py` | The page |
| `app/console_data.py` | Readers and writers for passages and the ledger |
| `tests/test_scores.py` | Supersession, consensus, house merging, quote verification |

## Steps

| # | Step | Done when |
|---|---|---|
| 1 | Passages: splitter and pipeline | Every transcript in `data/raw/commentary/` has a passage file; ids are stable across reruns |
| 2 | Ledger: `scores.py` and its tests | Supersession, latest-per-cell and house-merged consensus pass the tests |
| 3 | Seed the ledger by hand | The tilts in `research/themes/` become `accepted` rows with passage ids, so the page has real data before any model call |
| 4 | The page: grid, hover, click panel | A score can be edited from the page and the edit appears as a new ledger row |
| 5 | Speaker naming | Bloomberg speakers can be named from the panel |
| 6 | Proposals | A new transcript gets proposals whose quotes all verify |
| 7 | Queue and filters | New documents appear in the queue; accepting all clears it |
| 8 | Hand-off | `views-to-weights` reads the ledger as its evidence rows |

## Open questions

- "Just like junior does it": the user referred to an existing tool or pattern to follow. It needs identifying before the page design is fixed.
- Whether research-only themes go into `config/themes.yaml` with a flag or into a separate file.
- Whether one passage can support several themes. It probably should, but that is to be confirmed.

## Progress Log

| Date | Step | Status | Note |
|---|---|---|---|
| 2026-12-14 | Plan | done | User asked for an interview-style scoring page before return forecasts |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-14 | Score −100 to +100 per source × theme, with anchored levels | Most commentary is qualitative; anchors keep scores comparable over time |
| 2026-12-14 | The tracked ledger stores passage ids, not quote text | Public repo; transcripts are third-party copyright |
| 2026-12-14 | The model proposes, the user decides; quotes must verify against stored passages | Evidence must be the user's, and quotes cannot be invented |
| 2026-12-14 | Append-only ledger with supersession | Every edit keeps its history; past judgements can be scored later |
