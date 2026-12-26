# Repository instructions for Codex

Read [CLAUDE.md](CLAUDE.md) before working in this repository. It contains the shared project conventions; apply them within the current session's instructions and permissions.

## Report previews

For changes to an existing report, rebuild the corresponding static page in this checkout's `docs/` directory with its existing pipeline and shared report builder. Keep its established layout, figures, navigation and writing style for local reviews too. Use `data/outputs/` for supporting results. Check the path of the rendered page before handing it back, particularly when another Git worktree is open.

The named Codex entries for Markdown, figures, strategy simulation and writing under [.agents/skills](.agents/skills) point to the shared instructions below. Keep their descriptions aligned with the originals and edit the shared instructions in one place.

## Markdown formatting

When creating or editing any Markdown file, read and apply the shared [markdown-formatting skill](.claude/skills/markdown-formatting/SKILL.md). It defines source layout independently of language or published-writing style and applies to internal docs, plans, handoffs, skills and READMEs too.

## Strategy and figure skills

When simulating, comparing or attributing a strategy, read [.claude/skills/strategy-simulation/SKILL.md](.claude/skills/strategy-simulation/SKILL.md). For anything about the SPY put hedge, questions about its results included, read [.claude/skills/put-hedge-strategy/SKILL.md](.claude/skills/put-hedge-strategy/SKILL.md) first. When making or changing any chart, read [.claude/skills/figure-conventions/SKILL.md](.claude/skills/figure-conventions/SKILL.md). The simulation and figure skills list the shared parts to reuse before writing new ones.

## Writing skills

For published prose and the root README, read [.claude/skills/publish-writing-style/SKILL.md](.claude/skills/publish-writing-style/SKILL.md) and its [STYLE.md](.claude/skills/publish-writing-style/STYLE.md). For explicit style corrections or the user's own edits, read [.claude/skills/learn-writing-style/SKILL.md](.claude/skills/learn-writing-style/SKILL.md). These files are readable by Codex even though they live under `.claude/`; follow the relevant instructions manually. Claude-specific hooks do not execute merely because Codex reads them.
