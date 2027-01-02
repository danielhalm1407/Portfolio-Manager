# Research pages: Themes, Calls and Call

The specification for the console's research pages: what each page is for, what it stores and reads, how it looks, and when each sidebar appears. The layout follows interview trackers such as Junior.ai, transposed: in Junior the interviewees are rows and the questions are columns; here the **questions (themes) are rows** and the **interviewees (commentators in a call) are columns**.

Plan and progress log: [PAUL phase 17](../.paul/phases/17-theme-scoring-console/CONTEXT.md). Code: [pages/themes.py](pages/themes.py), [pages/calls.py](pages/calls.py), [pages/call.py](pages/call.py), [components/transcript.py](components/transcript.py), [assets/perspectives.css](assets/perspectives.css), [assets/perspectives.js](assets/perspectives.js).

## Vocabulary

| Term | Meaning here | Junior.ai equivalent |
|---|---|---|
| Call | One document: a podcast episode or a newsletter issue | Call / interview |
| Expert, commentator, interviewee | One person speaking in a call | Interviewee |
| Question | A theme or sub-theme from `config/research_themes.yaml` | Question |
| Answer, score | One expert's view on one sub-theme in one call, −100 to +100 | Response |
| Source | A passage of the call that backs an answer | Source |
| Segment | A theme an expert has been scored on | Segment |

## What is stored, and where

| Data | File | In git | Written by |
|---|---|---|---|
| Transcripts and newsletters | `data/raw/commentary/` | No (third-party text, public repo) | `src/pipelines/ingest_podcasts.py`; newsletters by hand via the Gmail connector until [plan 09-03](../.paul/phases/09-commentary-ingestion/09-03-gmail-design.md) is built |
| The same files on another computer | Private repo `Portfolio-Manager-data` | Private repo only | `python src/pipelines/sync_private_data.py --apply`, run on each computer |
| Passages (each call split into numbered, quotable units) | `data/processed/commentary/passages/` | No | `src/pipelines/build_passages.py` |
| Answers (the score ledger) | `data/processed/theme_scores/scores.jsonl` | Yes | The pages (append-only) and the seed script |
| Questions | `config/research_themes.yaml` | Yes | By hand |
| Expert roles and companies | `config/commentators.yaml` | Yes | By hand; unscored guests are parsed from show notes |

**One ledger row** holds: commentator, house, call (document id, date, title, show), theme and sub-theme, score, horizon, extraction confidence, justification (the scorer's own words), source passage ids, character offsets of the quoted words, the best passage, any **stated numbers** (low / mid / high and a unit, only when the expert said them), status (`proposed`, `accepted`, `edited`, `rejected`), the flag, author and timestamp. Quotes are never stored in the ledger: the pages rebuild them from the local passages.

**Append-only.** Every change (Approve, flag, new sources) appends a row with the same cell key; the newest row wins and older rows stay as history.

## Page 1: Themes (`/themes`)

The grid of questions against interviewees.

**Layout.** The grid fills the page from just below the navy nav bar to the bottom of the screen. Its first row is a white toolbar: page title, counts, **Expand all**, **Collapse all**, **Density**, the active filter chip, and the colour legend. Only the nav bar and the two sidebars are navy.

**Columns, left to right:**

1. **Question.** Theme rows with ▸ / ▾ to expand into sub-themes, an answer count badge, and a funnel (filter) on hover. Each sub-theme has its own ▸ that drops down three numeric sub-questions, **Bear case**, **Base case** and **Bull case**, and a `# n` badge when experts stated numbers for it.
2. **Summary (Overall):** for a question row, the mean score as a chip, `n=`, a range bar from the lowest to the highest answer with a tick at the mean, and "low to high". For a case row, Junior-style numeric summary: **Avg**, `n=`, a range bar and "low–high · unit" when every stated number shares a unit, else "n stated · mixed units".
3. **Commentators:** one column per expert per call, oldest call first. The header shows name, house, show and date. On case rows, a cell holds that expert's stated number for that bound (low / mid / high) as a rounded blue chip; hovering shows the full statement and unit.

**Cells.** White, with mid-light grey grid lines. A scored cell holds a rounded chip coloured from dark red (−100) through white (0) to deep green (+100). An unscored cell is plain white. Theme rows show each expert's mean over the sub-themes they answered, in italics. Small marks: ⚑ (flagged) at top right, an amber dot (not yet approved) at bottom right.

**Interactions:**

| Action | Result |
|---|---|
| ▸ on a theme | Expands it into sub-themes (Expand all / Collapse all do every theme) |
| Funnel on a row | Shows only the experts who answered that row; click again, or × on the toolbar chip, to clear |
| Hover a chip | Hover box: who, question, score, justification, the exact quoted words, and **View source →**. The box stays open while the pointer moves into it |
| Click a chip | Opens the sidebar on that answer (Interviewee tab) |
| Click Overall | Opens the sidebar on the question (Summary tab) |
| ▸ on a sub-theme | Drops down its Bear / Base / Bull case rows |
| Click a case-row number | Opens the sidebar on that expert's answer to the sub-theme |
| Density | Compact rows hide the range bar and second lines |

## The question sidebar (right, navy)

**When it appears:** on any click in the grid. It docks at the right edge, full height below the nav bar, and the grid narrows to make room. × closes it.

**Header:** the theme as a small crumb, the question (sub-theme) as the title, ×.

**Tab bar:** **Summary** | the interviewee pill (**✓ Name ⌄**, or "Interviewee ⌄" on the Summary tab), and ↑ / ↓ at the right to step to the previous or next interviewee who answered this question.

**Interviewee picker:** the pill opens a white rounded card under the tab bar: a rounded search box ("Search name, company, date…", filters as you type, in the browser), "n interviewees answered", then one row per answer: a tick on the current one (confidence dots on the others), name in bold, "house · date" (plus the sub-theme on a theme question), and the score badge. Picking a row selects that answer; clicking elsewhere or Escape closes the card.

**Summary tab:**

1. **Confidence:** counts of high, medium and low extraction confidence, **✓ Approve all**, and "x/y approved".
2. **Summary:** computed from the scores (not model-written): how many views, how many firms, the balance, and the most bullish and most bearish views with their justifications.
3. **Distribution of scores:** a count histogram of the answers in 20-point bins, each bar in the score colour, with a confidence-weighted Gaussian KDE over it; then bars for strong bull, bull, neutral, bear and strong bear.
4. **Implied returns** (sub-theme questions where experts stated return numbers): bear, base and bull anchors from the stated numbers; every other answer's score mapped to a return interval quantile-wise (−100 → bear at the 10th percentile, 0 → base, +100 → bull at the 90th percentile, through a split-normal, with the interval width set by extraction confidence); a histogram of the interval mid-points with a KDE and the anchors as dashed lines; and one line per answer ("Rick Rieder 10.0–15.0% · stated", "Mike Wilson 13.7–14.5% · imputed"). Code: `src/portutils/research/imputation.py`.
5. **Stated numbers:** every number an expert put on this question, with who and when.
6. **Quote bank (n):** one best quote per answer, with score, who, date and sub-theme. Clicking one opens that answer in the Interviewee tab.

**Interviewee tab:**

1. **Person:** name, role and company, show and date, and **View call ↗** (opens the Call page centred on them).
2. **Response:** the score chip, horizon, confidence dots and any stated number; **⚑** (flag) and **Approve / ✓ Approved**.
3. **Justification.**
4. **Used N sources** with **⚙ Edit sources**. Each source card shows, in bold, the question put to the expert (the other speaker's line just before the answer), then the answer with the quoted words highlighted, and an **eye** button that opens the call view at that passage.

**Edit sources (the gear):** each card gets a tick box (untick to drop the source); the call view, if open, shows **+ Add as source** on every passage. **Save sources** appends an `edited` row; **Cancel** discards the change. Selecting another answer also discards it.

## The call view (far right, navy)

**When it appears:** on **View source →** in the hover box, or the eye on a source card.

**Where:** docked at the far right edge, as in Junior.ai; the question sidebar moves to its left, so both are visible, and the grid narrows again.

**Content:** a "Call notes · time" line, the expert's name, role and company, the show and title, **View call ↗**, and ×. Below that, the whole cleaned call: speakers named wherever a score identifies them, the expert's own turns emphasised, other speakers dimmed. The view scrolls to the source passage, which is boxed with the quoted words highlighted. In Edit sources mode every passage has **+ Add as source**.

## Page 2: Calls (`/calls`)

The list of every call and every expert in it, like Junior.ai's All Calls.

**Toolbar:** search (matches name, role, company, segment, call title and show), counts, and the grouping switch:

- **Group by call** (default): one header row per call (▾ to collapse) with its experts beneath.
- **One row per expert:** experts only, each carrying its call.
- **Calls only:** the header rows.

**Call row:** title (opens the Call page), number of experts, length, transcript type, show, date and time (ET), number of scores, ↗.

**Expert row:** name, segment chips, type chip (Podcast or Newsletter), title (role), company, call, date and time, number of scores, and **↗**, which opens the Call page centred on that expert.

Experts come from the score ledger (with roles from `config/commentators.yaml`) and from show notes. That gives unscored calls a list of guests too. Hosts are not listed.

## Page 3: Call (`/call?doc=…[&who=…][&p=…]`)

One call, full page, navy like the call view.

**Header:** ← All calls, show, title, time, length, and how many scores the call carries.

**With `who=`:** an expert card with name, role, company and a chip for each of their scores in this call, plus the toggle **Only <name>'s sections**. Off: the whole call, with their turns emphasised and the page scrolled to their first turn. On: only their turns, each preceded by the question put to them, with "· · ·" where the call skips ahead.

**Body:** the cleaned transcript. Passages that any score cites are tagged with that score (for example "Nvidia −70 · Ted Mortonson"). With `p=` the page scrolls to that passage, with the quoted words highlighted.

**Opened from:** a call title or ↗ on the Calls page, an expert's ↗ (adds `who=`), **View call ↗** in the sidebar (adds `who=`), and **View call ↗** in the call view (adds `who=` and `p=`).

## Grid controls (2026-12-14)

Drag the right edge of the "Question" header to narrow or widen the question column, the right edge of any commentator header to resize all commentator columns, and the bottom edge of the "Question" header to change the header row's height. A double-click on a handle resets it. Sizes persist in the browser. The Overall column shows the MEDIAN score with n and a min..max bar; a Bear / Base / Bull summary shows the median of the stated numbers. Clicking any Overall or case summary cell opens the question's Summary; a case cell lands on its implied returns, which are open whenever a return scale exists.

Every row (theme, sub-question, Bear / Base / Bull) has a sort-and-filter button at its right edge. Sort orders the commentator columns by that row's value (high → low, low → high) or by call date (newest or oldest first); columns without a value stay last. Filter keeps only those who answered, the bullish (≥ +20), the bearish (≤ −20), the approved or the proposed; on a case row, those who stated a number. One row drives the view at a time and a chip above the grid names it; × clears it. In the sidebar charts, hovering (or tapping) a bar lists who is in it; in the playground a tap also pins the list under the chart, each name opening that answer. Proposed answers are hatched; in the playground "✓ Approved" can be clicked to put an answer back to proposed.

## Score distribution and level targets (2026-12-14)

Most experts give no return number, so the Summary tab leads with the score distribution: mean, confidence-weighted mean, median, spread (sd under 25 reads "consensus", under 50 "split", else "polarised"), the bull / neutral / bear shares (±20 neutral band), a histogram with approved answers solid and proposed ones hatched, a KDE and a rug tick per answer, then scores over time with a running mean. Implied returns sit below, folded.

A stated LEVEL target (KOSPI 10,000, Brent $75) is converted against a reference series named in `config/outcome_references.yaml`, using closes cached by `src/pipelines/fetch_reference_levels.py`: the return to target from the close on the call date and from the latest close, each also per year over the horizon in the unit text. The page shows "now (at call)". The per-year figure from today joins the stated returns as an anchor for implied returns. The ledger is never changed: conversion happens on display copies (`console_data.with_implied_returns`).

## Offline playground (one HTML file)

`python src/pipelines/export_perspectives_html.py` writes `data/processed/commentary/perspectives_playground.html`, which opens in any browser with nothing running. The template is [export/perspectives_playground.html](export/perspectives_playground.html); the pipeline fills it with the latest ledger rows, the taxonomy, the commentators and every passage of each scored call.

It mirrors the Themes page (grid, Bear / Base / Bull rows, filter, sidebar with both charts, picker, call view) and a Calls list. Its edits (re-score with a slider, confidence, approve, approve all, flag, drop or add sources) stay in that browser. "Export edits" gives them as ledger rows; `python src/pipelines/import_playground_edits.py <file>` checks them (cell exists, score in range, passages real, not already there) and, with `--apply`, appends them to `scores.jsonl`. The page itself never writes the ledger. Resize handles use pointer events, so they work by touch (iPad) as well as by mouse. On a Bear / Base / Bull row a converted level target shows its return to target from today with the return from the call-date level in brackets, e.g. KOSPI 10,000 as "+97% (+97%)". The output embeds transcript text, so it lives in a gitignored folder and is never committed.

## Add calls, refresh and pickers (plan 17-10, 2026-12-18)

**Add calls (`/calls/add`).** "+ Add calls" on the Themes and Calls toolbars opens it. One row per podcast in `config/sources.yaml`, with a tick box, what is on this machine already, how many new episodes the feed holds, what the feed publishes with a link to it, and how the text is got (a transcript file in the feed, the show notes, or local Whisper from the audio). The feed check (`src/pipelines/check_sources.py`) fills those columns and greys out a show whose feed or transcript method fails, naming what is missing. Newsletters sit in a last, disabled row: they come in through Claude and the Gmail connector (plan 09-03). Start pulls the ticked shows, splits the new calls into passages and, with "Score the new calls" ticked, scores them with headless Claude Code; the answers land as `proposed`.

**Select all.** Every list of tick boxes has one tick box in the tick column's header: ticked selects every enabled row, unticked clears them, and a dash shows when only some are ticked (skill `tick-box-select-all`). The suggested-orders panel follows the same rule.

**Refresh.** A small white refresh button appears on hover on each row header, column header and score cell. A sub-question row re-scores that question for every column shown; a theme row, the theme's shown questions; a column, that speaker in that call on every question shown; a cell, that one answer (a theme-row cell: that speaker on the theme's shown questions). The sidebar's Edit sources adds "Re-score from these", which re-scores the answer from the ticked passages only. Every refresh is a background job (`src/pipelines/regenerate_job.py`); the toolbar chip shows its progress and the grid redraws when it lands. A refresh may supersede an answer you approved; the approved row stays in the history. Only one job runs at a time, and the buttons are absent where Claude Code is not installed.

**Columns and Questions pickers.** Two toolbar buttons open trees of tick boxes: podcast ▸ call ▸ speaker, and theme ▸ question. A parent's tick shows a dash when only some of its children are shown, and a select-all row sits on top. Hidden columns and questions leave the grid, a chip counts what is shown, and × shows everything again. Because every refresh acts on what is shown, picking first and then refreshing a row or column gives any level, from one answer up to a whole theme across a whole podcast.

## Which calls the table shows (plan 17-14, 2026-12-24)

**Every call has a column.** A scored call has one column per speaker. A call not scored yet has one grey column headed by its title, because its speakers are only known once it is scored. "No view found" means it was scored and nobody took a view on any question.

**The table's menu.** The three-line button in the "Question" header chooses all calls, scored only or not scored; newest or oldest first; and the newest 100, 250 or 500 columns. The default is every call, newest first, up to 500. "Shows and speakers…" opens the Columns picker and "Individual calls…" goes to the Calls page. The choice is kept in the browser.

**In table (Calls page).** The tick column after Name puts a call or one speaker in the table or takes it out, with a three-state select-all over the rows shown. It shares the Columns picker's state. A call unticked before it is scored stays out afterwards.

**Scoring from the page.** Each call not scored yet has a Score button. "Score these…" scores every unscored call that is listed and ticked; the search box also matches dates ("Dec 2026"). In the table, an empty cell shows the refresh button on hover and looks for that speaker's view on that question, leaving the cell empty if there is none. A row or theme refresh covers scored calls only. Jobs of more than 25 calls save after every 25.

**Individual episodes (Add calls).** Below the shows, a show filter and a searchable list pull chosen episodes only.

**Articles.** Reuters articles come from the vault with `src/pipelines/import_vault_articles.py`. They hold the vault's summary and short quotations, labelled as such, not the article.

## Rules that hold across pages

- **Different speakers are different opinions,** even within one firm: columns and the consensus are never merged by house.
- **Every quote is verified:** a quote must match a stored passage exactly, or it is not stored.
- **The public repo never carries transcript text.** On a machine without the passages (such as the Render deployment), scores, justifications and stated numbers still show; quotes and call text read "not available on this machine".
- **Colours:** red → white → green for scores everywhere. Navy for the nav, sidebars and call pages. White for the grid and the calls list.

## Not built yet

- Speaker names for hosts and unscored guests inside transcripts (they stay "Speaker N").
- A "Regenerate" for the question summary on its own (syntheses are rewritten after each scoring job).
- Search within the call view, and audio playback (Junior.ai's call notes player).
- Manual segment allocation on the Calls page, and Export.

## Before a scoring job starts (plan 17-15, 2026-12-25)

**The start box.** Every Score, refresh, "Re-score from these" and Add calls button (with scoring ticked) opens one box, `app/components/score_dialog.py`. It shows the calls, the minutes, a rough token figure and the model choice, and nothing starts until Start scoring is pressed. Pulling episodes without scoring starts at once, as it uses no Claude.

**The model.** `config/settings.yaml` (`scoring:`) lists the models and the default, Opus 5.5. The box goes back to the default every time it opens, so Sonnet is used only for a job it was chosen for. Scorers and synthesists both use the chosen model, each new row records it, and the sidebar shows "Scored by …". Rows from before 2026-12-25 carry no model.
