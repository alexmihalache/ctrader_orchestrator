# Runbook

LEGACY NOTICE:
- Canonical artifacts now live at repo root: `docs/`, `tasks/`, `tmp/agent/`.
- This `.cursor/project/...` runbook is legacy; use `docs/RUNBOOK.md` going forward.

## Dynamic context discovery: long output convention
Write long output to a file under .cursor/project/tmp/agent/<TRK>/ and reference it by path.

Examples:
- <cmd> 2>&1 | tee .cursor/project/tmp/agent/<TRK>/last_cmd.log
- tail -200 .cursor/project/tmp/agent/<TRK>/last_cmd.log

## Resume
1) Open .cursor/project/docs/context/INDEX.md
2) Open .cursor/project/docs/context/tracks/<TRK>/CURRENT.md for the relevant track
3) Continue from Next actions

## Tracks: create on demand
Create a new track when work is unrelated to existing tracks:
- .cursor/project/docs/context/tracks/<TRK>/CURRENT.md (from template)
- .cursor/project/docs/context/tracks/<TRK>/checkpoints/
- .cursor/project/docs/results/tracks/<TRK>/latest.md (from template)
- (optional) .cursor/project/tasks/tracks/<TRK>/_templates/ (copied from .cursor/project/tasks/_templates/)
- register TRK in .cursor/project/docs/context/INDEX.md

## Hooks outputs
Hook audit output lives in .cursor/project/tmp/agent/_hooks/.

## Optional workflow gate (shell enforcement)
The workflow gate is **default OFF**.

When enabled:
- **Soft mode (default)**: allows shell commands but emits a reminder after code edits if task/CURRENT/checkpoint were not updated in the same generation.
- **Strict mode (opt-in)**: blocks shell commands after code edits unless task/CURRENT/checkpoint were updated in the same generation.

Enable either:
- environment variable: `CURSOR_WORKFLOW_GATE=1`
- sentinel file: `.cursor/workflow_gate.enabled`

Enable strict mode either:
- environment variable: `CURSOR_WORKFLOW_GATE_STRICT=1`
- sentinel file: `.cursor/workflow_gate.strict.enabled`

## Long-running jobs: no naked backgrounding (`&`)
If you want the agent (and hooks) to react to success/failure, the shell command must **not** return early.

- **Not allowed (agent can't react):**
  - `(...; echo $? > out/exitcode) &`

- **Preferred (foreground + logs):**
  - `python ... 2>&1 | tee .../run.log`
  - `echo ${PIPESTATUS[0]} > .../exitcode`

- **If you must background:** include a **foreground watcher** (`wait` or a polling loop) so the shell stays alive until completion.

## Escape hatch for ignored artifacts
Some artifacts are ignored for indexing/noise (e.g., `**/*.duckdb`, `.cursor/project/tmp/agent/**`).
If you need a DB schema/contents for analysis, export a small summary into `.cursor/project/docs/results/...` (or open the file manually outside agent context).

## tmp/agent visibility (model vs manual)
- Hook reports under .cursor/project/tmp/agent/_hooks/reports/ and .cursor/project/tmp/agent/_hooks/state.json are **readable by the agent** (allow-listed by gate_readfile.py) so the agent can self-correct.
- Other .cursor/project/tmp/agent/** logs are **not sent to the model by default** (blocked by gate_readfile.py and ignored by .cursorignore); open them manually if needed or summarize into .cursor/project/docs/results/....

