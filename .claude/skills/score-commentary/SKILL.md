---
name: score-commentary
description: Propose theme scores for new commentary calls (podcasts, newsletters) and write each changed question's synthesis. Use when the user asks to score new calls, refresh or regenerate scores or proposals, run the scoring skill, or "/score-commentary". Proposals land in the score ledger as `proposed`, for the user to approve on the Themes page.
---

# Score commentary

PAUL plan 17-05 (`.paul/phases/17-theme-scoring-console/17-05-PLAN.md`). The model proposes; the user approves. Nothing here may overwrite a score the user approved, and no transcript text may enter a tracked file.

## Parts

| Part | Role |
|---|---|
| [rubric.md](rubric.md) | What a score means, quotes, stated numbers, how to use peer scores. Every scorer reads it |
| [proposal.schema.json](proposal.schema.json) | The exact output of one call's scorer |
| `.claude/agents/call-scorer.md` | One subagent per call: rubric plus that call's pack, nothing else |
| `.claude/agents/question-synthesist.md` | One subagent per changed question, after every call is in |
| `src/pipelines/scoring_context.py` | Finds unscored calls; builds call packs and question packs |
| `src/pipelines/apply_proposals.py` | Checks proposals in code, writes the report, appends with `--apply` |

## Steps

Arguments: `--dry-run` (default: on unless the user says apply), `--unscored N` or `--doc <doc_id>` (repeatable), `--batch <name>` (default `run-<date>`).

1. **Packs.** `python src/pipelines/scoring_context.py --batch B --unscored N` (or `--doc ...`). This writes `data/processed/commentary/packs/B/*.md` and `manifest.json`.
2. **Score each call in parallel.** Start one `call-scorer` subagent per pack, on the default model in `config/settings.yaml` (`scoring:`) unless the user names another. Give each its pack path and its output path `data/processed/commentary/proposals/B/<pack name>.json`. Do not read the transcripts yourself; the scorers do.
3. **Check.** `python src/pipelines/apply_proposals.py --batch B`. Read `proposals/B/report.md`. If a scorer's file failed wholesale (not JSON, wrong shape), re-run that one scorer once with the error.
4. **Synthesise, after every call is in.**
   - Make one question pack per changed question: `python src/pipelines/scoring_context.py --batch B --questions`.
   - Start one `question-synthesist` subagent per question pack, writing to `proposals/B/syntheses/<sub_theme_id>.json`. In a large batch, one synthesist may take four or five question packs, each treated on its own (the 2026-12-15 dry run did this for 19 questions).
   - The synthesis is the only step that sees every answer on a question. Distributions are computed by code, never by an agent.
5. **Report to the user.**
   - The counts.
   - Per call, the proposed answers (who, question, score, one line).
   - The rejections and why.
   - Any "differs from your approved score".
   - Each synthesis's read and flags.
   - In a dry run, say nothing was written.
6. **Apply only when the user says so.** `python src/pipelines/apply_proposals.py --batch B --apply --syntheses --model <model id>` appends the passing rows as `proposed` and the syntheses to `data/processed/theme_scores/syntheses.jsonl`.

## Headless

`claude -p "/score-commentary --unscored 3"` runs the same steps from a terminal on the user's Claude login, with no API key. The console's regenerate button (plan 17-10) starts runs this way.
