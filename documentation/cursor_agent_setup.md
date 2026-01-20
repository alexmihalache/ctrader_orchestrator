# Cursor agent setup (technical)

This document describes the **custom Cursor agent workflow system** configured in this repo: rules, commands, hooks, skills, artifact directories, and the workflows (automatic vs human-in-the-loop) it enables.

It is the “how the agent operates here” companion to:
- `docs/RUNBOOK.md` (operational conventions)
- `documentation/quant_research_loop_workflow.md` (quant loop usage)
- `documentation/quant_research_agent_loop_spec.md` (desired research outcomes)

---

## 1) High-level architecture

### 1.1 Mental model

The agent is constrained to keep work **artifact-first**:

- **Tracks** capture current state and continuity across chats.
- **Tasks** capture per-request acceptance criteria and evidence pointers.
- **Checkpoints** are immutable milestones.
- **Results** are short summaries linking to raw logs.
- **Hooks** enforce safety, logging discipline, and non-silent execution.

### 1.2 Component diagram

```mermaid
flowchart TD
  user[User] --> cursor[CursorChat]
  cursor --> commands[SlashCommands]
  cursor --> hooks[CursorHooks]
  cursor --> rules[CursorRules]

  hooks --> gateShell[gate_shell.py]
  hooks --> gateRead[gate_readfile.py]
  hooks --> afterEdit[record_after_edit.py]
  hooks --> stopValidate[stop_validate.py]

  rules --> coreRules[CoreRules]
  rules --> researchRules[ResearchRules]

  commands --> taskCmds[TaskAndTrackCommands]
  commands --> researchCmds[ResearchCommands]
  commands --> opsCmds[OpsCommands]

  cursor --> repo[RepoArtifacts]
  repo --> ctxIndex[docs/context/INDEX.md]
  repo --> trackCurrent[docs/context/tracks/TRK/CURRENT.md]
  repo --> checkpoints[docs/context/tracks/TRK/checkpoints/]
  repo --> resultsLatest[docs/results/tracks/TRK/latest.md]
  repo --> decisions[docs/DECISIONS.MD]
  repo --> tasks[tasks/tracks/TRK/TASKID/]

  repo --> experiments[research/experiments/EXP-*/]
  repo --> methods[research/methods/]

  repo --> rawLogs[tmp/agent/TRK/]
  hooks --> rawLogs
```

---

## 2) Artifact directories (system of record)

### 2.1 Track system (continuity)

- **Index (track registry)**: `docs/context/INDEX.md`
  - Tracks list
  - `LastTouchedTrack` pointer
  - `LastCheckpoint` pointers per track

- **Per-track current state**: `docs/context/tracks/<TRK>/CURRENT.md`
  - Short snapshot: objective, current status, next actions, verify, stop criteria, pointers

- **Per-track checkpoints**: `docs/context/tracks/<TRK>/checkpoints/<CPID>.md`
  - Immutable milestone record: what changed, evidence, next actions, verify commands

- **Per-track results summary**: `docs/results/tracks/<TRK>/latest.md`
  - Short run summary, links to raw logs in `tmp/agent/<TRK>/...`

- **Decision log (repo-wide, append-only)**: `docs/DECISIONS.MD`
  - Each entry tagged `[TRK: <TRK>]`

- **Tasks (per-track)**: `tasks/tracks/<TRK>/<TASKID>/`
  - `TASK.md` (objective + acceptance + verification)
  - `CONTEXT.md` (only what the task needs + evidence pointers)
  - `evidence/links.md` (paths only)

### 2.2 Quant research loop artifacts (repo-wide)

These implement the outcomes of `documentation/quant_research_agent_loop_spec.md` in a way compatible with the track system.

- **Experiments**: `research/experiments/EXP-YYYYMMDD-NNN/`
  - System-of-record per experiment: plan/sanity/results/decision + reproducibility metadata (`RUN_METADATA.json`)

- **Methods registry**: `research/methods/`
  - `METHODS.yml` (catalog)
  - `USAGE_LOG.ndjson` (append-only usage history)
  - `METHOD_SCORECARD.csv` (generated rollup)
  - `build_scorecard.py` (generator; stdlib-only)

- **Assumptions log**: `research/ASSUMPTIONS.md` (append-only)

### 2.2.1 Workspaces vs experiments

This repo intentionally has **both**:

- **Workspaces**: `research/workspaces/<workspace>/...`
  - Working areas for execution and large outputs (often tool/phase-specific).
  - Expected to contain large artifacts under `artifacts/`, intermediate analysis files, and legacy outputs.
  - Optimized for **doing work**.

- **Experiments**: `research/experiments/EXP-YYYYMMDD-NNN/`
  - Repo-wide, uniform “experiment notebook entries”.
  - Contains: plan/sanity/results/decision + `RUN_METADATA.json`.
  - Optimized for **remembering and comparing work** across missions/tracks/workspaces.

They are meant to work together:
- Do heavy runs in a workspace.
- Record and link them in an `EXP-*` folder when you want durability, comparison, and decision logging.

### 2.3 Raw outputs (not a system of record)

- **Raw logs / large outputs**: `tmp/agent/<TRK>/...`
  - This is where long command output goes (e.g. `last_cmd.log`)
  - Canonical policy: **store path references in `docs/results/...`**, do not paste huge logs into chat

- **Hook audit and reports**: `tmp/agent/_hooks/`
  - `commands.jsonl` (append-only command audit, written at `beforeShellExecution`)
  - `reports/ROLLUP.md` (recent stop reports rollup)
  - `state.json` (per conversation/generation flags)

---

## 3) Automation vs human-in-the-loop

### 3.1 Auto-run (hooks)

Configured in `.cursor/hooks.json`:

- **beforeShellExecution** → `.cursor/hooks/gate_shell.py`
  - Blocks destructive commands
  - Denies “naked backgrounding” (`cmd &`) unless a foreground watcher is present
  - Emits guidance for long output logging
  - When workflow gate is enabled: enforces “update task/CURRENT/checkpoint at milestones” policy (soft by default, strict opt-in)

- **beforeReadFile** → `.cursor/hooks/gate_readfile.py`
  - Blocks sensitive paths from being sent to the model
  - Allows hook reports under `tmp/agent/_hooks/reports/**`
  - Allows `tmp/agent/<TRK>/last_cmd.log` for debugging workflows

- **afterFileEdit** → `.cursor/hooks/record_after_edit.py`
  - Tracks edited files per conversation/generation
  - Sets flags used by the workflow gate: `changed_code`, `task_updated`, `current_updated`, `checkpoint_updated`, `results_updated`

- **stop** → `.cursor/hooks/stop_validate.py`
  - Produces a stop report (warnings/errors) under `tmp/agent/_hooks/reports/`
  - Maintains a durable per-track command rollup: `docs/results/tracks/<TRK>/command_rollup.md`

### 3.2 Human-in-the-loop (explicit commands + required inputs)

The agent setup assumes the user will:
- pick or name a track when needed,
- provide an objective/data scope when starting work,
- decide when a milestone needs a checkpoint or decision entry.

The system provides **slash command templates** to make that fast and consistent.

---

## 4) Slash commands (what exists, when to use)

In Cursor, files under `.cursor/commands/**` are exposed as **slash commands**.

### 4.1 Planning and execution

- `/plan` → `.cursor/commands/plan.md`
  - Produces an explicit plan checklist + verification commands before editing code

- `/act` → `.cursor/commands/act.md`
  - Implement the agreed plan with minimal diffs and a verification step

### 4.2 Track/task discipline

- `/task_new` → `.cursor/commands/task_new.md`
  - Create/refresh task envelope + track CURRENT + initial checkpoint + update index
  - Use at the start of any non-trivial request

- `/task_begin` → `.cursor/commands/task_begin.md`
  - Wrapper that points to `/task_new` procedure; use when you want the agent to “satisfy the workflow gate first”

- `/checkpoint` → `.cursor/commands/checkpoint.md`
  - Create the next checkpoint and update track CURRENT + index; append decisions if a real tradeoff happened

- `/decisions` → `.cursor/commands/decisions.md`
  - Append a structured entry to `docs/DECISIONS.MD`

- `/ctx_refresh` → `.cursor/commands/ctx_refresh.md`
  - Refresh legacy `docs/context/CURRENT.MD` (pre-track; rarely used now)

### 4.3 Debugging and verification

- `/debug_last` → `.cursor/commands/debug_last.md`
  - Read `tmp/agent/<TRK>/last_cmd.log`, extract primary error, propose minimal fix, provide rerun commands

- `/run_checks` → `.cursor/commands/run_checks.md`
  - Propose minimum high-signal verification commands (build/test/smoke), avoid lint unless CI-blocking

### 4.4 Decision support

- `/fanout` → `.cursor/commands/fanout.md`
  - Generate 3 competing approaches, pros/cons, failure modes, verification cost

- `/fanin` → `.cursor/commands/fanin.md`
  - Select one approach with rationale + what is not being done + plan + verify + stop criteria

### 4.5 Research-specific commands

Under `.cursor/commands/research/**`:

- `/research/experiment_scaffold` → `.cursor/commands/research/experiment_scaffold.md`
  - Create `research/experiments/EXP-.../` and link it from track CURRENT

- `/research/mode_switch` → `.cursor/commands/research/mode_switch.md`
  - Declare Exploration vs Validation mode in track CURRENT and ensure required artifacts exist

- `/research/methods_log` → `.cursor/commands/research/methods_log.md`
  - Append usage record to `research/methods/USAGE_LOG.ndjson`, update `METHODS.yml` evidence, regenerate scorecard

- `/research/method_discovery` → `.cursor/commands/research/method_discovery.md`
  - When stuck or missing a suitable method card: propose candidate methods + search queries
  - External web research is **user-approved only**; after approval, ingest new methods as `experimental` and log usage

- `/research/cycle_spec` → `.cursor/commands/research/cycle_spec.md`
  - Draft a tight, testable “Cycle_XXX” research plan (objective, hypothesis, nulls, metrics, acceptance)

- `/research/log_entry` → `.cursor/commands/research/log_entry.md`
  - Write a structured research log entry for a latest run (what changed/stayed fixed/results/interpretation/next)

- `/research/scaffold_cbot` → `.cursor/commands/research/scaffold_cbot.md`
  - Scaffold a minimal cTrader cBot for a described strategy (full .cs output + how to run)

---

## 5) Rules (what applies where)

Rules live under `.cursor/rules/`.

### 5.1 Global rules (always applied)

- `.cursor/rules/00-core.mdc`
  - Minimal diffs, no hallucinated APIs, always include verification command(s)

- `.cursor/rules/01-value-budget.mdc`
  - Execution-first; do not chase lint/docs unless blocking or requested

### 5.2 Optional / scoped rules

These are activated contextually (based on file paths):

- `.cursor/rules/10-python.mdc`
  - Python standards for `**/*.py`

- `.cursor/rules/11-csharp-ctrader.mdc`
  - C# + cTrader guardrails for `**/*.cs`

- `.cursor/rules/quant_research_loop.mdc`
  - Applies to `research/experiments/**` and `research/methods/**`
  - Encodes Exploration vs Validation expectations and hard gates

- `.cursor/rules/simons_research.mdc` and `.cursor/rules/alpha_research.mdc`
  - Legacy/scoped research methodology for `research/workspaces/research_1/simons_approach/**`
  - Useful as reference; not the only research workflow

- `.cursor/rules/02-task-envelope.mdc` and `.cursor/rules/03-context-and-decisions.mdc`
  - Legacy scope (points at `.cursor/project/**`); still conceptually relevant but canonical artifacts are now under `docs/` + `tasks/`

---

## 6) Skills (agent procedures)

Skills are under `.cursor/skills/` and act as “known-good procedural playbooks”.

- **Track Router** (`.cursor/skills/track-router/SKILL.md`)
  - Deterministically selects TRK (explicit user TRK → task TRK → `LastTouchedTrack` → create new)

- **Track Context Harness** (`.cursor/skills/track-context-harness/SKILL.md`)
  - Defines canonical artifacts + evidence discipline (commands + outcomes or log paths)

- **Track Checkpoint Writer** (`.cursor/skills/track-checkpoint-writer/SKILL.md`)
  - Mechanical checkpoint procedure (CPID format, files to update)

- **Track Results Summarizer** (`.cursor/skills/track-results-summarizer/SKILL.md`)
  - Keeps `docs/results/tracks/<TRK>/latest.md` short and link-heavy

- **Task Context Envelope** (`.cursor/skills/task-context-envelope/SKILL.md`)
  - Creates per-task folder and links it from track CURRENT

- **Debug Last** (`.cursor/skills/debug-last/SKILL.md`)
  - Tails `tmp/agent/<TRK>/last_cmd.log`, extracts primary error, proposes minimal fix, provides rerun commands

- **Portable Context Pack Builder** (`.cursor/skills/portable-context-pack/SKILL.md`)
  - Builds a portable pack under `docs/context/packs/` for handoff/resume (without copying huge logs)

- **Chat Dump on Checkpoint** (`.cursor/skills/chat-dump-on-checkpoint/SKILL.md`)
  - Present but disabled by policy; use command logging + rollups instead

---

## 7) Workflow gate (configuration + intent)

The workflow gate is controlled by:
- file: `.cursor/workflow_gate.enabled` (present in this repo)
- env: `CURSOR_WORKFLOW_GATE=1`

Strict mode (optional):
- file: `.cursor/workflow_gate.strict.enabled`
- env: `CURSOR_WORKFLOW_GATE_STRICT=1`

Behavior:
- **Soft mode (default)**: allows commands but warns when code changes happened without task/CURRENT/checkpoint updates
- **Strict mode**: blocks further shell commands until task/CURRENT/checkpoint are updated in the same generation

Rationale:
- Prevent “ran big run but didn’t record it” drift
- Maintain resumability across chats

---

## 8) File visibility and security (model vs human)

`.cursor/hooks/gate_readfile.py` and `.cursorignore` work together to prevent accidental leakage:

- Generally blocked from model context:
  - `tmp/agent/**` (raw outputs)
  - secrets: `.env`, private keys, `*.pem`, `*.p12`, etc.

- Explicitly allowed:
  - hook reports: `tmp/agent/_hooks/reports/**`
  - hook state: `tmp/agent/_hooks/state.json`
  - debug log: `tmp/agent/<TRK>/last_cmd.log` (so `/debug_last` works)

Practical implication:
- If a raw artifact is needed for reasoning, export a small summary into:
  - `docs/results/tracks/<TRK>/latest.md`, or
  - `research/experiments/<EXP_ID>/artifacts/`

---

## 9) Canonical workflows (with slash commands)

### 9.1 “Start work safely” (task + track + checkpoint first)

Human-in-loop:
1) Choose or name the track (`TRK`)
2) Provide a concrete objective + acceptance criteria

Commands:
- `/task_new`
- (then) `/plan` → `/act`

Example sequence:
1) Type: `/task_new`
2) Send:
   - “Use TRK `ALPHA_DISCOVERY_V2`. Objective: … Acceptance: … Verification: …”
3) Type: `/plan`
4) After plan approval, type: `/act`

### 9.2 “Run something long” (logs + evidence discipline)

Human-in-loop:
- Provide the command and the success criteria.

Agent run pattern:

```bash
set -o pipefail
<cmd> 2>&1 | tee tmp/agent/<TRK>/last_cmd.log
```

Then:
- Update `docs/results/tracks/<TRK>/latest.md` with:
  - when, command(s), outcome, log path
- Update `research/experiments/<EXP_ID>/RUN_METADATA.json` if the run belongs to an experiment

### 9.3 “Debug the last failure”

Commands:
- `/debug_last`

Prerequisite:
- the run wrote `tmp/agent/<TRK>/last_cmd.log`

Outcome:
- primary error extracted + minimal fix + rerun commands + success criteria

### 9.4 “Checkpoint a milestone”

Commands:
- `/checkpoint`

Human-in-loop inputs to include:
- what changed (1–3 bullets)
- evidence pointer(s) (log path, outputs)
- next actions (ranked)
- verification command(s)

### 9.5 Quant research loop (experiment + methods registry)

Commands:
- `/research/experiment_scaffold`
- `/research/mode_switch`
- `/research/methods_log`

Workflow:
1) Create an experiment folder and link it from track CURRENT
2) Run (Exploration or Validation) with logged output
3) Record decision (experiment `decision.md` + `docs/DECISIONS.MD`)
4) Log method usage and regenerate scorecard

---

## 10) Visual workflows (sequence diagrams)

### 10.1 Task lifecycle (human-in-loop + automated hooks)

```mermaid
sequenceDiagram
  participant User as User
  participant Cursor as Cursor
  participant Hooks as Hooks
  participant Repo as RepoArtifacts

  User->>Cursor: /task_new + inputs(TRK,objective,verify)
  Cursor->>Repo: write tasks/TRK/TASKID/*
  Cursor->>Repo: update docs/context/tracks/TRK/CURRENT.md
  Cursor->>Repo: write checkpoint CPID-001
  Cursor->>Repo: update docs/context/INDEX.md

  User->>Cursor: /plan then /act
  Cursor->>Repo: code edits
  Hooks-->>Repo: record_after_edit flags

  User->>Cursor: run command (foreground + tee)
  Hooks-->>Repo: beforeShellExecution audit
  Cursor->>Repo: tmp/agent/TRK/last_cmd.log
  Hooks-->>Repo: stop_validate report + command_rollup

  User->>Cursor: /checkpoint
  Cursor->>Repo: checkpoint + CURRENT + INDEX updates
```

### 10.2 Quant experiment loop

```mermaid
flowchart TD
  start[StartMission(TRK)] --> exp[ScaffoldExperiment(EXP)]
  exp --> mode[Mode(ExplorationOrValidation)]
  mode --> run[RunWithLogs]
  run --> sanity[UpdateSanityAndResults]
  sanity --> decide[WriteDecision]
  decide --> logDec[AppendDecisionLog]
  decide --> logMethod[AppendMethodUsage]
  logMethod --> scorecard[RegenerateScorecard]
  scorecard --> checkpoint[CheckpointMilestone]
```

---

## 11) Secondary utility tooling (adjacent to the agent)

These are not “agent workflow” components, but are commonly used in agent-driven work:

- **Research workspaces + catalog**
  - `research/workspaces/` holds multiple research environments
  - `research/catalog/rebuild_catalog.py` builds an index over workspace exports

- **DuckDB UI (local)**
  - `research/duckdb_ui/` provides a local UI for browsing results

- **Orchestrator CLI / harness**
  - `run_cli.py` is a primary entry point for orchestrated runs (varies by task)

---

## 12) Legacy / migration notes

There is a legacy context system under `.cursor/project/**` (pre-track migration). The canonical artifacts are now:
- `docs/context/**`
- `docs/results/**`
- `tasks/**`

Use `.cursor/project/**` as historical reference only.

