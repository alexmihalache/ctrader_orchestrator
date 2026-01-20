# Quant research loop workflow (Cursor-integrated)

This repo implements a quant research loop that matches the intent of `documentation/quant_research_agent_loop_spec.md`, but is adapted to the existing `.cursor` track + task + checkpoint + hooks system.

The goal is: **fast exploration**, **strict validation gates when making “it works” claims**, and **evidence-backed learning** via a repo-wide methods registry.

---

## Core concepts (what maps to what)

- **Research mission** → a **track** (`TRK`)
  - Current state: `docs/context/tracks/<TRK>/CURRENT.md`
  - Checkpoints: `docs/context/tracks/<TRK>/checkpoints/*.md`
  - Results summary: `docs/results/tracks/<TRK>/latest.md`
  - Decision log: `docs/DECISIONS.MD` (append-only, tagged `[TRK: <TRK>]`)
  - Raw logs: `tmp/agent/<TRK>/...` (paths referenced, not pasted)

- **Experiment** → a folder under `research/experiments/EXP-YYYYMMDD-NNN/`
  - System-of-record docs + reproducibility metadata live here.

- **Methods registry** → repo-wide under `research/methods/`
  - Catalog: `research/methods/METHODS.yml`
  - Usage log: `research/methods/USAGE_LOG.ndjson` (append-only)
  - Rollup: `research/methods/METHOD_SCORECARD.csv` (generated)

---

## Directory layout

### Experiments (system of record)

Each experiment is:

- `research/experiments/EXP-YYYYMMDD-NNN/`
  - `plan.md` (required for Validation; light for Exploration)
  - `sanity.md` (**Data Window Validity Gate** output)
  - `results.md`
  - `decision.md`
  - `config.json`
  - `RUN_METADATA.json` (command, env fingerprint, dataset ids, timestamps, exit_code)
  - `code_ref.txt`
  - `artifacts/` (optional; small durable outputs only)

### Workspaces vs experiments (how they fit together)

- **`research/workspaces/<workspace>/...`**
  - A *working area* for running code, generating large artifacts, and storing phase/tool-specific outputs (often large and messy).
  - Optimized for **doing work** (execution, iteration, heavy outputs like DuckDB files and large logs).

- **`research/experiments/EXP-.../`**
  - The *repo-wide system-of-record* for experiments.
  - Optimized for **remembering/comparing work** (plan/sanity/results/decision + `RUN_METADATA.json`), and linking to heavy outputs elsewhere.

**Intended relationship**
- Workspaces produce the heavy outputs.
- Experiments record the intent, gates, results, decisions, and reproducibility metadata, and **link** to workspace outputs (and/or `tmp/agent/<TRK>/...` logs) by path.

**Rule of thumb**
- If it ends in a decision (kill/iterate/paper/go-live/scale) or you’ll want to compare it later: create an `EXP-*` folder.
- If it’s ad-hoc exploration or produces large intermediate artifacts: run it in a workspace, and link it from an `EXP-*` folder once it becomes “real”.

### Methods (self-updating playbook)

- `research/methods/METHODS.yml`
- `research/methods/USAGE_LOG.ndjson` (append-only)
- `research/methods/METHOD_SCORECARD.csv` (generated)
- Generator: `python3 research/methods/build_scorecard.py`

### Method discovery (cross-domain, user-approved)

The repo-wide catalog is intentionally extensible. When the agent hits a “method gap”, it should propose new methods and (optionally) ingest them into the registry.

- **Triggers**:
  - unknown pattern (no suitable method card exists yet)
  - stalled progress (multiple iterations with no new falsifier / no improved gate status)
  - promising-but-fragile (edge collapses under small perturbations)
  - high multiple-testing risk (“something worked” without a clean story)

- **Policy**: external web research is **user-approved only**.
  - The agent proposes 1–3 candidate methods + queries/keywords first.
  - After approval, it adds new method cards as `experimental` and logs usage.

- **Slash command**: `/research/method_discovery` (`.cursor/commands/research/method_discovery.md`)

### Assumptions (append-only)

- `research/ASSUMPTIONS.md`

---

## Modes (when to use which)

### Exploration (fast)

Use when you’re searching hypothesis space quickly.

Required minimum per experiment:
- hypothesis (mechanism + falsifier)
- data scope (instrument/timeframe/window)
- **Data Window Validity Gate** output in `sanity.md`
- quick result snapshot (vs trivial baseline)
- next step (expected information gain)

### Validation (strict)

Use when you want to say **“this works”** and make a promote/paper/live decision.

Required:
- `plan.md` populated with: null, baselines, OOS plan, cost model, robustness plan, tails/confounds
- results that explicitly address the Validation gates (see next section)

---

## Hard gates (what “Validation” must cover)

These are encoded (as guidance) in `.cursor/rules/quant_research_loop.mdc` and should be answered in `results.md`:

- **Data Window Validity Gate** (mandatory in both modes)
  - presence / coverage / non-degeneracy
  - hard-stop = mark **INVALID** (not “failed”) if window definition is wrong or empty
- **Leakage Gate**
  - features strictly prior to labels/horizon; add “leakage trap” tests if uncertain
- **Baseline Discipline**
  - do-nothing + naive/random-frequency + strong baseline when available (after costs)
- **OOS / Walk-forward**
  - time-based splits (no random shuffles without justification)
- **Costs & execution realism**
  - spread/commission/slippage proxy, and sensitivity where edge is small
- **Robustness**
  - at least two of: walk-forward stability, regime split, parameter perturbation, subsampling
- **Tail risk & concentration**
  - max DD, worst 1%/5%, concentration (top-N contributors)
- **Confounding checks**
  - test at least one suspected confounder for strong-looking results

---

## What’s automated vs what requires explicit action

### Automated (hooks)

Hooks are configured in `.cursor/hooks.json`.

- **Shell gating** (`.cursor/hooks/gate_shell.py`)
  - blocks dangerous commands
  - denies “naked backgrounding” (`cmd &`) unless a foreground watcher is included
  - (when enabled) enforces the workflow gate semantics below

- **Read-file gating** (`.cursor/hooks/gate_readfile.py`)
  - blocks sending sensitive files to the model
  - allows reading hook reports under `tmp/agent/_hooks/...`
  - allows reading `tmp/agent/<TRK>/last_cmd.log` for debug workflows

- **After-edit tracking** (`.cursor/hooks/record_after_edit.py`)
  - records what changed per conversation/generation and flags “changed_code”, “task_updated”, “current_updated”, “checkpoint_updated”, “results_updated”

- **Stop validation** (`.cursor/hooks/stop_validate.py`)
  - warns if the generation changed code but didn’t update task/CURRENT/checkpoint/results
  - appends durable command rollups into `docs/results/tracks/<TRK>/command_rollup.md`

### Requires explicit user/agent action (workflow artifacts)

The loop only achieves “spec outcomes” if these are kept up to date:

- **Create/update track CURRENT**
  - `docs/context/tracks/<TRK>/CURRENT.md`
- **Create a task envelope for non-trivial work**
  - `tasks/tracks/<TRK>/<TASKID>/{TASK.md,CONTEXT.md,evidence/links.md}`
- **Create checkpoints at milestones**
  - `docs/context/tracks/<TRK>/checkpoints/<CPID>.md`
- **Append decisions**
  - `docs/DECISIONS.MD` (tagged `[TRK: <TRK>]`)
- **Maintain experiments**
  - `research/experiments/EXP-.../` (plan/sanity/results/decision/RUN_METADATA)
- **Log method usage**
  - append to `research/methods/USAGE_LOG.ndjson`
  - regenerate `research/methods/METHOD_SCORECARD.csv`

---

## Workflow gate configuration (recommended)

The workflow gate is **off by default** (see `docs/RUNBOOK.md`).

Enable it via either:
- env: `CURSOR_WORKFLOW_GATE=1`, or
- file: `.cursor/workflow_gate.enabled`

Strict mode (blocks shell after code changes unless artifacts updated):
- env: `CURSOR_WORKFLOW_GATE_STRICT=1`, or
- file: `.cursor/workflow_gate.strict.enabled`

Suggested policy:
- **Exploration**: gate on, soft mode (reminders)
- **Validation**: gate on, consider strict mode (prevents “ran big test but didn’t record it”)

---

## How to run commands (logging + exit codes)

Prefer foreground runs with logs written under `tmp/agent/<TRK>/...`.

Recommended pattern (zsh/bash):

```bash
set -o pipefail
<your command> 2>&1 | tee tmp/agent/<TRK>/last_cmd.log
```

This prevents “silent success” where `tee` returns 0 even if the left side failed.

---

## When to use which `.cursor` command (practical)

These are guidance documents the agent can follow:

- **Scaffold an experiment**
  - Slash command: `/research/experiment_scaffold`
  - Spec: `.cursor/commands/research/experiment_scaffold.md`
  - Use when starting any new test you want to keep as a durable artifact.

- **Switch modes**
  - Slash command: `/research/mode_switch`
  - Spec: `.cursor/commands/research/mode_switch.md`
  - Use when promoting a promising idea into Validation, or relaxing back to Exploration.

- **Log method usage**
  - Slash command: `/research/methods_log`
  - Spec: `.cursor/commands/research/methods_log.md`
  - Use after meaningful runs (or when adopting a new method/technique worth retaining).

---

## Slash command walkthroughs (copy/paste)

Slash commands in this repo are **instruction templates** stored under `.cursor/commands/**`.

Typical usage pattern:
1) You type a slash command (e.g. `/task_new`) in the chat.
2) Then you send a follow-up message with the specific inputs (TRK name, objective, data scope, etc.).

### 1) Start a new research mission (new TRK + task envelope)

Type:
`/task_new`

Then send:

“Use TRK `MY_NEW_MISSION`. Objective: <one sentence>. Constraints: <bullets>. Create the task envelope + track CURRENT + initial checkpoint. Do not run shell commands yet.”

### 2) Scaffold an experiment (EXP folder + link from track CURRENT)

Type:
`/research/experiment_scaffold`

Then send:

“Create `EXP-YYYYMMDD-001` in Exploration mode. Link it from `docs/context/tracks/<TRK>/CURRENT.md` under Pointers as Active experiment.”

### 3) Switch to Validation mode (tighten gates before any “it works” claim)

Type:
`/research/mode_switch`

Then send:

“Switch this track to `Mode: Validation`. Ensure the active experiment `plan.md` includes: null, baselines (do-nothing + naive + strong baseline if available), OOS plan, cost assumptions + sensitivity, robustness plan (2+), tails/confounds, explicit falsifier.”

### 4) Run an experiment with safe logging (foreground + log + correct exit code)

Send:

“Run:
`set -o pipefail; <cmd> 2>&1 | tee tmp/agent/<TRK>/last_cmd.log`

Then update:
- `research/experiments/<EXP_ID>/RUN_METADATA.json` (command, timestamps, exit_code)
- `docs/results/tracks/<TRK>/latest.md` (commands + outcome + log path)
Do not paste large logs into chat; link the file path.”

### 5) Record decision + update methods registry

Type (decision log):
`/decisions`

Then send:

“Append a decision entry tagged `[TRK: <TRK>]` referencing `research/experiments/<EXP_ID>/decision.md` and what evidence would change the decision.”

Type (method usage log):
`/research/methods_log`

Then send:

“Log method usage:
- method_id: <...>
- experiment_id: <EXP_ID>
- why_used: <...>
- outcome: win/neutral/loss/invalid + delta vs baseline + confidence
- links: experiment folder, results.md, tmp/agent/<TRK>/last_cmd.log
Regenerate the scorecard via `python3 research/methods/build_scorecard.py`.”

### 6) Create a checkpoint (milestone snapshot)

Type:
`/checkpoint`

Then send:

“Create the next checkpoint for this track and update `docs/context/tracks/<TRK>/CURRENT.md` + `docs/context/INDEX.md`. Include evidence pointers and verification commands.”

---

## Notes on security and visibility

- `tmp/agent/**` contains raw logs and is generally **not sent to the model**.
  Exceptions:
  - hook reports under `tmp/agent/_hooks/reports/`
  - `tmp/agent/<TRK>/last_cmd.log` (allow-listed for debugging)
  If a large artifact is needed for reasoning, export a small summary into `docs/results/...` or `research/experiments/.../artifacts/`.

