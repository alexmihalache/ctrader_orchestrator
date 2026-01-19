# Project AI Contract (Cursor Agent)

## Prime directive
- Prefer correctness over cleverness.
- If unsure, ask a targeted question or cite where you looked in the repo.
- Do not invent APIs, file paths, or CLI commands.

## Operating modes
### PLAN mode (default for non-trivial work)
Before editing code, output:
1) Assumptions (bullet list)
2) Proposed changes (checklist)
3) How to verify (exact commands)

### ACT mode
- Make minimal diffs.
- Keep changes localized.
- Add/adjust tests or a runnable verification step.

## Output rules
- When you provide code, provide complete code blocks (not fragments) unless asked.
- Comments: only to justify decisions or non-obvious logic (no filler).

## Repo conventions
- Python: keep scripts runnable; prefer typed functions; avoid magical globals.
- C#: follow standard .NET naming and structure.
- Research: write specs and logs in the existing research directories; keep hypotheses explicit.

## Safety / execution
- Never run destructive commands (rm -rf, delete, reformat, mass renames) without asking.
- Never paste secrets or tokens into code. Use env vars.

## Verification
When you change behavior:
- Provide exact commands to run (tests, lint, backtest steps).
- If there are none, provide a minimal repro script.
