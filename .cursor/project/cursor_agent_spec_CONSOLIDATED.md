# Cursor Track-Aware Context System (Master Spec)

**Purpose:** Hand this file to a coding agent inside any repo. It defines what to implement (files/folders/rules/skills/commands/hooks) and how it should work.

Target repo (this repo): `<repo_root>`

This spec is **generic** (domain-agnostic): it implements the *concept of tracks* and *task contexts*, but does **not** create domain tracks (no “alpha”, “ingest”, etc.). Tracks are created **only when needed**.

---

## 0) Decisions applied (to remove ambiguity)

This master version adopts:

- **Hooks for safety + audit (and optional gating)**: add `.cursor/hooks.json` + hook scripts to **block safety issues** and **audit workflow compliance**. Hooks cannot reliably “force” all workflow steps directly, but you *can* hard-enforce via the levers hooks can block (typically shell execution). See **Section 7.3**.
- **Global templates**: templates live under `docs/**/_templates/` and `tasks/_templates/` (no `_TEMPLATE_TRACK_` “fake track”).
- **PCID derived on install**: PCID is set during installation and written into `docs/context/INDEX.md`.

---

## 1) Definitions

### Track (TRK)

A **work stream** within the same repo that needs isolated context lifecycle (CURRENT/checkpoints/results).

- **TRK rules**:
  - TRK is a folder name under `docs/context/tracks/<TRK>/`
  - TRK should be uppercase alphanumeric + underscores only (e.g., `OPS`, `RESEARCH`, `INGEST_PIPELINE`)

### Task

A scoped unit of work under a track. Tasks have:

- objective + acceptance criteria
- verification commands
- stop criteria
- a task-specific “mini-context” (small, link-heavy)

### Kernel-derived ideas (what + why)

- **Task Envelope**: objective/constraints/touch points/acceptance/verify/stop.
  - Why: prevents scope creep and random refactors.
- **Checkpointing**: immutable snapshot of “what changed + evidence + next steps”.
  - Why: resumable progress across chat resets; prevents hallucinated state.
- **Session IDs**: explicit SCID/CPID so sessions don’t collide.
  - Why: track history stays consistent even when multiple threads run in the same repo.

---

## 2) Required end-state: directories and files

### Add these paths (generic, no real tracks created up-front)

```text
ctrader_orchestrator/
├── .cursor/
│   ├── commands/
│   │   ├── checkpoint.md
│   │   └── debug_last.md
│   ├── hooks.json
│   ├── hooks/
│   │   ├── gate_shell.py
│   │   ├── gate_readfile.py
│   │   ├── record_after_edit.py
│   │   └── stop_validate.py
│   ├── rules/
│   └── skills/
│       ├── track-router/SKILL.md
│       ├── track-context-harness/SKILL.md
│       ├── task-context-envelope/SKILL.md
│       ├── track-checkpoint-writer/SKILL.md
│       ├── track-results-summarizer/SKILL.md
│       ├── portable-context-pack/SKILL.md
│       └── debug-last/SKILL.md
├── docs/
│   ├── context/
│   │   ├── INDEX.md
│   │   ├── tracks/
│   │   │   └── .keep
│   │   ├── packs/
│   │   │   └── .keep
│   │   └── _templates/
│   │       ├── TRACK_CURRENT.md
│   │       ├── CHECKPOINT.md
│   │       ├── PACK.md
│   │       └── MANIFEST.json
│   ├── results/
│   │   ├── INDEX.md
│   │   ├── tracks/
│   │   │   └── .keep
│   │   └── _templates/
│   │       └── TRACK_LATEST.md
│   ├── DECISIONS.md
│   └── RUNBOOK.md
├── tasks/
│   ├── tracks/
│   │   └── .keep
│   └── _templates/
│       ├── TASK.md
│       ├── CONTEXT.md
│       └── evidence_links.md
├── tmp/
│   └── agent/
│       ├── _hooks/
│       │   ├── reports/
│       │   │   └── .keep
│       │   └── state.json   (created by hooks at runtime)
│       └── .keep
├── .cursorignore
└── .gitignore
```

### Update/ensure ignore files

- `.gitignore` must ignore `tmp/agent/` and `.env` files.
- `.cursorignore` must ignore large/generated artifacts so indexing stays clean.

---

## 3) Artifact contracts (source of truth)

### 3.1 Global router: `docs/context/INDEX.md`

- Stores `PCID` (repo constant; derived on install).
- Lists known tracks and pointers.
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

- `tmp/agent/<TRK>/...` for task/test/run logs (ignored by `.gitignore`).
- `tmp/agent/_hooks/...` for hook audit outputs (ignored by `.gitignore`).

---

## 4) IDs and naming

### PCID (repo constant)

- Set once during installation: `PCID: <SET_ON_INSTALL>`
- The agent must derive deterministically and write it explicitly into `docs/context/INDEX.md` once (do not churn it).

**Derivation algorithm (deterministic):**

1. If `docs/context/INDEX.md` already contains `PCID: <value>` where `<value>` is not `<SET_ON_INSTALL>`, **do nothing**.
2. Else compute candidate PCID from:
   - **Preferred**: If `README.md` exists and contains a first H1 line (`# <title>`), use `<title>`.
   - **Fallback**: Repo root folder name.
3. Normalize candidate:
   - Uppercase
   - Replace any non-alphanumeric with `_`
   - Collapse multiple `_` into a single `_`
   - Trim leading/trailing `_`
4. Write `PCID: <normalized>` into `docs/context/INDEX.md`.

### TRK (track)

- Uppercase alphanumeric + underscores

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
  - hooks output location (`tmp/agent/_hooks/`)

---

## 6) Skills (how the agent should behave)

Skills are Markdown with YAML front matter (`name`, `description`) stored at `.cursor/skills/<skill-name>/SKILL.md`.

### Skill list (generic)

1) Track Router  
2) Track Context Harness  
3) Task Context Envelope  
4) Track Checkpoint Writer  
5) Track Results Summarizer  
6) Portable Context Pack Builder  
7) Debug Last

---

## 7) Hooks (deterministic enforcement)

Hooks are deterministic scripts invoked at lifecycle points in Cursor’s agent loop. They can observe and sometimes **block/ask/allow** behavior.

**Important:** hooks reliably **block safety issues**, and they **audit workflow compliance**. If you want workflow steps (like checkpointing) to be forced, use a gate on a hook that can deny something you control (typically **shell execution**), as described in **Section 7.3**.

### What we enforce with hooks

- **Hard enforcement (block/ask/allow) — what hooks can truly enforce:**
  - before shell execution: block destructive commands; optionally ask before risky commands; nudge log redirection to `tmp/agent/<TRK>/...`.
  - before read file: block reading sensitive files into model context (e.g. `.env`, keys, `tmp/agent/` logs).
- **Audit and guidance:**
  - after file edit: record edited files per generation under `tmp/agent/_hooks/`.
  - stop: validate basic workflow compliance and write a report.

### Compatibility note (Cursor versions vary)

Hook payload schemas can differ by Cursor version. The scripts below are **defensive**: they tolerate missing fields and use common key variants (snake_case / camelCase). If your Cursor hook payload differs, adjust the extractors in one place.

### 7.3 Hard enforcement upgrade (workflow gate using shell hook)

Hooks can **block shell execution**, so the cleanest “workflow gate” is:

- **Gate**: “No more shell runs after code edits unless a checkpoint was updated in the same generation.”

Mechanics:

1. `record_after_edit.py` tracks per generation:
   - `changed_code` (e.g., `src/**`, `strategies/**`)
   - `checkpoint_updated` (`docs/context/tracks/**/checkpoints/*.md`)
   - `results_updated` (`docs/results/tracks/**/latest.md`)
2. `gate_shell.py` reads `tmp/agent/_hooks/state.json` and **denies** further shell commands if:
   - `changed_code == true` and `checkpoint_updated == false`, and
   - command is not in a small allow-list (e.g., `git status`, `ls`, `pwd`, `cat`, `rg`).

This yields real enforcement without relying on the model “remembering”.

---

## 8) Implementation plan (agent should execute in order)

### Step 1 — Add ignore files (index hygiene)

1) Create/update `.cursorignore` (see Section 12).  
2) Update `.gitignore` to ignore `tmp/agent/` and `.env` patterns.

### Step 2 — Create templates + routers (no real tracks)

1) Create templates under:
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
- `tmp/agent/_hooks/reports/.keep`

### Step 4 — Add skills

Create each `.cursor/skills/<name>/SKILL.md` exactly as in Section 10.

### Step 5 — Add commands

Add `.cursor/commands/checkpoint.md` and `.cursor/commands/debug_last.md`.

### Step 6 — Add hooks wiring

1) Create `.cursor/hooks.json` (Section 9).  
2) Create `.cursor/hooks/*.py` scripts (Section 11).  
3) Ensure hooks write state under `tmp/agent/_hooks/`.

### Step 7 — Update Cursor rules (minimal always-on)

- Ensure only 00-core and 01-value-budget are always-on.
- Scope the task/context rules.

### Step 8 — Add `docs/RUNBOOK.md` and `docs/DECISIONS.MD`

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
```

---

## 10) Exact SKILL file contents (create these)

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
  - `tasks/tracks/<TRK>/_templates/` copied from `tasks/_templates/` (optional, for per-track overrides)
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
Never paste huge logs. Use `2>&1 | tee tmp/agent/<TRK>/last_cmd.log` and reference by path.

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

## 11) Hook scripts (create these exact files)

All hook scripts read JSON from stdin. Some hooks expect JSON on stdout describing allow/deny/ask behavior; see your Cursor Hooks documentation for the exact schema. These scripts implement the common `{"continue": bool, "permission": "allow|deny|ask", ...}` pattern and are defensive to missing fields.

### 11.1 `.cursor/hooks/record_after_edit.py`

```python
#!/usr/bin/env python3
import json
import time
import sys
from pathlib import Path

STATE_PATH = Path("tmp/agent/_hooks/state.json")
REPORTS_DIR = Path("tmp/agent/_hooks/reports")

def _read_json():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _pick(d, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default

def _load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text())
        except Exception:
            return {}
    return {}

def _save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True))

def main():
    data = _read_json()

    conv = _pick(data, "conversation_id", "conversationId", default="unknown")
    gen = _pick(data, "generation_id", "generationId", default="unknown")
    file_path = _pick(data, "file_path", "filePath", default="")

    state = _load_state()
    c = state.setdefault(str(conv), {})
    gens = c.setdefault("generations", {})
    g = gens.setdefault(str(gen), {})
    edited = g.setdefault("edited_files", [])
    if file_path and file_path not in edited:
        edited.append(file_path)

    # Per-generation flags for more precise workflow auditing/enforcement.
    # Normalize to forward slashes.
    fp = str(file_path).replace("\\", "/")
    flags = g.setdefault("flags", {})
    if fp.startswith("src/") or fp.startswith("strategies/"):
        flags["changed_code"] = True
    if fp.startswith("docs/context/tracks/") and "/checkpoints/" in fp and fp.endswith(".md"):
        flags["checkpoint_updated"] = True
    if fp.startswith("docs/results/tracks/") and fp.endswith("/latest.md"):
        flags["results_updated"] = True

    c["last_generation_id"] = str(gen)
    c["last_seen_ts"] = int(time.time())
    _save_state(state)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"changed_files_{conv}_{gen}.txt"
    report_path.write_text("\n".join(sorted(edited)) + "\n")

if __name__ == "__main__":
    main()
```

### 11.2 `.cursor/hooks/gate_shell.py`

```python
#!/usr/bin/env python3
import json
import os
import re
import sys
from pathlib import Path

def _read():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _pick(d, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default

def _respond(continue_, permission, user=None, agent=None):
    out = {"continue": bool(continue_), "permission": permission}
    if user:
        out["userMessage"] = user
    if agent:
        out["agentMessage"] = agent
    print(json.dumps(out))

STATE_PATH = Path("tmp/agent/_hooks/state.json")
GATE_FILE = Path(".cursor/workflow_gate.enabled")

DANGEROUS = [
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+/$",
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+~/?$",
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+\.$",
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+\.\.$",
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+/\s",  # rm -rf /anything
]

ASK = [
    r"(^|;|&&|\|\|)\s*git\s+reset\s+--hard\b",
    r"(^|;|&&|\|\|)\s*git\s+clean\s+-fdx\b",
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+tmp/agent/?$",
]

LONG_OUTPUT_HINT = re.compile(r"\b(pytest|python|uv\s+run|dotnet\s+test|npm\s+test|pnpm\s+test|go\s+test|cargo\s+test)\b")

ALLOW_WHEN_GATED = [
    r"^\s*git\s+status(\s|$)",
    r"^\s*git\s+diff(\s|$)",
    r"^\s*ls(\s|$)",
    r"^\s*pwd(\s|$)",
    r"^\s*cat(\s|$)",
    r"^\s*rg(\s|$)",
    r"^\s*grep(\s|$)",
]

def _load_state():
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text())
    except Exception:
        return {}

def _gate_enabled():
    # Default OFF. Enable by either:
    # - setting environment variable CURSOR_WORKFLOW_GATE=1
    # - creating file .cursor/workflow_gate.enabled
    if os.environ.get("CURSOR_WORKFLOW_GATE") == "1":
        return True
    if GATE_FILE.exists():
        return True
    return False

def main():
    data = _read()
    cmd = (_pick(data, "command", "cmd", default="") or "").strip()

    # Optional workflow gate: after code edits, require checkpoint update before more shell runs.
    conv = _pick(data, "conversation_id", "conversationId", default=None)
    gen = _pick(data, "generation_id", "generationId", default=None)
    if _gate_enabled() and conv is not None:
        state = _load_state()
        # Some Cursor versions omit generation_id on beforeShellExecution.
        # Fall back to last_generation_id recorded by record_after_edit.py.
        if gen is None:
            gen = state.get(str(conv), {}).get("last_generation_id")
        flags = (
            state.get(str(conv), {})
            .get("generations", {})
            .get(str(gen), {})
            .get("flags", {})
        )
        if flags.get("changed_code") and not flags.get("checkpoint_updated"):
            for pat in ALLOW_WHEN_GATED:
                if re.search(pat, cmd):
                    break
            else:
                return _respond(
                    False,
                    "deny",
                    user="Workflow gate: code changed in this generation; create/update a checkpoint first (docs/context/tracks/<TRK>/checkpoints/...).",
                )

    for pat in DANGEROUS:
        if re.search(pat, cmd):
            return _respond(False, "deny", user="Denied: destructive command.")

    for pat in ASK:
        if re.search(pat, cmd):
            return _respond(True, "ask", user="Risky command. Confirm if you really want to run this.")

    if LONG_OUTPUT_HINT.search(cmd) and "tee tmp/agent/" not in cmd:
        return _respond(True, "allow", agent="Long output: redirect with `2>&1 | tee tmp/agent/<TRK>/last_cmd.log` and reference the file path.")

    return _respond(True, "allow")

if __name__ == "__main__":
    main()
```

### 11.3 `.cursor/hooks/gate_readfile.py`

```python
#!/usr/bin/env python3
import json
import re
import sys

def _read():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _pick(d, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default

def _respond(continue_, permission, user=None, agent=None):
    out = {"continue": bool(continue_), "permission": permission}
    if user:
        out["userMessage"] = user
    if agent:
        out["agentMessage"] = agent
    print(json.dumps(out))

DENY_PATH_PATTERNS = [
    r"(^|/)\.env(\.|$)",
    r"(^|/)\.env\..+",
    r"(^|/)id_rsa$",
    r"\.pem$",
    r"\.p12$",
    r"(^|/)tmp/agent/",
]

def main():
    data = _read()
    path = (_pick(data, "file_path", "filePath", "path", default="") or "").replace("\\", "/")

    # Allow-list: hook reports are meant to be readable by the agent to self-correct.
    if path.startswith("tmp/agent/_hooks/reports/"):
        return _respond(True, "allow")
    if path == "tmp/agent/_hooks/state.json":
        return _respond(True, "allow")

    for pat in DENY_PATH_PATTERNS:
        if re.search(pat, path):
            return _respond(False, "deny", user="Denied: sensitive file cannot be sent to the model.")
    return _respond(True, "allow")

if __name__ == "__main__":
    main()
```

### 11.4 `.cursor/hooks/stop_validate.py`

```python
#!/usr/bin/env python3
import json
import sys
from pathlib import Path

STATE_PATH = Path("tmp/agent/_hooks/state.json")
REPORTS_DIR = Path("tmp/agent/_hooks/reports")

IGNORE_PREFIXES = (
    "tmp/",
    ".pytest_cache/",
    "__pycache__/",
)

def _read():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}

def _load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text())
        except Exception:
            return {}
    return {}

def _write_report(conv, gen, lines):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORTS_DIR / f"stop_report_{conv}_{gen}.md"
    p.write_text("\n".join(lines) + "\n")
    return p

def main():
    hook = _read()
    conv = hook.get("conversation_id") or hook.get("conversationId") or "unknown"
    gen = hook.get("generation_id") or hook.get("generationId") or "unknown"

    state = _load_state()
    edited = []
    try:
        edited = state.get(str(conv), {}).get("generations", {}).get(str(gen), {}).get("edited_files", [])
    except Exception:
        edited = []

    meaningful = [f for f in edited if f and not str(f).startswith(IGNORE_PREFIXES)]
    warnings = []

    flags = (
        state.get(str(conv), {})
        .get("generations", {})
        .get(str(gen), {})
        .get("flags", {})
    )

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

    if flags.get("changed_code") and not flags.get("checkpoint_updated"):
        warnings.append("Code changed in this generation but no checkpoint was updated in this generation (docs/context/tracks/**/checkpoints/*.md). Create a checkpoint.")
    if flags.get("changed_code") and not flags.get("results_updated"):
        warnings.append("Code changed in this generation but no results latest.md was updated in this generation (docs/results/tracks/**/latest.md). If you ran tests/backtests, update results; otherwise ignore.")

    lines = []
    lines.append("# Stop validation report")
    lines.append(f"- conversation_id: {conv}")
    lines.append(f"- generation_id: {gen}")
    lines.append(f"- edited_files_count: {len(edited)}")

    if meaningful:
        lines.append("")
        lines.append("## Edited files (meaningful)")
        lines += [f"- {f}" for f in meaningful]

    lines.append("")
    if warnings:
        lines.append("## Warnings")
        lines += [f"- {w}" for w in warnings]
    else:
        lines.append("## OK")
        lines.append("- No issues detected by stop validator.")

    report_path = _write_report(conv, gen, lines)
    if warnings:
        print(f"[hooks] stop_validate: WARN ({len(warnings)}) — see {report_path}")
    else:
        print(f"[hooks] stop_validate: OK — see {report_path}")

if __name__ == "__main__":
    main()
```

---

## 12) Required template files (create these)

### 12.1 `docs/context/_templates/TRACK_CURRENT.md`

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

### 12.2 `docs/context/_templates/CHECKPOINT.md`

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

### 12.3 `docs/results/_templates/TRACK_LATEST.md`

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

### 12.4 `docs/context/_templates/PACK.md`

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

### 12.5 `docs/context/_templates/MANIFEST.json`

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

## 13) Task templates (create these)

### 13.1 `tasks/_templates/TASK.md`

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

### 13.2 `tasks/_templates/CONTEXT.md`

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

### 13.3 `tasks/_templates/evidence_links.md`

```md
# Evidence links (paths only)
- tmp/agent/<TRK>/last_cmd.log
```

---

## 14) Documents to create

### 14.1 `docs/context/INDEX.md` (initial)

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

### 14.2 `docs/results/INDEX.md`

```md
Results index (pointers only)

- Tracks are created on demand under docs/results/tracks/<TRK>/latest.md
```

### 14.3 `docs/DECISIONS.MD`

```md
# Decisions (append-only)

## <YYYY-MM-DD><letter>-D001 [TRK: <TRK>] <title>
Context:
Decision:
Alternatives:
Why:
Consequences:
```

### 14.4 `docs/RUNBOOK.md`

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
- (optional) tasks/tracks/<TRK>/_templates/ (copied from tasks/_templates/)
- register TRK in docs/context/INDEX.md

## Hooks outputs
Hook audit output lives in tmp/agent/_hooks/.

## Escape hatch for ignored artifacts
Some artifacts are ignored for indexing/noise (e.g., `**/*.duckdb`, `tmp/agent/**`).
If you need a DB schema/contents for analysis, export a small summary into `docs/results/...` (or open the file manually outside agent context).

## tmp/agent visibility (model vs manual)
- Hook reports under `tmp/agent/_hooks/reports/` are **readable by the agent** (allow-listed by `gate_readfile.py`) so the agent can self-correct.
- Other `tmp/agent/**` logs are **not sent to the model by default** (blocked by `gate_readfile.py` and ignored by `.cursorignore`); open them manually if needed or summarize into `docs/results/...`.
```

---

## 15) Commands (optional entry points)

### 15.1 `.cursor/commands/checkpoint.md`

```md
Create a checkpoint mechanically:
- determine TRK using Track Router
- increment CPID
- write docs/context/tracks/<TRK>/checkpoints/<CPID>.md
- update docs/context/tracks/<TRK>/CURRENT.md and docs/context/INDEX.md
- append docs/DECISIONS.MD if tradeoff occurred
Output modified files and commit prefix "<CPID>: ..."
```

### 15.2 `.cursor/commands/debug_last.md`

```md
Debug the last failure:
- determine TRK
- tail tmp/agent/<TRK>/last_cmd.log
- identify primary error
- propose minimal fix
- rerun commands + success criteria
```

---

## 16) Ignore files (create/update)

### 16.1 `.gitignore` additions

```gitignore
tmp/agent/
.env
.env.*
```

### 16.2 `.cursorignore` (recommended baseline)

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

## 17) Acceptance criteria (agent must self-verify)

Implementation is correct if:

1. Hooks are installed and running:
   - `.cursor/hooks.json` exists and scripts exist.
2. Only two always-on rules (00-core, 01-value-budget).
3. Templates exist under `_templates/` (not as fake tracks).
4. `docs/context/INDEX.md`, `docs/DECISIONS.MD`, `docs/RUNBOOK.md` exist.
5. `tmp/agent/` is ignored by `.gitignore` and `.cursorignore` reduces indexing noise.
6. Agent can create a new track on demand:
   - registers in INDEX
   - creates CURRENT/checkpoints/latest (from templates)
7. “Long output to file” discipline is encouraged by hooks and described in `docs/RUNBOOK.md`.

---

## Appendix A) Review notes & additions (integration slot)

Source: `review_additions_to_agent_spec.md`

If/when this file is populated, apply changes into the canonical sections above and keep this spec as the single master.
