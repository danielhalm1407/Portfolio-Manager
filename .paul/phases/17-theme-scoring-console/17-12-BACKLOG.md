---
description: "Queued Themes page polish (user, 2026-12-19): bigger confidence dots, edit/approve summaries and justifications, tabular speaker lists, one call view with search for sources"
type: Backlog
about: "Portfolio-Manager"
---

# 17-12 backlog: Themes page polish (user, 2026-12-19)

Queued by the user after 17-11, from five screenshots of the sidebar, the answer view and the call view. All items are **lower priority**; the user will say if any becomes higher. **Built 2026-12-19** at the user's request ("just go right ahead"), and checked in the browser; see the progress log below.

## 1. Confidence dots the same size

In the sidebar's Confidence box (High / Medium / Low pills), the filled dots (●) render noticeably smaller than the hollow ones (○). Make the filled dots about the size of the hollow ones, so a pill reads as three equal circles, some filled. Same fix wherever `_CONF_DOTS` appears (answer view, "High confidence" line).

## 2. Summary: read first, then edit or approve

The summary box is always an open text area, and its save icon is small and dark, so it is hard to see.

- Show the summary as plain text by default, not an editable box.
- Top right: a **pencil (edit) icon** to the left of a larger, clearly visible **save icon**. The pencil opens the text for editing; save keeps the 17-11 versioning (Save as new / Save and replace, "See previous summaries").
- Add **Approve** for the summary, usable before or after an edit, so a question's summary can be marked reviewed just like the answers. Record the approval in the summary's version history.

## 3. Edit and approve each answer's justification

The same edit / approve flow, per speaker answer (answer view, e.g. Bill Dudley on Front-end & belly duration):

- The **Response** (score) keeps its own **Approve**.
- The **Justification** gets its own pencil, save and **Approve**, separate from the response's: a justification can be approved before or after it is edited, and approving one does not approve the other.
- Edited justifications are versioned like summaries (append-only, no transcript text in tracked files).

## 4. Speaker lists as tables

The pinned list under a clicked bar ("15 speakers in this bar") joins its parts with " · ", which reads as one run of text. Make it a small table like "Who said what", with column titles:

| Name | Show / episode | Date | How (stated, target, imputed) | Number | View call | Open answer |
|---|---|---|---|---|---|---|

- **Hover on the name** shows that answer (its score and justification); **click on the name** opens the call at that speaker.
- **View call** and **Open answer** stay as their own columns at the right edge. If the sidebar is too narrow, the table scrolls sideways rather than dropping or wrapping them.
- The stated / target / imputed filter (17-11) stays above the table.
- **Stated numbers** box: make it collapsible (▸ / ▾ like "Who said what"), and give it the same table layout with a clickable name that opens the call.

## 5. One call view for reading and choosing sources

- Clicking **Edit sources** opens the call in the right-hand panel straight away, in source-picking mode, rather than first showing a separate menu at the top.
- Use the same call view for "View call" and "Edit sources" for now, so passages look the same in both.
- Show each passage as its own rounded box (like Junior.ai's chunks).
- A **search bar** at the top of the call works like find: it highlights and filters the passages to those that match, including by speaker ("text following a given speaker"), so the matching chunks can be shown alone and selected together as sources (with a select-all tick box, per the tick-box-select-all skill).

## 6. Clear add / remove source button

The "✓ Source" button does not make it clear that clicking it again removes the passage. The button text should follow the state:

- Not a source: **+ Add as source**.
- A source: **Remove from source**, with the passage still highlighted in blue so it is clear it is currently a source.

## Progress log

| Date | Item | What landed |
|---|---|---|
| 2026-12-19 | 1 | `_dots()` draws three equal CSS circles, filled or outlined, everywhere confidence shows. |
| 2026-12-19 | 2 | Summary reads as text; ✎ opens it, a lit save icon saves (versions as before), Approve toggles. Approvals go to `data/processed/theme_scores/approvals.jsonl`, tied to the exact text. |
| 2026-12-19 | 3 | Justification box with its own ✎, save and Approve. Edits go to `justification_versions.jsonl`; the ledger keeps the model's words, and the score's Approve is untouched. |
| 2026-12-19 | 4 | `_speaker_table()` for a clicked bar and for Stated numbers (now collapsible). Name hover shows the answer, click opens the call; the table scrolls sideways when narrow. |
| 2026-12-19 | 5 | Edit sources opens the call in the drawer at the best passage. Rounded passage boxes, a find bar (words or speaker), and a three-state "Select all shown" tick. |
| 2026-12-19 | 6 | "+ Add as source" / "Remove from source", with chosen passages lit blue. |
