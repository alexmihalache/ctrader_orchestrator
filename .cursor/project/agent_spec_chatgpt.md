```md
# IMPLEMENT_THIS.md — Cursor Track-Aware Context + Task Contexts + Portable Packs + Hooks Enforcement

**Purpose:** Hand this file to a coding agent inside any repo. It defines exactly what to implement (files, folders, rules, skills, commands, hooks) and how it should work.

This system is **generic**: it implements the *concept of tracks* and *task contexts*, but it does **not** create any domain-specific tracks (no “alpha”, “tickcoll”, etc.). Tracks are created dynamically when sessions need them.

---

## 0) Why this exists

### Problems this solves
1) **Context bleed**: unrelated work ends up in one “CURRENT” doc → agent applies wrong assumptions.
2) **Context bloat**: huge tool outputs/logs inflate the prompt window → quality and cost degrade.
3) **Non-resumable sessions**: after a chat reset, you can’t reliably continue because state lived in chat.
4) **Manual discipline fatigue**: relying on you to invoke commands like `/checkpoint` is fragile.

### Core approach (aligned with Cursor’s “dynamic context discovery”)
- Store state as **files** that the agent can retrieve on demand instead of stuffing everything into rules/chat. :contentReference[oaicite:0]{index=0}
- Treat long terminal/tool outputs as **files** and reference them by path. :contentReference[oaicite:1]{index=1}
- Use **Skills** as the portable “how we work” layer. :contentReference[oaicite:2]{index=2}
- Use **Hooks** for deterministic enforcement (block dangerous commands, prevent secret leakage, and audit workflow compliance). :contentReference[oaicite:3]{index=3}

---

## 1) Definitions

### Track (TRK)
A **workstream** within the same repo that needs isolated context lifecycle (CURRENT/checkpoints/results).  
Tracks are created **only when needed**.

**TRK rules:**
- TRK is a folder name under `docs/context/tracks/<TRK>/`
- TRK should be uppercase alnum + underscores only (e.g., `OPS`, `RESEARCH`, `INGEST_PIPELINE`)

### Task
A scoped unit of work under a track. Tasks have:
- objective + acceptance criteria
- verification commands
- stop criteria
- a task-specific “mini-context” (small, link-heavy)

### Kernel-derived ideas (what + why)
These are principles borrowed from an “agent kernel” mindset:

- **Task Envelope**: every non-trivial task has objective/constraints/touchpoints/acceptance/verify/stop.
  - Why: prevents scope creep and random refactors.

- **Checkpointing**: immutable snapshots of “what changed + evidence + next steps”.
  - Why: resumable progress across chat resets; prevents hallucinated state.

- **Session IDs**: explicit SCID/CPID so multiple sessions don’t collide.
  - Why: track history stays consistent even when multiple threads run in the same repo.

---

## 2) Required end-state: directories and files

### Add these paths (generic, no real tracks created)
```

.cursor/
hooks.json
hooks/
gate_shell.py
gate_readfile.py
record_after_edit.py
stop_validate.py
skills/
track-router/SKILL.md
track-context-harness/SKILL.md
task-context-envelope/SKILL.md
track-checkpoint-writer/SKILL.md
track-results-summarizer/SKILL.md
portable-context-pack/SKILL.md
debug-last/SKILL.md
commands/
checkpoint.md
debug_last.md

docs/
context/
INDEX.md
tracks/
.keep
packs/
.keep
_templates/
TRACK_CURRENT.md
CHECKPOINT.md
PACK.md
MANIFEST.json
results/
INDEX.md
tracks/
.keep
_templates/
TRACK_LATEST.md
RUNBOOK.md
DECISIONS.md

tasks/
tracks/
.keep
_templates/
TASK.md
CONTEXT.md
evidence_links.md

tmp/
agent/
_hooks/
reports/
.keep

````

### Update/ensure ignore files
- `.gitignore` must ignore `tmp/agent/` and `.env` files.
- `.cursorignore` must ignore large/generated artifacts so indexing stays clean.

---

## 3) Artifact contracts (source of truth)

### 3.1 Global router: `docs/context/INDEX.md`
- Lists known tracks and pointers.
- Stores `PCID` (repo constant).
- Stores `LastTouchedTrack` (or `(none)` if none yet).
- Optional: last checkpoint and latest pack per track.

### 3.2 Track CURRENT: `docs/context/tracks/<TRK>/CURRENT.md`
Short + link-heavy; never becomes a diary.

### 3.3 Track checkpoints: `docs/context/tracks/<TRK>/checkpoints/<CPID>.md`
Immutable snapshot with:
- what changed
- files changed
- commands + observed outputs (or log paths)
- decisions links
- next actions
- verification commands

### 3.4 Decisions: `docs/DECISIONS.MD`
Append-only; each entry tagged `[TRK: <TRK>]`.

### 3.5 Results: `docs/results/tracks/<TRK>/latest.md`
Short; references raw outputs by path.

### 3.6 Raw outputs/logs
`tmp/agent/<TRK>/...` and `tmp/agent/_hooks/...` are gitignored.

---

## 4) IDs and naming

### PCID (repo constant)
- Set once during installation: `PCID: <SET_ON_INSTALL>`
- The agent should derive a sensible default from repo root folder name, but must write it explicitly into `docs/context/INDEX.md`.

### TRK (track)
- Uppercase alnum + underscores

### SCID (session id)
- `YYYY-MM-DD[A-Z]` (e.g. `2026-01-08A`)

### CPID (checkpoint id)
- `<TRK>-<SCID>-NNN` where NNN starts at 001 per SCID.

### TASKID
- `<TRK>-<SCID>-<slug>` where slug is kebab-case.

---

## 5) Cursor rules changes (keep always-on tiny)

### Hard requirements
- Only **two** rules are `alwaysApply: true`: `00-core.mdc`, `01-value-budget.mdc`.
- Anything long or domain-specific must live in docs/playbooks, not always-on rules. (Rules become routers.)

### Recommended adjustments
- Scope `02-task-envelope.mdc` to only:
  - `tasks/**`
  - `docs/context/**`
  - `docs/results/**`
- Update `03-context-and-decisions.mdc` to reference:
  - `docs/context/INDEX.md`
  - per-track CURRENT/checkpoints/results
  - decisions tagging
  - portable packs

---

## 6) Skills (how the agent should actually behave)

Cursor’s dynamic context discovery supports “Agent Skills” as a lightweight standard. :contentReference[oaicite:4]{index=4}  
Skills are Markdown with YAML frontmatter (`name`, `description`). :contentReference[oaicite:5]{index=5}

### Skill list (generic)
1) Track Router
2) Track Context Harness
3) Task Context Envelope
4) Track Checkpoint Writer
5) Track Results Summarizer
6) Portable Context Pack Builder
7) Debug Last (pairs with Cursor Debug Mode ideas) :contentReference[oaicite:6]{index=6}

---

## 7) Hooks (deterministic enforcement)

Hooks are deterministic scripts invoked at lifecycle points in Cursor’s agent loop; they can observe and sometimes block/ask/allow behavior. :contentReference[oaicite:7]{index=7}

### Hook events (as currently described)
- `beforeSubmitPrompt`
- `beforeShellExecution`
- `beforeMCPExecution`
- `beforeReadFile`
- `afterFileEdit`
- `stop` :contentReference[oaicite:8]{index=8}

### Where hooks.json is loaded from
- project: `[project]/.cursor/hooks.json`
- user: `~/.cursor/hooks.json`
- enterprise: `/etc/cursor/hooks.json` :contentReference[oaicite:9]{index=9}

### What we enforce with hooks
**Hard enforcement (block/ask/allow):**
- beforeShellExecution: block dangerous shell commands; nudge log redirection. :contentReference[oaicite:10]{index=10}
- beforeReadFile: block sending secrets to model. :contentReference[oaicite:11]{index=11}

**Audit and guidance:**
- afterFileEdit: record edited files per generation. :contentReference[oaicite:12]{index=12}
- stop: validate workflow compliance and write a report. :contentReference[oaicite:13]{index=13}

---

## 8) Implementation plan (agent should execute in order)

### Step 1 — Add ignore files (index hygiene)
1) Create/update `.cursorignore` (see Section 11).
2) Update `.gitignore` to ignore `tmp/agent/` and `.env` patterns.

### Step 2 — Create templates + routers (no real tracks)
1) Create docs templates under:
   - `docs/context/_templates/`
   - `docs/results/_templates/`
   - `tasks/_templates/`
2) Create `docs/context/INDEX.md` and set `PCID`.

### Step 3 — Create base directories
Create empty `.keep` files so git keeps folders:
- `docs/context/tracks/.keep`
- `docs/context/packs/.keep`
- `docs/results/tracks/.keep`
- `tasks/tracks/.keep`
- `tmp/agent/.keep`

### Step 4 — Add skills
Create each `.cursor/skills/<name>/SKILL.md` exactly as in Section 10.

### Step 5 — Add commands
Add `.cursor/commands/checkpoint.md` and `.cursor/commands/debug_last.md`.

### Step 6 — Add hooks wiring
1) Create `.cursor/hooks.json` (Section 9).
2) Create `.cursor/hooks/*.py` scripts (Section 12).
3) Ensure hooks write state under `tmp/agent/_hooks/`.

### Step 7 — Update Cursor rules (minimal always-on)
- Ensure only 00-core and 01-value-budget are always-on.
- Scope the task/context rules.

### Step 8 — Add RUNBOOK and DECISIONS
- Create `docs/RUNBOOK.md` and `docs/DECISIONS.MD`.

### Step 9 — Migrate legacy files (if present)
If repo has `docs/context/CURRENT.MD` or uppercase `DECISIONS.MD`:
- Keep them as legacy:
  - `docs/context/LEGACY_CURRENT.md` (optional)
- Normalize new:
  - `docs/context/INDEX.md`
  - `docs/DECISIONS.MD`
- Put pointers in INDEX.

---

## 9) Hook configuration file (exact)

Create `.cursor/hooks.json`:

```json
{
  "version": 1,
  "hooks": {
    "beforeShellExecution": [
      { "command": "python3 .cursor/hooks/gate_shell.py" }
    ],
    "beforeReadFile": [
      { "command": "python3 .cursor/hooks/gate_readfile.py" }
    ],
    "afterFileEdit": [
      { "command": "python3 .cursor/hooks/record_after_edit.py" }
    ],
    "stop": [
      { "command": "python3 .cursor/hooks/stop_validate.py" }
    ]
  }
}
````

This follows the hooks.json structure described in the Cursor Hooks deep dive. ([Butler's Log][1])

---

## 10) Exact SKILL.md contents (create these)

> All skills are generic. No domain track names.

### 10.1 `.cursor/skills/track-router/SKILL.md`

```md
---
name: Track Router
description: Determine the active track (TRK) for this work, load its CURRENT.md, and create/register a new track when none fits. Prevent cross-track context bleed.
---

## Selection (deterministic)
1) If the user explicitly names a track, TRK = that value (uppercased + underscores).
2) Else if a referenced task file exists and contains `TRK: <TRK>`, use it.
3) Else read `docs/context/INDEX.md` and use `LastTouchedTrack`.
4) If `LastTouchedTrack` is `(none)` or request is unrelated to existing tracks, create a new TRK.

## Creating a new track
- Create:
  - `docs/context/tracks/<TRK>/CURRENT.md` from `docs/context/_templates/TRACK_CURRENT.md`
  - `docs/context/tracks/<TRK>/checkpoints/` (add `.keep`)
  - `docs/results/tracks/<TRK>/latest.md` from `docs/results/_templates/TRACK_LATEST.md`
  - `tasks/tracks/<TRK>/_templates/` copied from `tasks/_templates/`
- Register in `docs/context/INDEX.md` under Tracks.
- Set `LastTouchedTrack: <TRK>`.

## After selecting TRK
- Read `docs/context/tracks/<TRK>/CURRENT.md`, proceed from “Next actions”.
- Do not touch other tracks unless explicitly instructed.
```

### 10.2 `.cursor/skills/track-context-harness/SKILL.md`

```md
---
name: Track Context Harness
description: Enforce artifact-first workflow (CURRENT/checkpoints/results/logs/decisions) for the active track.
---

## Canonical artifacts
- `docs/context/INDEX.md`
- `docs/context/tracks/<TRK>/CURRENT.md` (short)
- `docs/context/tracks/<TRK>/checkpoints/<CPID>.md` (immutable)
- `docs/results/tracks/<TRK>/latest.md` (short)
- `docs/DECISIONS.MD` (append-only; tagged `[TRK: <TRK>]`)
- `tmp/agent/<TRK>/` (raw outputs)

## Evidence discipline
Any “works/fixed/passes” claim must include:
- exact command(s) + observed outcome, OR
- path to `tmp/agent/<TRK>/...` log.

## Long output rule
Never paste huge logs. Use `tee tmp/agent/<TRK>/last_cmd.log` and reference by path.

## Cross-track policy
No merging track contexts. Cross-pollination only via explicit links in “Related”.
```

### 10.3 `.cursor/skills/task-context-envelope/SKILL.md`

```md
---
name: Task Context Envelope
description: For non-trivial work, create a task folder with TASK.md + CONTEXT.md + evidence links, then link it from the track CURRENT.md.
---

## When to use
- multi-file changes
- anything requiring commands/tests/backtests
- anything with non-trivial acceptance criteria

## Procedure
1) Determine TRK via Track Router.
2) Create `tasks/tracks/<TRK>/<TASKID>/` containing:
   - `TASK.md` from `tasks/_templates/TASK.md`
   - `CONTEXT.md` from `tasks/_templates/CONTEXT.md`
   - `evidence/links.md` from `tasks/_templates/evidence_links.md`
3) Add a pointer to this task in `docs/context/tracks/<TRK>/CURRENT.md`.

## Constraint
`CONTEXT.md` stays small; link to checkpoints/results instead of copying large content.
```

### 10.4 `.cursor/skills/track-checkpoint-writer/SKILL.md`

```md
---
name: Track Checkpoint Writer
description: Create an immutable checkpoint at milestones and update CURRENT + INDEX + optional decisions.
---

## When to checkpoint
- acceptance met
- tests/build succeed after multi-file changes
- switching approach
- ending session
- meaningful tradeoff occurred

## CPID format
`<TRK>-<SCID>-NNN` (NNN increments; starts at 001 per SCID)

## Mechanical procedure
1) Determine TRK and open `docs/context/tracks/<TRK>/CURRENT.md`.
2) Read SCID and CPID, compute next CPID.
3) Write `docs/context/tracks/<TRK>/checkpoints/<CPID>.md` from `docs/context/_templates/CHECKPOINT.md`.
4) Update track CURRENT:
   - CPID
   - status/next actions
   - pointers (latest checkpoint, latest results, tasks)
5) Update `docs/context/INDEX.md`:
   - `LastTouchedTrack`
   - `LastCheckpoint` for TRK
6) If a real tradeoff occurred, append to `docs/DECISIONS.MD` tagged `[TRK: <TRK>]`.

## Output
List modified files + recommended commit prefix: `<CPID>: ...`
```

### 10.5 `.cursor/skills/track-results-summarizer/SKILL.md`

```md
---
name: Track Results Summarizer
description: After meaningful runs, update docs/results/tracks/<TRK>/latest.md and link raw logs in tmp/agent/<TRK>/.
---

## Procedure
1) Determine TRK.
2) Update `docs/results/tracks/<TRK>/latest.md`:
   - when
   - commands run
   - key outcomes/metrics
   - assumptions/caveats (if relevant)
   - artifact paths in `tmp/agent/<TRK>/...`
   - pointer to latest checkpoint

## Constraint
Keep it short; no raw logs pasted.
```

### 10.6 `.cursor/skills/portable-context-pack/SKILL.md`

```md
---
name: Portable Context Pack Builder
description: Create a portable pack (snapshot) for handoff/resume across chats/branches/repos.
---

## When to use
- handoff
- switching branches or repos
- before a long break
- when resuming will be fragile

## Create folder
`docs/context/packs/PACK-<YYYY-MM-DD>-<TRK>-NNN/`

## Contents
- `PACK.md` from template
- `manifest.json` from template
- `artifacts/` snapshots:
  - track CURRENT snapshot
  - chosen checkpoint snapshot
  - decisions excerpt (relevant only)
  - results latest snapshot
  - optional task TASK/CONTEXT snapshots

## Rule
Do not copy large raw logs/data; link to `tmp/agent/<TRK>/...` paths.
```

### 10.7 `.cursor/skills/debug-last/SKILL.md`

```md
---
name: Debug Last
description: Tail tmp/agent/<TRK>/last_cmd.log, extract primary error, propose minimal fix, and provide rerun commands with success criteria.
---

## Procedure
1) Determine TRK.
2) Tail ~200 lines of `tmp/agent/<TRK>/last_cmd.log`.
3) Identify primary error + top likely causes.
4) Propose smallest fix possible.
5) Provide exact rerun commands + success criteria.

## Constraints
No refactors unless required. No new deps unless unavoidable.
```

---

## 11) Required template files (create these)

### 11.1 `docs/context/_templates/TRACK_CURRENT.md`

```md
PCID: <SET_ON_INSTALL>
TRK: <TRK>
SCID: <SCID>
CPID: <TRK>-<SCID>-001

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

### 11.2 `docs/context/_templates/CHECKPOINT.md`

```md
CPID: <TRK>-<SCID>-<NNN>
TRK: <TRK>
SCID: <SCID>
When: <YYYY-MM-DD hh:mm>

# What changed
- ...

# Files changed
- ...

# Evidence / results
Commands run:
- `<cmd>` → (result or log path)
Logs/artifacts:
- tmp/agent/<TRK>/...

# Decisions
- docs/DECISIONS.MD#... (if any)

# Next actions
1) ...
2) ...

# Verification commands
- <cmd> (success criteria)
```

### 11.3 `docs/results/_templates/TRACK_LATEST.md`

```md
TRK: <TRK>
Last updated: <YYYY-MM-DD>

Last run:
- When:
- Command(s):
- Outcome:

Artifacts (paths only):
- tmp/agent/<TRK>/last_cmd.log

Related checkpoint:
- docs/context/tracks/<TRK>/checkpoints/<CPID>.md
```

### 11.4 `docs/context/_templates/PACK.md`

```md
PACKID: PACK-<YYYY-MM-DD>-<TRK>-<NNN>
PCID: <SET_ON_INSTALL>
TRK: <TRK>
SCID: <SCID>
Purpose: <one line>

Includes:
- CURRENT snapshot
- checkpoint snapshot
- results snapshot
- decisions excerpt
- (optional) task snapshot

Resume steps:
1) Read artifacts/CURRENT.md
2) Read artifacts/CHECKPOINT.md
3) Run verification commands listed in artifacts/CHECKPOINT.md
4) Continue via docs/context/tracks/<TRK>/CURRENT.md or create new SCID if needed
```

### 11.5 `docs/context/_templates/MANIFEST.json`

```json
{
  "pack_id": "PACK-<YYYY-MM-DD>-<TRK>-<NNN>",
  "pcid": "<SET_ON_INSTALL>",
  "track": "<TRK>",
  "scid": "<SCID>",
  "included": [
    "artifacts/CURRENT.md",
    "artifacts/CHECKPOINT.md",
    "artifacts/RESULTS.md",
    "artifacts/DECISIONS.md"
  ],
  "source_paths": {
    "track_current": "docs/context/tracks/<TRK>/CURRENT.md",
    "checkpoint": "docs/context/tracks/<TRK>/checkpoints/<CPID>.md",
    "results_latest": "docs/results/tracks/<TRK>/latest.md"
  }
}
```

---

## 12) Task templates (create these)

### 12.1 `tasks/_templates/TASK.md`

```md
TRK: <TRK>
TASKID: <TRK>-<SCID>-<slug>
SCID: <SCID>

# Objective

# Constraints / Non-goals

# Touchpoints (files/modules)

# Acceptance criteria

# Verification commands

# Stop criteria
```

### 12.2 `tasks/_templates/CONTEXT.md`

```md
PCID: <SET_ON_INSTALL>
TRK: <TRK>
TASKID: <TRK>-<SCID>-<slug>
SCID: <SCID>
CPID-BASE: <TRK>-<SCID>-001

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

### 12.3 `tasks/_templates/evidence_links.md`

```md
# Evidence links (paths only)
- tmp/agent/<TRK>/last_cmd.log
```

---

## 13) Documents to create

### 13.1 `docs/context/INDEX.md` (initial)

```md
PCID: <SET_ON_INSTALL>

Tracks:
- (none)

LastTouchedTrack: (none)

LastCheckpoint:
- (none)

LatestPack:
- (none)
```

### 13.2 `docs/results/INDEX.md`

```md
Results index (pointers only)

- Tracks are created on demand under docs/results/tracks/<TRK>/latest.md
```

### 13.3 `docs/DECISIONS.MD`

```md
# Decisions (append-only)

## <YYYY-MM-DD><letter>-D001 [TRK: <TRK>] <title>
Context:
Decision:
Alternatives:
Why:
Consequences:
```

### 13.4 `docs/RUNBOOK.md`

```md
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
- tasks/tracks/<TRK>/_templates/ (copied from tasks/_templates/)
- register TRK in docs/context/INDEX.md

## Hooks
Hooks output/debug info appears in Cursor’s “Output channels” → “Hooks”. :contentReference[oaicite:15]{index=15}
```

---

## 14) Commands (optional entry points)

### 14.1 `.cursor/commands/checkpoint.md`

```md
Create a checkpoint mechanically:
- determine TRK using Track Router
- increment CPID
- write docs/context/tracks/<TRK>/checkpoints/<CPID>.md
- update docs/context/tracks/<TRK>/CURRENT.md and docs/context/INDEX.md
- append docs/DECISIONS.MD if tradeoff occurred
Output modified files and commit prefix "<CPID>: ..."
```

### 14.2 `.cursor/commands/debug_last.md`

```md
Debug the last failure:
- determine TRK
- tail tmp/agent/<TRK>/last_cmd.log
- identify primary error
- propose minimal fix
- rerun commands + success criteria
```

---

## 15) Ignore files (create/update)

### 15.1 `.gitignore` additions

```gitignore
tmp/agent/
.env
.env.*
```

### 15.2 `.cursorignore` (recommended baseline)

```gitignore
**/bin/**
**/obj/**
**/.venv/**
**/node_modules/**
**/__pycache__/**

# Large/raw artifacts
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

---

## 16) Hook scripts (create these exact files)

All hook scripts read JSON from stdin and write JSON to stdout when required. The format and behavior for `beforeShellExecution` and `beforeReadFile` (continue/permission/userMessage/agentMessage) is described in the Cursor hooks deep dive. ([Butler's Log][1])

> Note: Hooks are deterministic; unlike rules, they do not depend on the model “remembering”. ([Butler's Log][1])

### 16.1 `.cursor/hooks/record_after_edit.py`

```python
#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path

STATE_PATH = Path("tmp/agent/_hooks/state.json")
REPORTS_DIR = Path("tmp/agent/_hooks/reports")

def _read_stdin_json():
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    return json.loads(raw)

def _load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {}

def _save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True))

def main():
    data = _read_stdin_json()
    conv = data.get("conversation_id", "unknown")
    gen = data.get("generation_id", "unknown")
    file_path = data.get("file_path", "")

    state = _load_state()
    c = state.setdefault(conv, {})
    gens = c.setdefault “generations” if False else c.setdefault("generations", {})
    g = gens.setdefault(gen, {})
    edited = g.setdefault("edited_files", [])
    if file_path and file_path not in edited:
        edited.append(file_path)

    c["last_generation_id"] = gen
    c["last_seen_ts"] = int(time.time())

    _save_state(state)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"changed_files_{conv}_{gen}.txt"
    report_path.write_text("\n".join(sorted(edited)) + "\n")

if __name__ == "__main__":
    main()
```

### 16.2 `.cursor/hooks/gate_shell.py`

Hard enforcement: block destructive commands; ask for risky commands; nudge log redirection.

```python
#!/usr/bin/env python3
import json, re, sys

def _read():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _respond(continue_, permission, user=None, agent=None):
    out = {"continue": continue_, "permission": permission}
    if user: out["userMessage"] = user
    if agent: out["agentMessage"] = agent
    print(json.dumps(out))
    return

DANGEROUS = [
    r"rm\s+-rf\s+/$",
    r"rm\s+-rf\s+~/?$",
    r"rm\s+-rf\s+\.$",
    r"rm\s+-rf\s+\.\.$",
    r"rm\s+-rf\s+/\s",  # rm -rf / anything
]

ASK = [
    r"git\s+reset\s+--hard",
    r"git\s+clean\s+-fdx",
    r"rm\s+-rf\s+tmp/agent/?$",
]

LONG_OUTPUT_HINT = re.compile(r"\b(pytest|python|uv\s+run|dotnet\s+test|npm\s+test|pnpm\s+test|go\s+test|cargo\s+test)\b")

def main():
    data = _read()
    cmd = (data.get("command") or "").strip()

    # Deny outright dangerous deletes.
    for pat in DANGEROUS:
        if re.search(pat, cmd):
            return _respond(False, "deny", user="Denied: destructive command.")

    # Ask for risky commands.
    for pat in ASK:
        if re.search(pat, cmd):
            return _respond(True, "ask", user="Risky command. Confirm if you really want to run this.")

    # Nudge: long output should be tee'd to tmp/agent/<TRK>/last_cmd.log
    if LONG_OUTPUT_HINT.search(cmd) and "tee tmp/agent/" not in cmd:
        return _respond(True, "allow",
                        agent="Long output: redirect with `2>&1 | tee tmp/agent/<TRK>/last_cmd.log` and reference the file path.",
                        user=None)

    return _respond(True, "allow")

if __name__ == "__main__":
    main()
```

### 16.3 `.cursor/hooks/gate_readfile.py`

Hard enforcement: prevent secrets from being sent to the model. Hook format for beforeReadFile is described in the hooks deep dive. ([Butler's Log][1])

```python
#!/usr/bin/env python3
import json, re, sys
from pathlib import Path

def _read():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _respond(continue_, permission, user=None, agent=None):
    out = {"continue": continue_, "permission": permission}
    if user: out["userMessage"] = user
    if agent: out["agentMessage"] = agent
    print(json.dumps(out))
    return

DENY_PATH_PATTERNS = [
    r"(^|/)\.env(\.|$)",
    r"(^|/)\.env\..+",
    r"(^|/)id_rsa",
    r"\.pem$",
    r"\.p12$",
    r"(^|/)tmp/agent/",
]

def main():
    data = _read()
    path = (data.get("file_path") or "").replace("\\", "/")

    for pat in DENY_PATH_PATTERNS:
        if re.search(pat, path):
            return _respond(False, "deny", user="Denied: sensitive file cannot be sent to the model.")

    return _respond(True, "allow")

if __name__ == "__main__":
    main()
```

### 16.4 `.cursor/hooks/stop_validate.py`

Audit + guidance at the end of a generation. This uses the hooks output channel for visibility. ([Butler's Log][1])

```python
#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path

STATE_PATH = Path("tmp/agent/_hooks/state.json")
REPORTS_DIR = Path("tmp/agent/_hooks/reports")

IGNORE_PREFIXES = (
    "tmp/",
    ".pytest_cache/",
    "__pycache__/",
)

def _read_stdin_json():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {}

def _write_report(conv, gen, lines):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORTS_DIR / f"stop_report_{conv}_{gen}.md"
    p.write_text("\n".join(lines) + "\n")
    return p

def main():
    hook = _read_stdin_json()
    conv = hook.get("conversation_id", "unknown")
    gen = hook.get("generation_id", "unknown")

    state = _load_state()
    edited = []
    try:
        edited = state.get(conv, {}).get("generations", {}).get(gen, {}).get("edited_files", [])
    except Exception:
        edited = []

    meaningful = [f for f in edited if f and not f.startswith(IGNORE_PREFIXES)]
    warnings = []
    checks = []

    # Required core artifacts
    required_paths = [
        Path("docs/context/INDEX.md"),
        Path("docs/DECISIONS.MD"),
        Path("docs/RUNBOOK.md"),
        Path("docs/context/_templates/TRACK_CURRENT.md"),
        Path("docs/context/_templates/CHECKPOINT.md"),
        Path("docs/results/_templates/TRACK_LATEST.md"),
        Path("tasks/_templates/TASK.md"),
        Path("tasks/_templates/CONTEXT.md"),
    ]
    missing_required = [str(p) for p in required_paths if not p.exists()]
    if missing_required:
        warnings.append("Missing required core artifacts:")
        warnings += [f"- {p}" for p in missing_required]

    # If meaningful edits occurred, ensure INDEX exists and tracks/results folders exist
    if meaningful:
        if not Path("docs/context/INDEX.md").exists():
            warnings.append("Meaningful edits detected but docs/context/INDEX.md missing.")

    # Checkpoint discipline (soft)
    # If code changed, expect a checkpoint file exists somewhere for this generation OR warn.
    code_changed = any(f.startswith("src/") or f.startswith("strategies/") for f in meaningful)
    if code_changed:
        # We cannot perfectly detect new checkpoint creation without repo diff;
        # we at least check if any checkpoint file exists under docs/context/tracks/**/checkpoints/
        checkpoints_root = Path("docs/context/tracks")
        any_checkpoint_exists = False
        if checkpoints_root.exists():
            for p in checkpoints_root.rglob("checkpoints/*.md"):
                any_checkpoint_exists = True
                break
        if not any_checkpoint_exists:
            warnings.append("Code changed but no checkpoint files found under docs/context/tracks/**/checkpoints/. Create a checkpoint.")

    lines = []
    lines.append(f"# Stop validation report")
    lines.append(f"- conversation_id: {conv}")
    lines.append(f"- generation_id: {gen}")
    lines.append(f"- edited_files_count: {len(edited)}")
    if meaningful:
        lines.append("")
        lines.append("## Edited files (meaningful)")
        lines += [f"- {f}" for f in meaningful]

    if warnings:
        lines.append("")
        lines.append("## Warnings")
        lines += [f"- {w}" for w in warnings]
    else:
        lines.append("")
        lines.append("## OK")
        lines.append("- No issues detected by stop validator.")

    report_path = _write_report(conv, gen, lines)

    # Print a short summary to stdout for Hooks output channel.
    if warnings:
        print(f"[hooks] stop_validate: WARN ({len(warnings)}) — see {report_path}")
    else:
        print(f"[hooks] stop_validate: OK — see {report_path}")

if __name__ == "__main__":
    main()
```

---

## 17) Acceptance criteria (agent must self-verify)

Implementation is correct if:

1. Hooks are installed and running:

   * `.cursor/hooks.json` exists and scripts exist.
2. Two always-on rules only (00-core, 01-value-budget).
3. Templates exist under `_templates/` (not as fake tracks).
4. `docs/context/INDEX.md`, `docs/DECISIONS.MD`, `docs/RUNBOOK.md` exist.
5. `tmp/agent/` is gitignored and `.cursorignore` reduces indexing noise.
6. Agent can create a new track on demand:

   * registers in INDEX
   * creates CURRENT/checkpoints/latest + task templates
7. “Long output to file” discipline is encouraged by hook nudges and described in RUNBOOK.

---

## 18) References (URLs only, real)

| Concept                                                                                  | Source              | URL                                                                                                                                                                      |
| ---------------------------------------------------------------------------------------- | ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Dynamic context discovery patterns (files for tool responses, terminal as files, skills) | Cursor blog         | [https://cursor.com/blog/dynamic-context-discovery](https://cursor.com/blog/dynamic-context-discovery) ([Cursor][2])                                                     |
| Debugging loop based on runtime logs + verification                                      | Cursor blog         | [https://cursor.com/blog/debug-mode](https://cursor.com/blog/debug-mode) ([Cursor][3])                                                                                   |
| Hooks overview for org/security teams                                                    | Cursor blog         | [https://cursor.com/blog/hooks-partners](https://cursor.com/blog/hooks-partners) ([Cursor][4])                                                                           |
| Hooks lifecycle events, hooks.json structure, allow/deny/ask schema, output channel      | GitButler deep dive | [https://blog.gitbutler.com/cursor-hooks-deep-dive](https://blog.gitbutler.com/cursor-hooks-deep-dive) ([Butler's Log][1])                                               |
| Agent Skills (SKILL.md + YAML frontmatter)                                               | GitHub Docs         | [https://docs.github.com/copilot/concepts/agents/about-agent-skills](https://docs.github.com/copilot/concepts/agents/about-agent-skills) ([GitHub Docs][5])              |
| Skills loading model and “progressive disclosure”                                        | VS Code Docs        | [https://code.visualstudio.com/docs/copilot/customization/agent-skills](https://code.visualstudio.com/docs/copilot/customization/agent-skills) ([Visual Studio Code][6]) |
| Debug Mode in changelog context                                                          | Cursor changelog    | [https://cursor.com/changelog/2-2](https://cursor.com/changelog/2-2) ([Cursor][7])                                                                                       |
| Overview listing of recent Cursor blogs (for additional reading)                         | Cursor blog index   | [https://cursor.com/blog](https://cursor.com/blog) ([Cursor][8])                                                                                                         |

```

::contentReference[oaicite:28]{index=28}
```

[1]: https://blog.gitbutler.com/cursor-hooks-deep-dive "Deep Dive into the new Cursor Hooks | Butler's Log"
[2]: https://cursor.com/blog/dynamic-context-discovery?utm_source=chatgpt.com "Dynamic context discovery"
[3]: https://cursor.com/blog/debug-mode?utm_source=chatgpt.com "Introducing Debug Mode: Agents with runtime logs"
[4]: https://cursor.com/blog/hooks-partners?utm_source=chatgpt.com "Hooks for security and platform teams"
[5]: https://docs.github.com/copilot/concepts/agents/about-agent-skills?utm_source=chatgpt.com "About Agent Skills"
[6]: https://code.visualstudio.com/docs/copilot/customization/agent-skills?utm_source=chatgpt.com "Use Agent Skills in VS Code"
[7]: https://cursor.com/changelog/2-2?utm_source=chatgpt.com "Debug Mode, Plan Mode Improvements, Multi-Agent ..."
[8]: https://cursor.com/blog?utm_source=chatgpt.com "Blog"
