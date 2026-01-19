#!/usr/bin/env python3
import json
import os
import re
import sys
import time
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


def _hooks_base_dir() -> Path:
    # Prefer repo-root tmp/agent once migration is done; fall back to legacy .cursor/project/tmp/agent.
    for p in (Path("tmp/agent/_hooks"), Path(".cursor/project/tmp/agent/_hooks")):
        if p.exists():
            return p
    return Path("tmp/agent/_hooks")


STATE_PATH = _hooks_base_dir() / "state.json"
COMMANDS_LOG_PATH = _hooks_base_dir() / "commands.jsonl"
GATE_FILE = Path(".cursor/workflow_gate.enabled")
GATE_STRICT_FILE = Path(".cursor/workflow_gate.strict.enabled")

WATCHER_HINT = (
    "Background jobs must not be launched with a naked `&` because Cursor cannot react when they "
    "finish/fail. Either run in the foreground with `... 2>&1 | tee ...` and record the exit code, "
    "or background + add a foreground watcher (e.g. `wait`, or a `kill -0 $pid` loop)."
)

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
    r"(^|;|&&|\|\|)\s*rm\s+-rf\s+(\.cursor/project/)?tmp/agent/?$",
]

LONG_OUTPUT_HINT = re.compile(
    r"\b(pytest|python|uv\s+run|dotnet\s+test|npm\s+test|pnpm\s+test|go\s+test|cargo\s+test)\b"
)

ALLOW_WHEN_GATED = [
    r"^\s*git\s+status(\s|$)",
    r"^\s*git\s+diff(\s|$)",
    r"^\s*ls(\s|$)",
    r"^\s*pwd(\s|$)",
    r"^\s*cat(\s|$)",
    r"^\s*rg(\s|$)",
    r"^\s*grep(\s|$)",
]


def _has_naked_background(cmd: str) -> bool:
    """
    Detect standalone '&' (not '&&') which backgrounds a process.

    This is intentionally conservative; if we detect any standalone '&' anywhere in the command,
    we treat it as a backgrounding attempt.
    """
    if "&" not in cmd:
        return False
    for i, ch in enumerate(cmd):
        if ch != "&":
            continue
        prev_ch = cmd[i - 1] if i > 0 else ""
        next_ch = cmd[i + 1] if i + 1 < len(cmd) else ""
        # Ignore common non-background uses of '&':
        # - `2>&1` (stderr redirection)
        # - `&>` / `&>>` (bash/zsh redirect stdout+stderr)
        # - `|&` (bash/zsh pipe stdout+stderr)
        if prev_ch in (">", "|") or next_ch == ">":
            continue

        if prev_ch == "&" or next_ch == "&":
            # Part of '&&' (or '&&&' etc).
            continue

        return True
    return False


def _has_foreground_watcher(cmd: str) -> bool:
    """
    Heuristics for "shell stays alive until the job is done".
    """
    return bool(
        re.search(r"\bwait\b", cmd)
        or re.search(r"\bkill\s+-0\b", cmd)
        or (re.search(r"\bwhile\b", cmd) and re.search(r"\bsleep\b", cmd))
        or (re.search(r"\btail\b", cmd) and re.search(r"\bsleep\b", cmd))
    )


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


def _gate_strict_enabled():
    # Default SOFT when gate is enabled: warn/allow.
    # Strict mode (deny shell until docs updated) can be enabled by either:
    # - setting environment variable CURSOR_WORKFLOW_GATE_STRICT=1
    # - creating file .cursor/workflow_gate.strict.enabled
    if os.environ.get("CURSOR_WORKFLOW_GATE_STRICT") == "1":
        return True
    if GATE_STRICT_FILE.exists():
        return True
    return False


def main():
    data = _read()
    cmd = (_pick(data, "command", "cmd", default="") or "").strip()

    # ---------------------------------------------------------------------
    # Command audit log (append-only): best-effort, never blocks execution.
    # Note: we only have "beforeShellExecution" here; no exit codes are available.
    # ---------------------------------------------------------------------
    conv = _pick(data, "conversation_id", "conversationId", default=None)
    gen = _pick(data, "generation_id", "generationId", default=None)
    now_ts = int(time.time())
    audit_entry = {
        "ts": now_ts,
        "event": "beforeShellExecution",
        "conversation_id": conv,
        "generation_id": gen,
        "command": cmd,
    }
    # Include raw payload for forensics (schema varies across Cursor versions).
    audit_entry["payload"] = data

    # Best-effort "chat details": current track + SCID/CPID + task folder pointer.
    try:
        index_path = Path("docs/context/INDEX.md") if Path("docs/context/INDEX.md").exists() else Path(".cursor/project/docs/context/INDEX.md")
        if index_path.exists():
            txt = index_path.read_text()
            m = re.search(r"^LastTouchedTrack:\s*(.+?)\s*$", txt, flags=re.M)
            if m:
                trk = m.group(1).strip()
                audit_entry["trk"] = trk
                cur_path = Path(f"docs/context/tracks/{trk}/CURRENT.md")
                if not cur_path.exists():
                    cur_path = Path(f".cursor/project/docs/context/tracks/{trk}/CURRENT.md")
                if cur_path.exists():
                    cur = cur_path.read_text()
                    m_scid = re.search(r"^SCID:\s*(.+?)\s*$", cur, flags=re.M)
                    m_cpid = re.search(r"^CPID:\s*(.+?)\s*$", cur, flags=re.M)
                    m_task = re.search(r"^-\s*Task folder:\s*(.+?)\s*$", cur, flags=re.M)
                    if m_scid:
                        audit_entry["scid"] = m_scid.group(1).strip()
                    if m_cpid:
                        audit_entry["cpid"] = m_cpid.group(1).strip()
                    if m_task:
                        audit_entry["task_folder"] = m_task.group(1).strip()
    except Exception:
        pass

    def _audit_write(result_permission: str, continue_: bool, reason=None):
        try:
            COMMANDS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            entry = dict(audit_entry)
            entry["result_permission"] = result_permission
            entry["result_continue"] = bool(continue_)
            if reason:
                entry["result_reason"] = reason
            with COMMANDS_LOG_PATH.open("a", encoding="utf-8") as f:
                entry = dict(audit_entry)
                entry["result_permission"] = result_permission
                entry["result_continue"] = bool(continue_)
                if reason:
                    entry["result_reason"] = reason
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass

    # Guard against "naked backgrounding": Cursor won't get a completion/failure signal.
    if _has_naked_background(cmd) and not _has_foreground_watcher(cmd):
        # Enforce when workflow gate is enabled (and always in strict mode).
        if _gate_enabled() or _gate_strict_enabled():
            _audit_write("deny", False, "naked_background")
            return _respond(False, "deny", user="Denied: naked background job detected. Run in foreground or add a foreground watcher.", agent=WATCHER_HINT)
        _audit_write("ask", True, "naked_background")
        return _respond(
            True,
            "ask",
            user="Background job without a foreground watcher detected. Confirm if you really want to run this.",
            agent=WATCHER_HINT,
        )

    # Optional workflow gate: after code edits, require task record + CURRENT + checkpoint updates before more shell runs.
    if _gate_enabled() and conv is not None:
        strict = _gate_strict_enabled()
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
        if flags.get("changed_code"):
            missing = []
            if not flags.get("task_updated"):
                missing.append("task envelope")
            if not flags.get("current_updated"):
                missing.append("track CURRENT")
            if not flags.get("checkpoint_updated"):
                missing.append("checkpoint")

            is_read_only = any(re.search(pat, cmd) for pat in ALLOW_WHEN_GATED)
            if missing and not is_read_only:
                if strict:
                    _audit_write("deny", False, "workflow_gate_strict_missing_docs")
                    return _respond(
                        False,
                        "deny",
                        user=(
                            "Workflow gate (strict): code changed in this generation; update "
                            + ", ".join(missing)
                            + " before running more shell commands."
                        ),
                        agent=(
                            "To reduce friction, disable strict mode (remove `.cursor/workflow_gate.strict.enabled`) "
                            "or set `CURSOR_WORKFLOW_GATE_STRICT=0`."
                        ),
                    )

                _audit_write("allow", True, "workflow_gate_soft_missing_docs")
                return _respond(
                    True,
                    "allow",
                    agent=(
                        "Workflow gate (soft): code changed in this generation; please update "
                        + ", ".join(missing)
                        + " at the next milestone. "
                        "Enable strict blocking with `CURSOR_WORKFLOW_GATE_STRICT=1` or `.cursor/workflow_gate.strict.enabled`."
                    ),
                )

        # Always enforce track isolation violations when strict is enabled.
        if flags.get("track_isolation_violation") and not any(re.search(pat, cmd) for pat in ALLOW_WHEN_GATED):
            if strict:
                _audit_write("deny", False, "workflow_gate_strict_track_isolation_violation")
                return _respond(
                    False,
                    "deny",
                    user="Workflow gate (strict): track isolation violation detected (a track CURRENT.md contains another TRK). Fix CURRENT.md before running more shell commands.",
                )
            _audit_write("allow", True, "workflow_gate_soft_track_isolation_violation")
            return _respond(
                True,
                "allow",
                agent="Workflow gate (soft): track isolation violation detected (a track CURRENT.md contains another TRK). Fix CURRENT.md at the next milestone or enable strict mode to block.",
            )

    for pat in DANGEROUS:
        if re.search(pat, cmd):
            _audit_write("deny", False, "dangerous_command")
            return _respond(False, "deny", user="Denied: destructive command.")

    for pat in ASK:
        if re.search(pat, cmd):
            _audit_write("ask", True, "risky_command")
            return _respond(True, "ask", user="Risky command. Confirm if you really want to run this.")

    if LONG_OUTPUT_HINT.search(cmd) and "tee tmp/agent/" not in cmd and "tee .cursor/project/tmp/agent/" not in cmd:
        _audit_write("allow", True, "long_output_hint")
        return _respond(
            True,
            "allow",
            agent="Long output: redirect with `2>&1 | tee tmp/agent/<TRK>/last_cmd.log` and reference the file path.",
        )

    _audit_write("allow", True, "allow")
    return _respond(True, "allow")


if __name__ == "__main__":
    main()

