---
name: cell-scripts
description: Conventions for cell-by-cell `# %%` Python scripts in Portfolio-Manager (probes, research studies, debug harnesses, anything run in the VS Code interactive window). Use automatically whenever creating or editing a .py file that contains or will contain `# %%` cells, e.g. under research/, orders/, notebooks/ or research/data_inspection/, and whenever the user asks for a "probe", "cell script", "cell-by-cell" file or something to "run cell by cell".
---

# Cell-by-cell scripts

These files are run one cell at a time in the VS Code interactive window, usually against TWS, with
Daniel watching. Every convention below exists so that the output of a cell can be read, named and
re-run without scrolling back to the source. They are established practice in
`research/check_existing_port.py` (plan 07-01) and `orders/rebalance_live_debug.py`.

## 1. Every cell header is numbered and repeated on the line below

```python
# %% 6. Resolve one ~0.90x, ~3-month put per underlying
# 6. Resolve one ~0.90x, ~3-month put per underlying
#
# Why this cell exists, what it reads from earlier cells, and what to look for in its output.
```

- The `# %%` line is what VS Code folds and runs; the interactive window does NOT echo it. The
  repeated `# N. Title` line directly below is what appears above the cell's output, so a result
  can be matched to its step at a glance. Never omit it (direct instruction, 2026-12-06).
- Number cells `1.`, `2.`, ... in run order, so a runbook or a chat message can name a step
  precisely ("cell 6 failed"). Unnumbered utility cells (e.g. `# %% Reload custom packages`) repeat
  their title the same way.
- After the title, a `#` spacer line, then a short rationale block in the kts.py comment style.

## 2. Each cell prints a labelled result

- Open the printed output with the cell's own label or a `=== ... ===` heading, and print a table
  (`DataFrame.to_string(index=False)`) rather than raw objects.
- When a cell skips work because an earlier cell failed, print WHY it skipped
  (`"SPY not resolved in cell 6, so no greeks requested"`), never fall through silently. A silent
  guard reads as "nothing happened" and costs a debugging round.

## 3. Cells survive partial failure

- Wrap live requests whose failure should not stop the rest of the run (one instrument timing out
  must not block the others) and print the exception message.
- Later cells check for what earlier cells produced and say so when it is missing.

## 4. Connection and safety

- Research and probe scripts connect as `CLIENT_ID = 141`; the live pipeline is 151 and the debug
  harness 161. TWS misbehaves silently when two connections share an id.
- Connect once in cell 1 and disconnect in the last cell. Re-running cell 1 without disconnecting
  opens a second connection on the same id; say so in cell 1's rationale.
- A cell script with module-level side effects must never be imported. Anything reusable is
  extracted into `src/portutils/` (pure) and imported back.
- Say at the top whether the script can place orders. Probes place none.

## 5. Before handing a cell script back

1. Does every `# %%` line have its repeated `# N. Title` line directly below?
2. Are the cells numbered in run order?
3. Does every cell print a labelled result, and every skip print its reason?
4. Does the file parse (`python -c "import ast; ast.parse(open(path).read())"`)?
