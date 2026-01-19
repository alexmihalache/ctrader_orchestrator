#!/usr/bin/env python3
import json
import time
import sys
from pathlib import Path

def _hooks_base_dir() -> Path:
    # Prefer repo-root tmp/agent once migration is done; fall back to legacy .cursor/project/tmp/agent.
    for p in (Path("tmp/agent/_hooks"), Path(".cursor/project/tmp/agent/_hooks")):
        if p.exists():
            return p
    return Path("tmp/agent/_hooks")


HOOKS_BASE = _hooks_base_dir()
STATE_PATH = HOOKS_BASE / "state.json"
REPORTS_DIR = HOOKS_BASE / "reports"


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
    # Cursor may pass absolute paths; treat both relative and absolute uniformly.
    fp_lower = fp.lower()
    flags = g.setdefault("flags", {})
    # "changed_code" should include core library AND research code (workspaces), since research is the primary user.
    if (
        fp.startswith("core/src/")
        or fp.startswith("research/shared/strategies/")
        or fp.startswith("research/workspaces/")
        or fp.startswith("research/catalog/")
        or "/core/src/" in fp_lower
        or "/research/shared/strategies/" in fp_lower
        or "/research/workspaces/" in fp_lower
        or "/research/catalog/" in fp_lower
    ):
        flags["changed_code"] = True

    # Track-level CURRENT updates (running record of state).
    if (
        (
            fp.startswith(".cursor/project/docs/context/tracks/")
            or "/.cursor/project/docs/context/tracks/" in fp_lower
            or fp.startswith("docs/context/tracks/")
            or "/docs/context/tracks/" in fp_lower
        )
        and fp_lower.endswith("/current.md")
    ):
        flags["current_updated"] = True

    # Task envelope updates (running record per task).
    if (
        fp.startswith(".cursor/project/tasks/tracks/")
        or "/.cursor/project/tasks/tracks/" in fp_lower
        or fp.startswith("tasks/tracks/")
        or "/tasks/tracks/" in fp_lower
    ):
        # Any edit inside a task folder counts as task record updated.
        flags["task_updated"] = True
    if (
        (
            fp.startswith(".cursor/project/docs/context/tracks/")
            or "/.cursor/project/docs/context/tracks/" in fp_lower
            or fp.startswith("docs/context/tracks/")
            or "/docs/context/tracks/" in fp_lower
        )
        and "/checkpoints/" in fp_lower
        and fp_lower.endswith(".md")
    ):
        flags["checkpoint_updated"] = True
    if (
        (
            fp.startswith(".cursor/project/docs/results/tracks/")
            or "/.cursor/project/docs/results/tracks/" in fp_lower
            or fp.startswith("docs/results/tracks/")
            or "/docs/results/tracks/" in fp_lower
        )
        and fp_lower.endswith("/latest.md")
    ):
        flags["results_updated"] = True

    c["last_generation_id"] = str(gen)
    c["last_seen_ts"] = int(time.time())
    _save_state(state)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"changed_files_{conv}_{gen}.txt"
    report_path.write_text("\n".join(sorted(edited)) + "\n")


if __name__ == "__main__":
    main()

