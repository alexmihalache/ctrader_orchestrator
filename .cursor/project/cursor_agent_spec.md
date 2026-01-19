# Cursor Track-Aware Context System

**Comprehensive handoff spec for an agent to implement inside an existing repo**
Target repo: `<repo_root>`

This spec defines a **generic** (domain-agnostic) system for:

* **Tracks** (separate workstreams with isolated context)
* **Task-specific contexts** (portable “mini-context” per task)
* **Portable Context Packs** (handoff/resume bundles)
* **Dynamic context discovery discipline** (logs/results go to files, not chat)
* **Minimal always-on rules** + **scoped rules**
* **Agent Skills** (auto-loadable playbooks)
* **Commands** (optional manual entry points; skills are the primary mechanism)

It intentionally does **not** create domain tracks (no “alpha”, “tickcoll”, etc.). Tracks are created on demand during sessions.

---

## 0) What problem this solves

### Failure modes you’ve already hit

1. **Context bleed:** one `docs/context/CURRENT.MD` gets polluted with unrelated work, agent applies wrong assumptions.
2. **Context bloat:** long tool outputs / logs consume tokens, agent starts summarizing and losing details.
3. **Non-reproducible agent work:** “it works” without command/evidence, cannot resume accurately after a reset.
4. **Manual workflow fatigue:** you don’t want to remember to run `/checkpoint` etc.

### Core design response

* Make context **track-aware** and **artifact-first**.
* Keep always-on rules **tiny**.
* Encode workflow as **Skills**, not giant rules.
* Use file-based discipline: **raw outputs in ignored folders**, **summaries in indexed folders**.
* Add **portable packs** for handoff/resume.

This directly aligns with Cursor’s “dynamic context discovery” approach: turning long tool responses into files, treating terminal sessions as files, and loading only what’s needed. ([Cursor][1])

---

## 1) Definitions (important and unambiguous)

### Track (TRK)

A **workstream** within the same repo that needs its own context lifecycle (CURRENT/checkpoints/results). Examples (generic): `INGEST`, `RESEARCH`, `UI`, `OPS`, `EXEC`.
**Tracks are not created ahead of time**. The agent creates a track when needed.

### Task

A scoped piece of work under a track. Tasks have:

* Objective / acceptance criteria
* Verification commands
* Stop criteria
* A **task-local context slice** (`CONTEXT.md`) that is small and link-heavy

### Kernel-derived ideas (what they are and why use them)

These are patterns borrowed from an “agent kernel” mindset:

* **Checkpointing:** immutable snapshots with evidence and next steps.

  * Why: makes progress resumable; prevents hallucinated “state”.
* **Session IDs:** lightweight identifiers to prevent mixing states across sessions.

  * Why: you can restart chats and still know “what is current”.
* **Task envelopes:** explicit objective/constraints/touchpoints/verify/stop.

  * Why: prevents scope creep and random refactors.

---

## 2) Target end-state folder tree (generic, no domain tracks)

### New/updated structure (top-level relevant only)

```
ctrader_orchestrator/
├── .cursor/
│   ├── rules/
│   ├── commands/
│   └── skills/
├── docs/
│   ├── context/
│   │   ├── INDEX.md
│   │   ├── tracks/
│   │   │   └── _TEMPLATE_TRACK_/
│   │   │       ├── CURRENT.md
│   │   │       └── checkpoints/
│   ├── results/
│   │   ├── INDEX.md
│   │   └── tracks/
│   │       └── _TEMPLATE_TRACK_/
│   │           └── latest.md
│   ├── DECISIONS.md
│   └── RUNBOOK.md
├── tasks/
│   ├── tracks/
│   │   └── _TEMPLATE_TRACK_/
│   │       └── _templates/
│   │           ├── TASK.md
│   │           ├── CONTEXT.md
│   │           └── evidence_links.md
│   └── TEMPLATE.MD   (existing; keep or deprecate)
├── tmp/
│   └── agent/
│       └── .keep
├── .cursorignore
└── .gitignore
```

**Important:** `_TEMPLATE_TRACK_` is a template folder only. The agent does **not** instantiate real tracks unless a session needs them.

---

## 3) Artifacts and contracts (source of truth)

### 3.1 Global context router

`docs/context/INDEX.md`
A tiny switchboard that lists:

* PCID (repo constant)
* Known tracks and links
* `LastTouchedTrack`
* Last checkpoint per track (optional)
* Latest pack per track (optional)

This file is what you open when resuming after context loss.

### 3.2 Track current (per track)

`docs/context/tracks/<TRK>/CURRENT.md`
This is the “live state” for that track only. It must be short and link-heavy.

### 3.3 Track checkpoints (per track)

`docs/context/tracks/<TRK>/checkpoints/<CPID>.md`
Immutable snapshots with:

* What changed
* Files changed
* Evidence (commands + log paths)
* Decisions links
* Next actions
* Verification commands

### 3.4 Decisions log (global, append-only)

`docs/DECISIONS.MD`
Every entry must be tagged with `[TRK: <TRK>]` so cross-track knowledge can exist without mixing track state.

### 3.5 Results summaries (per track)

`docs/results/tracks/<TRK>/latest.md`
Short, indexed summaries; raw outputs must not go here.

### 3.6 Raw logs and long outputs (gitignored)

`tmp/agent/<TRK>/...` (or `tmp/agent/<TASKID>/...`)
Long outputs go to files; agent references them (paths), doesn’t paste them into chat. This matches Cursor’s dynamic context discovery pattern. ([Cursor][1])

---

## 4) IDs and naming conventions

### Repo constant

* `PCID`: stable constant, set once (example: `CTRADER-ORCH`). The agent should read existing project name and set PCID once in `docs/context/INDEX.md`.

### Track IDs

* `TRK`: uppercase alnum/underscore (e.g., `OPS`, `RESEARCH`, `INGEST_PIPELINE`)

### Session IDs

* `SCID`: `YYYY-MM-DDX` (X = A/B/C…)
* SCID is per track session; can be reused across tracks without collision because TRK disambiguates.

### Checkpoint IDs

* `CPID`: `<TRK>-<SCID>-NNN` where `NNN` is 001/002/003…

### Task IDs

* `TASKID`: `<TRK>-<SCID>-<slug>` where slug is kebab-case.

---

## 5) Cursor rules: what to change in this repo

You already have:

* `.cursor/rules/00-core.mdc` (alwaysApply true)
* `.cursor/rules/01-value-budget.mdc` (alwaysApply true)
* `.cursor/rules/02-task-envelope.mdc`
* `.cursor/rules/03-context-and-decisions.mdc`
* language rules + research rules

### Required rule changes (generic)

#### 5.1 Keep always-on tiny (2 files only)

**Do not add more alwaysApply rules.**
Reduce token waste.

**00-core.mdc** should only contain universal guardrails:

* don’t hallucinate repo facts
* search-first
* minimal diffs
* no mass refactors

**01-value-budget.mdc** should be the token governor:

* execution-first
* don’t chase lint unless blocking
* long output to file

#### 5.2 Fix the “scoped but effectively always-on” problem

If `02-task-envelope.mdc` currently applies to `**/*`, change it to only apply to:

* `tasks/**`
* `docs/context/**`
* `docs/results/**`
  That avoids constant injection.

#### 5.3 Update 03-context-and-decisions to be track-aware

It should mention:

* global INDEX.md
* per-track CURRENT/checkpoints/results
* append-only decisions tagging

#### 5.4 Research-specific rules

You currently have `alpha_research.mdc` and `simons_research.mdc`. This spec does **not** remove them, but it requires:

* They must **not** be alwaysApply.
* They should be **thin routers** pointing to long playbooks in docs, not giant rule bodies (to avoid context bloat). This mirrors “put big knowledge in files; rules are routers”. ([Cursor][1])

---

## 6) Skills (primary automation mechanism)

Cursor’s dynamic context discovery explicitly supports the Agent Skills open standard. ([Cursor][1])
Skills are stored as folders with `SKILL.md` containing YAML frontmatter + instructions. ([GitHub Docs][2])

### Skill set to implement (generic)

Create these folders under `.cursor/skills/`:

1. `track-router/` – chooses active track deterministically
2. `track-context-harness/` – enforces artifact workflow
3. `track-checkpoint-writer/` – mechanical checkpointing
4. `track-results-summarizer/` – writes `docs/results/.../latest.md`
5. `task-context-envelope/` – creates task folder + TASK/CONTEXT/evidence links
6. `portable-context-pack/` – builds a portable context pack snapshot
7. `debug-last/` – tail log and propose minimal fix (pairs with Cursor Debug Mode concept) ([Cursor][3])

**Important:** these skills must be generic and must not hardcode any track names.

---

## 7) Commands (optional manual entry points)

You already have commands under `.cursor/commands/`:

* `plan.md`, `act.md`, `fanin.md`, `fanout.md`, `run_checks.md`, `task_new.md`, `decisions.md`, `ctx_refresh.md`
  Keep them, but tighten them if they cause token bloat.

Add two new commands (generic):

* `checkpoint.md`
* `debug_last.md`

Even if you don’t want manual usage, keeping commands as “escape hatches” is useful.

---

## 8) Portable contexts and task-specific contexts

### Task-specific context

Every non-trivial task should get a folder:
`tasks/tracks/<TRK>/<TASKID>/`
containing:

* `TASK.md` (envelope)
* `CONTEXT.md` (mini-current slice)
* `evidence/links.md` (paths to logs/artifacts)

This is the “task-local” context, portable and stable.

### Portable context packs

Create:
`docs/context/packs/PACK-<YYYY-MM-DD>-<TRK>-NNN/`
containing:

* `PACK.md` (resume instructions)
* `manifest.json` (machine-readable)
* `artifacts/` snapshots (CURRENT/checkpoint/decisions excerpt/results/task)

This makes handoff/resume across chats/branches/repo copies reliable.

---

## 9) Implementation plan (agent-executable)

### Phase 1 — Add/Update ignore files (prevent indexing noise)

1. Create `.cursorignore` at repo root (if missing) and add:

   * `.venv`, `node_modules`, `__pycache__`, build artifacts
   * large data formats: `.parquet`, `.duckdb`, `.csv`, `.log`
   * `tmp/agent/**`
2. Update `.gitignore` to ignore:

   * `tmp/agent/`
   * `.env`, `.env.*`
   * any local-only files you already ignore

### Phase 2 — Create the new artifact directories (template-first)

1. Create:

   * `docs/context/INDEX.md`
   * `docs/context/tracks/_TEMPLATE_TRACK_/CURRENT.md`
   * `docs/context/tracks/_TEMPLATE_TRACK_/checkpoints/.keep`
   * `docs/results/INDEX.md`
   * `docs/results/tracks/_TEMPLATE_TRACK_/latest.md`
   * `docs/context/packs/.keep`
   * `tasks/tracks/_TEMPLATE_TRACK_/_templates/{TASK.md,CONTEXT.md,evidence_links.md}`
   * `tmp/agent/.keep`
2. Do **not** create real tracks.

### Phase 3 — Migrate existing artifacts

You currently have:

* `docs/context/CURRENT.MD`
* `docs/DECISIONS.MD`

Actions:

1. Standardize filenames to one convention:

   * Use `docs/context/INDEX.md` and `docs/DECISIONS.MD` (recommended)
2. Move/rename:

   * `docs/DECISIONS.MD` → `docs/DECISIONS.MD` (case normalization)
   * `docs/context/CURRENT.MD`:

     * Keep as a legacy file OR
     * Convert into an initial global INDEX pointer and/or template content
3. Ensure no information is lost: if migrating, copy legacy content to:

   * `docs/context/LEGACY_CURRENT.md` (optional)
   * and put a short pointer inside `docs/context/INDEX.md`

### Phase 4 — Rules refactor (token win)

1. Ensure only `00-core.mdc` and `01-value-budget.mdc` are `alwaysApply: true`.
2. Change `02-task-envelope.mdc` globs to only apply to `tasks/**` and context/result docs.
3. Update `03-context-and-decisions.mdc` to reflect the new track-aware structure.
4. Ensure research rules (if kept) are not alwaysApply and are router-style.

### Phase 5 — Add skills (the actual automation)

Create the skills folders and SKILL.md files exactly as specified in Section 10.

### Phase 6 — Add commands (optional)

Add:

* `.cursor/commands/checkpoint.md`
* `.cursor/commands/debug_last.md`

### Phase 7 — Add RUNBOOK

Create `docs/RUNBOOK.md` describing:

* long output to file pattern
* resume workflow (INDEX → track CURRENT)
* how to create a new track on demand
* how packs work

### Phase 8 — Acceptance verification

This is considered implemented when:

1. Repo has global INDEX + templates for tracks/results/tasks.
2. Agent can create a new track on demand without mixing other tracks.
3. Long output discipline is in place (tmp/agent + summaries in docs/results).
4. Checkpoints exist as immutable snapshots with commands/evidence.
5. Portable packs can be created and used to resume.
6. Always-on rules remain tiny.

---

## 10) Exact file contents to implement

### 10.1 `.cursorignore` (create or update)

```gitignore
**/bin/**
**/obj/**
**/.venv/**
**/node_modules/**
**/__pycache__/**

# Large/raw artifacts (keep summaries in docs/results)
**/*.parquet
**/*.duckdb
**/*.csv
**/*.tsv
**/*.zip
**/*.tar
**/*.gz

# Raw logs and agent temp
**/*.log
tmp/agent/**

# Generated reports
**/report.html
**/reports/**
```

### 10.2 `.gitignore` (append)

```gitignore
tmp/agent/
.env
.env.*
```

---

## 10.3 Artifacts

### `docs/context/INDEX.md`

```md
PCID: CTRADER-ORCH

# Tracks
# Add new tracks on demand. Each track must have:
# - docs/context/tracks/<TRK>/CURRENT.md
# - docs/context/tracks/<TRK>/checkpoints/
# - docs/results/tracks/<TRK>/latest.md

Tracks:
- _TEMPLATE_TRACK_ → docs/context/tracks/_TEMPLATE_TRACK_/CURRENT.md

LastTouchedTrack: _TEMPLATE_TRACK_

LastCheckpoint:
- _TEMPLATE_TRACK_: (none)

LatestPack:
- _TEMPLATE_TRACK_: (none)
```

### `docs/context/tracks/_TEMPLATE_TRACK_/CURRENT.md`

```md
PCID: CTRADER-ORCH
TRK: _TEMPLATE_TRACK_
SCID: YYYY-MM-DDA
CPID: _TEMPLATE_TRACK_-YYYY-MM-DDA-001

# Objective
(1–3 lines)

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/<TRK>/
- summaries -> docs/results/tracks/<TRK>/latest.md

# Current status
- ...

# Next actions
1) ...
2) ...

# Verification (minimum)
- Command:
- Success criteria:

# Stop criteria
- ...

# Pointers
- Latest checkpoint: docs/context/tracks/<TRK>/checkpoints/<CPID>.md
- Latest results: docs/results/tracks/<TRK>/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: <TRK>])
- Tasks: tasks/tracks/<TRK>/
- Related (optional): links to other track checkpoints/decisions
```

### `docs/results/INDEX.md`

```md
Results index (pointers only)

- Track templates: docs/results/tracks/_TEMPLATE_TRACK_/latest.md
- Real tracks should be added as they are created.
```

### `docs/results/tracks/_TEMPLATE_TRACK_/latest.md`

```md
TRK: _TEMPLATE_TRACK_
Last updated: YYYY-MM-DD

Last run:
- When:
- Command(s):
- Outcome:

Artifacts (paths only):
- tmp/agent/<TRK>/last_cmd.log

Related checkpoint:
- docs/context/tracks/<TRK>/checkpoints/<CPID>.md
```

### `docs/DECISIONS.MD` (if you’re renaming from DECISIONS.MD)

```md
# Decisions (append-only)

## YYYY-MM-DDA-D001 [TRK: <TRK>] <title>
Context:
Decision:
Alternatives:
Why:
Consequences:
```

### `docs/RUNBOOK.md`

```md
# Runbook

## Long output convention (dynamic context discovery)
Write long output to a file under tmp/agent/<TRK>/ and reference it by path.

Examples:
- <cmd> 2>&1 | tee tmp/agent/<TRK>/last_cmd.log
- tail -200 tmp/agent/<TRK>/last_cmd.log

## Resume convention
1) Open docs/context/INDEX.md
2) Select the correct track (LastTouchedTrack or explicit)
3) Open docs/context/tracks/<TRK>/CURRENT.md
4) Continue from Next actions

## Creating a new track
When work is unrelated to existing tracks:
- create docs/context/tracks/<TRK>/CURRENT.md using the template
- create docs/context/tracks/<TRK>/checkpoints/
- create docs/results/tracks/<TRK>/latest.md
- add it to docs/context/INDEX.md
```

---

## 10.4 Task templates (generic)

### `tasks/tracks/_TEMPLATE_TRACK_/_templates/TASK.md`

```md
TRK: _TEMPLATE_TRACK_
TASKID: _TEMPLATE_TRACK_-YYYY-MM-DDA-<slug>
SCID: YYYY-MM-DDA

# Objective

# Constraints / Non-goals

# Touchpoints (files/modules)

# Acceptance criteria

# Verification commands

# Stop criteria
```

### `tasks/tracks/_TEMPLATE_TRACK_/_templates/CONTEXT.md`

```md
PCID: CTRADER-ORCH
TRK: _TEMPLATE_TRACK_
TASKID: _TEMPLATE_TRACK_-YYYY-MM-DDA-<slug>
SCID: YYYY-MM-DDA
CPID-BASE: _TEMPLATE_TRACK_-YYYY-MM-DDA-001

# Task objective
(one line)

# Relevant state (only what this task needs)
- ...

# Inputs
- Files:
- Assumptions:
- Data window (if relevant):

# Outputs expected
- Files to change:
- Artifacts to produce:

# Evidence pointers (paths only)
- Logs: tmp/agent/<TRK>/...
- Results: docs/results/tracks/<TRK>/latest.md
- Checkpoints: docs/context/tracks/<TRK>/checkpoints/...
- Decisions: docs/DECISIONS.MD#...
```

### `tasks/tracks/_TEMPLATE_TRACK_/_templates/evidence_links.md`

```md
# Evidence links (paths only)

- tmp/agent/<TRK>/last_cmd.log
- (add other relevant paths)
```

---

## 10.5 Skills (exact SKILL.md files)

> Place these under `.cursor/skills/<skill-name>/SKILL.md`

### Skill 1: Track Router

`.cursor/skills/track-router/SKILL.md`

```md
---
name: Track Router
description: Determine the active track (TRK) for this work, then load its CURRENT.md. Create a new track if none fits. Prevent cross-track context bleed.
---

# Selection algorithm (deterministic)
1) If user request explicitly names a track, use it as TRK.
2) Else if a referenced task file exists and contains "TRK: <TRK>", use that.
3) Else read docs/context/INDEX.md and use LastTouchedTrack.
4) If none exists or request is clearly unrelated, create a new TRK and register it.

# Creating a new track (only when needed)
- Create docs/context/tracks/<TRK>/CURRENT.md based on the template in _TEMPLATE_TRACK_.
- Create docs/context/tracks/<TRK>/checkpoints/ (add .keep).
- Create docs/results/tracks/<TRK>/latest.md based on template.
- Add it to docs/context/INDEX.md under Tracks.
- Set LastTouchedTrack: <TRK>.

# After selecting TRK
- Read docs/context/tracks/<TRK>/CURRENT.md and proceed from Next actions.
- Do not modify other track CURRENT/checkpoints/results unless explicitly instructed.
```

### Skill 2: Track Context Harness

`.cursor/skills/track-context-harness/SKILL.md`

```md
---
name: Track Context Harness
description: Enforce track-aware artifact workflow: CURRENT/checkpoints/results/logs/decisions. Use for multi-step work, long sessions, and anything involving commands.
---

# Canonical artefacts
- docs/context/INDEX.md
- docs/context/tracks/<TRK>/CURRENT.md (short)
- docs/context/tracks/<TRK>/checkpoints/<CPID>.md (immutable)
- docs/results/tracks/<TRK>/latest.md (short, indexable)
- docs/DECISIONS.MD (append-only, tagged [TRK: <TRK>])
- tmp/agent/<TRK>/ (raw logs/outputs)

# Evidence discipline
Any "works/fixed/passes" claim must include:
- exact command(s) + observed outcome, OR
- log path under tmp/agent/<TRK>/

# Long output rule
Never paste huge logs in chat. Write to tmp/agent/<TRK>/... and reference by path.

# Cross-track rule
Never merge contexts across tracks. Cross-pollination is via explicit links to other track checkpoints or decision entries.
```

### Skill 3: Task Context Envelope

`.cursor/skills/task-context-envelope/SKILL.md`

```md
---
name: Task Context Envelope
description: Create/update a task folder with TASK.md + CONTEXT.md (mini-context) + evidence links. Link task from the active track CURRENT.md.
---

# When to use
- Multi-file change
- Any work requiring commands/tests/backtests
- Any work that needs acceptance criteria or verification

# Procedure
1) Determine TRK via Track Router.
2) Create tasks/tracks/<TRK>/<TASKID>/ with:
   - TASK.md (use template)
   - CONTEXT.md (use template; keep short)
   - evidence/links.md (paths only)
3) Add a pointer to this task in docs/context/tracks/<TRK>/CURRENT.md under Pointers.

# Constraints
- CONTEXT.md must stay small; link to checkpoints/results instead of copying content.
```

### Skill 4: Track Checkpoint Writer

`.cursor/skills/track-checkpoint-writer/SKILL.md`

```md
---
name: Track Checkpoint Writer
description: Create an immutable checkpoint at milestones. Updates track CURRENT.md and global INDEX.md. Records decisions when tradeoffs occur.
---

# When to checkpoint
- acceptance criteria met
- tests/build succeed after multi-file change
- switching approach
- ending session
- architectural/research-validity tradeoff occurred

# CPID format
<TRK>-<SCID>-NNN (NNN increments)

# Mechanical procedure
1) Determine TRK (Track Router).
2) Read docs/context/tracks/<TRK>/CURRENT.md to get SCID and current CPID.
3) Increment NNN (or create -001 if first for this SCID).
4) Write docs/context/tracks/<TRK>/checkpoints/<CPID>.md:
   - What changed
   - Files changed
   - Evidence/results (commands + tmp/agent/<TRK>/ paths)
   - Decisions links (if any)
   - Next actions
   - Verification commands
5) Update docs/context/tracks/<TRK>/CURRENT.md:
   - set CPID to new CPID
   - update status/next actions
   - update pointers
6) Update docs/context/INDEX.md:
   - LastTouchedTrack: <TRK>
   - LastCheckpoint for <TRK>: <CPID>
7) If a real tradeoff occurred, append to docs/DECISIONS.MD tagged [TRK: <TRK>].

# Output
List files modified and suggest commit prefix "<CPID>: ..."
```

### Skill 5: Track Results Summarizer

`.cursor/skills/track-results-summarizer/SKILL.md`

```md
---
name: Track Results Summarizer
description: After meaningful runs/tests/backtests, write a short indexable summary to docs/results/tracks/<TRK>/latest.md and link raw artifacts in tmp/agent/<TRK>/.
---

# Procedure
1) Determine TRK (Track Router).
2) Update docs/results/tracks/<TRK>/latest.md with:
   - When
   - Commands run
   - Outcome/metrics
   - Caveats/assumptions (if relevant)
   - Paths to tmp/agent/<TRK>/ artifacts
   - Pointer to latest checkpoint

# Constraints
- Keep it short.
- Do not paste raw logs; only paths.
```

### Skill 6: Portable Context Pack Builder

`.cursor/skills/portable-context-pack/SKILL.md`

```md
---
name: Portable Context Pack Builder
description: Build a portable context pack for handoff/resume across chats/branches/repos. Snapshots minimal track/task state and provides a single PACK.md entry point.
---

# When to use
- handoff to another agent/person
- switching branches/repos
- before a long break
- when resuming will be fragile without a bundle

# Create folder
docs/context/packs/PACK-<YYYY-MM-DD>-<TRK>-NNN/

# Contents
- PACK.md: purpose + resume steps
- manifest.json: machine-readable metadata + included files + source paths
- artifacts/:
  - CURRENT.md snapshot
  - latest checkpoint snapshot (or chosen one)
  - decisions excerpt (relevant only)
  - results latest snapshot
  - task TASK/CONTEXT snapshots (if task-scoped pack)

# Rules
- Do not copy large raw logs/data unless tiny.
- Link to tmp/agent/<TRK>/ paths instead.
```

### Skill 7: Debug Last (pairs with Debug Mode)

`.cursor/skills/debug-last/SKILL.md`

```md
---
name: Debug Last
description: When a command fails, tail the last log (tmp/agent/<TRK>/last_cmd.log), identify the primary error, propose the minimal fix, and provide rerun commands with success criteria.
---

# Procedure
1) Determine TRK (Track Router).
2) Read tail (~200 lines) of tmp/agent/<TRK>/last_cmd.log (or ask for log path if missing).
3) Extract the primary error + 1–2 likely root causes.
4) Propose the smallest fix possible.
5) Provide exact rerun command(s) + what success looks like.

# Constraints
- No refactors unless required.
- No new deps unless unavoidable.
```

---

## 10.6 Commands (add these two)

### `.cursor/commands/checkpoint.md`

```md
Create a checkpoint mechanically:
- Determine TRK using Track Router
- Increment CPID
- Write docs/context/tracks/<TRK>/checkpoints/<CPID>.md
- Update docs/context/tracks/<TRK>/CURRENT.md and docs/context/INDEX.md
- Append docs/DECISIONS.MD entry if tradeoff occurred
Output modified files and commit prefix "<CPID>: ..."
```

### `.cursor/commands/debug_last.md`

```md
Debug the last failure:
- Determine TRK
- Tail tmp/agent/<TRK>/last_cmd.log
- Identify primary error
- Minimal fix
- Rerun commands + success criteria
```

---

## 11) Acceptance criteria (agent must self-check)

The implementation is correct if:

1. Only `00-core.mdc` and `01-value-budget.mdc` are alwaysApply.
2. The repo contains:

   * `docs/context/INDEX.md`
   * track templates under `docs/context/tracks/_TEMPLATE_TRACK_`
   * results templates under `docs/results/tracks/_TEMPLATE_TRACK_`
   * pack folder `docs/context/packs/`
   * skills under `.cursor/skills/`
3. Agent can create a new track on demand without any hardcoded track names.
4. Raw logs live in `tmp/agent/` and are ignored; summaries live in `docs/results/`.
5. Checkpoints are immutable and include evidence commands/log paths.
6. Decisions are global and tagged `[TRK: ...]`.
7. Portable packs can be created (folder + PACK.md + manifest.json + artifacts snapshots).

---

## 12) References (URLs actually read)

| Concept adapted                                                                                                                                                     | Source                                               | URL                                                                                                                                                                                |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Dynamic context discovery patterns: turning long tool responses into files, treating terminal sessions as files, loading only needed tools, supporting Agent Skills | Cursor blog: “Dynamic context discovery”             | [https://cursor.com/blog/dynamic-context-discovery](https://cursor.com/blog/dynamic-context-discovery) ([Cursor][1])                                                               |
| Debug loop built around runtime logs + human verification (why “debug_last” exists)                                                                                 | Cursor blog: “Introducing Debug Mode”                | [https://cursor.com/blog/debug-mode](https://cursor.com/blog/debug-mode) ([Cursor][3])                                                                                             |
| Debug Mode + Plan Mode improvements (product behavior context)                                                                                                      | Cursor changelog 2.2                                 | [https://cursor.com/changelog/2-2](https://cursor.com/changelog/2-2) ([Cursor][4])                                                                                                 |
| Hooks as enforcement points in agent workflow (relevant if you later want real automation beyond “skills”)                                                          | Cursor blog: “Hooks for security and platform teams” | [https://cursor.com/blog/hooks-partners](https://cursor.com/blog/hooks-partners) ([Cursor][5])                                                                                     |
| Agent Skills file format (SKILL.md with YAML frontmatter)                                                                                                           | GitHub Copilot docs: About Agent Skills              | [https://docs.github.com/copilot/concepts/agents/about-agent-skills](https://docs.github.com/copilot/concepts/agents/about-agent-skills) ([GitHub Docs][2])                        |
| SKILL.md format explanation                                                                                                                                         | VS Code docs: Agent Skills                           | [https://code.visualstudio.com/docs/copilot/customization/agent-skills](https://code.visualstudio.com/docs/copilot/customization/agent-skills) ([Visual Studio Code][6])           |
| Skill authoring best practices: bundling, minimal metadata, loading behavior                                                                                        | Claude docs: Skills best practices                   | [https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) ([Claude][7]) |
| Skill YAML frontmatter constraints and loading guidance                                                                                                             | Claude Code skills docs                              | [https://code.claude.com/docs/en/skills](https://code.claude.com/docs/en/skills) ([Claude Code][8])                                                                                |

---

## 13) Notes specific to your current repo (what to watch for)

* You currently have `docs/context/CURRENT.MD` and `docs/DECISIONS.MD` with uppercase extensions. On macOS this can become annoying with tooling and cross-platform git. Normalize to `docs/context/INDEX.md` + `docs/DECISIONS.MD`, and keep legacy as `docs/context/LEGACY_CURRENT.md` if needed.
* You have existing research directories (`simons_approach`, `research_log`). This spec does **not** bake those into tracks. They remain content; tracks are an agent workflow mechanism.

---

If you want this to be *actually enforced* (not “agent usually follows skills”), the next step is wiring **Hooks** to require “checkpoint exists if >N files changed” etc., since Hooks are designed as enforcement points in Cursor’s execution loop. ([Cursor][5])

[1]: https://cursor.com/blog/dynamic-context-discovery?utm_source=chatgpt.com "Dynamic context discovery"
[2]: https://docs.github.com/copilot/concepts/agents/about-agent-skills?utm_source=chatgpt.com "About Agent Skills"
[3]: https://cursor.com/blog/debug-mode?utm_source=chatgpt.com "Introducing Debug Mode: Agents with runtime logs"
[4]: https://cursor.com/changelog/2-2?utm_source=chatgpt.com "Debug Mode, Plan Mode Improvements, Multi-Agent ..."
[5]: https://cursor.com/blog/hooks-partners?utm_source=chatgpt.com "Hooks for security and platform teams"
[6]: https://code.visualstudio.com/docs/copilot/customization/agent-skills?utm_source=chatgpt.com "Use Agent Skills in VS Code"
[7]: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices?utm_source=chatgpt.com "Skill authoring best practices - Claude Docs"
[8]: https://code.claude.com/docs/en/skills?utm_source=chatgpt.com "Agent Skills - Claude Code Docs"
