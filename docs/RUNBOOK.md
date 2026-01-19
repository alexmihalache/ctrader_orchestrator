# Runbook

## Dynamic context discovery: long output convention
Write long output to a file under tmp/agent/<TRK>/ and reference it by path.

Examples:
- <cmd> 2>&1 | tee tmp/agent/<TRK>/last_cmd.log
- tail -200 tmp/agent/<TRK>/last_cmd.log

## Resume
1) Open docs/context/INDEX.md
2) Open docs/context/tracks/<TRK>/CURRENT.md for the relevant track
3) Continue from Next actions

## Tracks: create on demand
Create a new track when work is unrelated to existing tracks:
- docs/context/tracks/<TRK>/CURRENT.md (from template)
- docs/context/tracks/<TRK>/checkpoints/
- docs/results/tracks/<TRK>/latest.md (from template)
- (optional) tasks/tracks/<TRK>/_templates/ (copied from tasks/_templates/)
- register TRK in docs/context/INDEX.md

## Hooks outputs
Hook audit output lives in `tmp/agent/_hooks/` (legacy fallback: `.cursor/project/tmp/agent/_hooks/`).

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

## Track isolation (invariant)
- Each `docs/context/tracks/<TRK>/CURRENT.md` must contain **exactly one** `TRK:` header.
- It must match the folder name (`<TRK>`). If another `TRK:` appears, it is a track bleed bug.
- `stop_validate` will warn and (in strict gate mode) the shell may be blocked until fixed.

## Long-running jobs: no naked backgrounding (`&`)
If you want the agent (and hooks) to react to success/failure, the shell command must **not** return early.

- **Not allowed (agent can't react):**
  - `(...; echo $? > out/exitcode) &`

- **Preferred (foreground + logs):**
  - `python ... 2>&1 | tee .../run.log`
  - `echo ${PIPESTATUS[0]} > .../exitcode`

- **If you must background:** include a **foreground watcher** (`wait` or a polling loop) so the shell stays alive until completion.
  - When the workflow gate is enabled, hooks will **deny** naked backgrounding without a watcher.

## Escape hatch for ignored artifacts
Some artifacts are ignored for indexing/noise (e.g., `**/*.duckdb`, `tmp/agent/**`).
If you need a DB schema/contents for analysis, export a small summary into `docs/results/...` (or open the file manually outside agent context).

## tmp/agent visibility (model vs manual)
- Hook reports under tmp/agent/_hooks/reports/ and tmp/agent/_hooks/state.json are **readable by the agent** (allow-listed by gate_readfile.py) so the agent can self-correct.
- Other tmp/agent/** logs are **not sent to the model by default** (blocked by gate_readfile.py and ignored by .cursorignore); open them manually if needed or summarize into docs/results/....

## Rollup
Instead of reading hundreds of stop reports, use:
- `tmp/agent/_hooks/reports/ROLLUP.md` (most recent stop warnings, capped)

## Command logging (durable + raw)
- **Raw (append-only, may be cleared if tmp is wiped):** `tmp/agent/_hooks/commands.jsonl`
- **Durable per-track rollup (updated by stop_validate):** `docs/results/tracks/<TRK>/command_rollup.md`
Notes:
- `commands.jsonl` is written by the `beforeShellExecution` hook (so it captures the command and gate decision, but not exit codes).
- By default, the agent can’t read `commands.jsonl` into model context (it lives under tmp); use the durable rollup for review/resume.