---
description: "Phase 17 scoping doc — theme scoring console, with its progress log and decisions"
phase: 17-theme-scoring-console
type: Context
about: "Portfolio-Manager"
---

# Theme scoring console: source × theme scores with supporting quotes

PAUL phase 17, milestone v0.3 (see [ROADMAP](../../ROADMAP.md)). Moved here from `.claude/plans/` on 2026-12-14; this copy is canonical.
A page in the portfolio console where each source's stance on each theme is scored from −100 to +100. Every score is backed by quotes the user picked from the transcript or article. Clicking a score opens the evidence; hovering shows the summary and the best quote.

This is the step before [views-to-weights.md](../18-views-to-weights/CONTEXT.md). Most commentary is qualitative and rarely gives a return forecast, so the scores, not return numbers, are the first quantitative layer. Calibrating scores into returns or scenario weights is the later plan's job.

Status: **steps 1–3 done, step 4 read-only** (2026-12-14). The page is live at `/themes` in the console.

Scripted Gmail ingestion has its own plan: [gmail-newsletter-ingestion.md](../09-commentary-ingestion/09-03-gmail-design.md).

The page specification (what each page stores, how it looks, when each sidebar appears) is [app/research_pages.md](../../../app/research_pages.md).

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

**Sources** are people, with their house attached ("Mike Wilson, Morgan Stanley"). Different speakers are different opinions even within one firm (user, 2026-12-14), so columns and consensus work at person level, never merged by house. Bloomberg transcripts label speakers only by number, so the page has a speaker-naming step: the model proposes "Speaker 3 = Rick Rieder" from the show notes and introductions, and the user confirms.

**Themes** come from [config/themes.yaml](../../../config/themes.yaml), plus sub-themes. A score can attach to a theme or a sub-theme. Scores also need to reach themes the book does not hold (neoclouds, housing), so the plan needs a decision on adding a `research_only` flag to themes.yaml.

## The page

A Dash page, `app/pages/themes.py`, at `/themes` (it replaced the placeholder Themes tab). It reads and writes only through `app/console_data.py`, per the console's rule. Its layout:

- **Grid.** Rows are themes; columns are sources, grouped by house; each cell is a coloured chip (diverging scale, −100 red to +100 green) showing the score. The column on the right is the theme's consensus (see below), with a dispersion bar.
- **Hover.** The summary and the best supporting quote.
- **Click.** A side panel opens with:
  - a score slider and the horizon and confidence selectors;
  - the summary, editable;
  - the document's passages, with the proposed supporting ones ticked. The user ticks or unticks, can search within the document, and marks one passage as the best quote;
  - accept, edit and reject buttons, and the cell's history.
- **Queue.** A tab listing documents with unreviewed proposals, newest first. It is the interview's to-do list.
- **Filters.** Date window, house, horizon.

**Consensus per theme:** a weighted mean across commentators, one weight per person. The weights start equal and later come from each person's track record. Repeat appearances by the same person (Wilson on 30 Nov and 7 Dec) are separate columns; the consensus uses each person's latest view.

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
| `src/pipelines/ingest_podcasts.py` | `--days` / `--count` backfill overrides (24 Nov – 8 Dec Surveillance backfilled 2026-12-14) |
| `config/score_rubric.yaml` | Scale anchors, horizons, consensus weights |
| `app/pages/themes.py`, `app/assets/perspectives.css`, `app/assets/perspectives.js` | The page, its styles, and the hover box |
| `config/research_themes.yaml` | Rows: themes and sub-themes, including research-only ones (housing, neoclouds, the dollar) |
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

- Answered 2026-12-14: "like Junior" means Junior.ai, an interview and call tracking platform. The design follows its pattern: question sidebar, interviewee dropdown, response, justification, sources with "View source →".
- Speaker naming for hosts and unscored guests (Bloomberg "Speaker 2" stays unnamed until a score quotes them).
- Whether one passage can support several themes. It probably should, but that is to be confirmed.

## Planned: Bayesian best estimates

The frequency charts are the first step. The next is a posterior distribution of the best-estimate future return for each question, built from the answers rather than just plotted from them. Maths and options: [views-to-weights-maths.md](../18-views-to-weights/MATHS.md) (closed form) and [views-to-weights-macro-state.md](../19-macro-state/CONTEXT.md) (scenarios).

- **Closed form first.** Treat each answer's implied interval as a normal view on the question's expected return: the interval mid as q, its half-width (from extraction confidence) plus a per-commentator noise as ω. Prior: the market-implied or long-run return for the exposure. Posterior: precision-weighted, exactly as in the maths note.
- **Non-closed form where the answers are bimodal or skewed.** A mixture prior over the bear / base / bull scenarios with weights updated by each view's likelihood (still closed form per component), or a sampled posterior (MCMC) when per-commentator reliabilities are learned jointly.
- **Display:** the posterior density laid over the implied-return histogram in the sidebar, with its mean and 10th–90th percentile band as the question's "best estimate".
- **Needs first:** price-target conversion (levels and yields into returns, using the price store on the call date), so most answers carry comparable return units.

## Progress Log

| Date | Step | Status | Note |
|---|---|---|---|
| 2026-12-14 | Plan | done | User asked for an interview-style scoring page before return forecasts |
| 2026-12-14 | 1. Passages | done | `build_passages.py`: 40 documents, 4,051 passages |
| 2026-12-14 | 2. Ledger | done | `portutils.research.scores`; tests in `tests/test_research_scores.py` |
| 2026-12-14 | 3. Seed | done | 72 hand-scored rows from 20 documents (30 Nov – 14 Dec); every quote verified, stored as passage ids plus character offsets |
| 2026-12-14 | 4. Page | done | Grid, expandable themes, per-row filter, hover quote |
| 2026-12-14 | 4b. Junior-style sidebar | done | Question at the top, interviewee dropdown, Response / Justification / Sources; the gear selects sources (tick to keep, "+ Add as source" in the call), Save appends an `edited` ledger row |
| 2026-12-14 | 4c. View source | done | From the hover box or a source card: the full call slides in beside the sidebar, scrolled to the passage with the quote marked |
| 2026-12-14 | 4d. Calls tracker | done | `/calls`: one row per call, expandable into speakers (name, role, company, time ET, segments, scores); `/call?doc=` shows the cleaned transcript with cited passages tagged. Roles from `config/commentators.yaml` and parsed show notes |
| 2026-12-14 | Restyle | done | Table white (empty boxes white, chips only where scored); navy-blue surround matching the console |
| 2026-12-14 | Junior layout, transposed | done | Grid full-bleed under the nav; Summary block (Overall, Bear, Base, Bull, stated numbers); sidebar tabs Summary / Interviewee with ↑ ↓, searchable dropdown, Approve, Approve all, flag, quote bank, distribution; call view docked far right; Calls page with search and grouping; Call page with "only their sections" |
| 2026-12-14 | Spec | done | `app/research_pages.md` |
| 2026-12-14 | Frequency charts | done | Summary tab: score histogram with a confidence-weighted KDE; implied-return histogram + KDE where experts stated return numbers |
| 2026-12-14 | Bayesian updating | planned | Turn the implied-return intervals into a posterior distribution of best-estimate returns per question; see "Planned: Bayesian best estimates" below |
| 2026-12-14 | PAUL | done | Plan moved into PAUL as Phase 17; steps map to plans 17-01 … 17-07 in the roadmap |
| 2026-12-14 | Offline playground (17-04) | done | `export_perspectives_html.py` bakes ledger, taxonomy and passages into one self-contained HTML file (`data/processed/commentary/`, gitignored): grid, case rows, sidebar with charts, re-score / approve / flag / edit sources, call view, calls list; edits stay in the browser and export as ledger rows |
| 2026-12-14 | Score distribution (17-08) | done | Few experts give returns, so the score distribution is the main read: mean, weighted mean, median, spread (consensus / split / polarised), bull-neutral-bear shares, stacked approved / hatched proposed bars with KDE and rug, scores over time. Implied returns folded beneath |
| 2026-12-14 | Level targets → returns (17-08) | done | `portutils.research.targets` + `fetch_reference_levels.py` (Yahoo: ^KS11, BZ=F); KOSPI 10,000 from 5,064 = +97% (+19% a year over 4y); Brent $75 from $91.63 at call, $85.34 now = −12% now (−18% at call) |
| 2026-12-15 | 17-05 dry run | at checkpoint | Skill, rubric, schema, call-scorer and question-synthesist agents, `scoring_context.py`, `apply_proposals.py`, `portutils.research.proposals` (5 tests). Three unscored Surveillance calls (4, 7, 8 Dec): 34 answers proposed, all 34 passed the code checks (every quote found verbatim), none collided with an approved score; 19 question syntheses, 4 flags. Synthesists read "consensus moved" inconsistently (backfilled calls predate scored ones), so it is now computed in code by batch. Nothing written to the ledger |
| 2026-12-14 | Backfill | done | 20 more Surveillance episodes (24 Nov – 8 Dec) ingested; not yet scored |
| 2026-12-24 | Every call in the table (17-14) | built | 343 vault transcripts and 5 Reuters articles imported; 30 calls scored (138 proposed); unscored calls get a column, the table has its own menu, the Calls page chooses and scores calls. Spec: `app/research_pages.md`. Next: 17-13 |
| 2026-12-25 | December podcasts scored (17-13, Task 2) | part done | 48 calls in 19 min 47 s, 239 proposed, 0 rejected; then the 24 December Surveillance TV episode, 14 proposed. Open: the choice of Reuters articles |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-14 | Per-call scoring uses the skill alone, with other commentators' END scores per question in its context; one synthesis agent per question runs only after the batch | User: scoring a call rarely needs the other calls, but seeing others' scores helps; only a final take on a question needs every call. Distributions stay scripted |
| 2026-12-14 | Level targets are priced from BOTH the call-date level and today's; per-year from today feeds the anchors | User: "1,200 from 1,000 at the call, 800 now: 50% (20%)". The at-call figure is the forecast to score later; the from-now figure is what the view implies for a position today |
| 2026-12-14 | Yields and growth rates are not converted | A yield target is a rates view, not a price target; a bond return needs duration |
| 2026-12-14 | AI proposals run as a Claude Code skill on the subscription; the API pipeline is pinned | User: no separate API spend for now |
| 2026-12-14 | Score −100 to +100 per source × theme, with anchored levels | Most commentary is qualitative; anchors keep scores comparable over time |
| 2026-12-14 | The tracked ledger stores passage ids, not quote text | Public repo; transcripts are third-party copyright |
| 2026-12-14 | The model proposes, the user decides; quotes must verify against stored passages | Evidence must be the user's, and quotes cannot be invented |
| 2026-12-14 | Append-only ledger with supersession | Every edit keeps its history; past judgements can be scored later |
| 2026-12-14 | Columns are commentator × document; never merged by house | User: different speakers are different opinions even within one firm |
| 2026-12-14 | Research rows live in `config/research_themes.yaml`, not `themes.yaml` | A research row can never move the console's watch list; `book_theme` links them later |
| 2026-12-14 | Ledger stores quote character offsets as well as passage ids | Hover shows the exact sentence and the panel highlights it, with no text in the public repo |
| 2026-12-14 | Light table inside the dark console | User spec: mid-light grey lines, very light grey empty boxes, dark red → white → deep green chips |
| 2026-12-14 | Sidebar fixed on the right, transcript drawer opens to its left | The question, its sources and the call are visible together while selecting sources |
| 2026-12-14 | Speaker names resolved from the scores that quote them | Omny transcripts label speakers by number; a scored quote ties a label to a name |
