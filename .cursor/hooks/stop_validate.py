#!/usr/bin/env python3
import json
import re
import sys
import time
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
COMMANDS_LOG_PATH = HOOKS_BASE / "commands.jsonl"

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


def _save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True))


def _write_report(conv, gen, lines):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORTS_DIR / f"stop_report_{conv}_{gen}.md"
    p.write_text("\n".join(lines) + "\n")
    return p


def _tail_lines(path: Path, max_lines: int = 2000, max_bytes: int = 2_000_000) -> list[str]:
    """
    Read last ~max_lines lines from a potentially large file without loading all of it.
    """
    if not path.exists():
        return []
    try:
        size = path.stat().st_size
        with path.open("rb") as f:
            if size > max_bytes:
                f.seek(-max_bytes, 2)
            data = f.read().decode("utf-8", errors="replace")
        lines = data.splitlines()
        return lines[-max_lines:]
    except Exception:
        try:
            return path.read_text().splitlines()[-max_lines:]
        except Exception:
            return []


def _read_last_rollup_ts(path: Path) -> int:
    """
    Parse the last recorded unix ts=... from an existing command_rollup.md.
    """
    if not path.exists():
        return 0
    try:
        lines = path.read_text().splitlines()
    except Exception:
        return 0
    for ln in reversed(lines[-500:]):
        m = re.search(r"\bts=(\d+)\b", ln)
        if m:
            try:
                return int(m.group(1))
            except Exception:
                return 0
    return 0


def _append_command_rollups():
    """
    Durable rollup: append new command audit entries (from tmp/agent/_hooks/commands.jsonl)
    into docs/results/tracks/<TRK>/command_rollup.md.

    This is "best effort" and never raises; it should not block stop_validate.
    """
    try:
        lines = _tail_lines(COMMANDS_LOG_PATH, max_lines=3000)
        if not lines:
            return

        # Determine per-track last_ts from existing rollups.
        last_ts_by_trk: dict[str, int] = {}

        def _rollup_path(trk: str) -> Path:
            return Path(f"docs/results/tracks/{trk}/command_rollup.md")

        entries_by_trk: dict[str, list[dict]] = {}
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            try:
                e = json.loads(ln)
            except Exception:
                continue
            trk = (e.get("trk") or "").strip()
            if not trk:
                continue
            ts = e.get("ts")
            if not isinstance(ts, int):
                continue
            if trk not in last_ts_by_trk:
                last_ts_by_trk[trk] = _read_last_rollup_ts(_rollup_path(trk))
            if ts <= last_ts_by_trk[trk]:
                continue
            entries_by_trk.setdefault(trk, []).append(e)

        for trk, ents in entries_by_trk.items():
            ents.sort(key=lambda x: x.get("ts", 0))
            out_dir = Path(f"docs/results/tracks/{trk}")
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / "command_rollup.md"

            header_needed = not out_path.exists()
            with out_path.open("a", encoding="utf-8") as f:
                if header_needed:
                    f.write(f"# Command rollup\n")
                    f.write(f"TRK: {trk}\n")
                    f.write("\n")
                    f.write("- Source of truth: `tmp/agent/_hooks/commands.jsonl` (append-only)\n")
                    f.write("- This file is a durable rollup (appended by `stop_validate`)\n")
                    f.write("\n")

                for e in ents:
                    ts = int(e["ts"])
                    iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))
                    conv = e.get("conversation_id") or ""
                    gen = e.get("generation_id") or ""
                    perm = e.get("result_permission") or ""
                    reason = e.get("result_reason") or ""
                    cmd = e.get("command") or ""
                    cmd_one = cmd.splitlines()[0].strip()
                    if len(cmd_one) > 180:
                        cmd_one = cmd_one[:180] + "…"
                    f.write(f"- {iso} ts={ts} conv={conv} gen={gen} perm={perm} reason={reason}\n")
                    f.write(f"  - cmd: `{cmd_one}`\n")
    except Exception:
        return


def main():
    hook = _read()
    conv = hook.get("conversation_id") or hook.get("conversationId") or "unknown"
    gen = hook.get("generation_id") or hook.get("generationId") or "unknown"

    state = _load_state()
    # Some Cursor versions omit generation_id on stop hooks. Fall back to the last generation
    # recorded by record_after_edit.py for this conversation.
    if gen == "unknown" and conv != "unknown":
        gen = state.get(str(conv), {}).get("last_generation_id") or gen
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

    # -------------------------------------------------------------------------
    # Review-driven validators (only applied to files touched this generation)
    # -------------------------------------------------------------------------
    scid_re = re.compile(r"^\d{8}-\d{3}$")

    def _normalize(p: str) -> str:
        return str(p or "").replace("\\", "/")

    def _read_text_any(path_str: str) -> str:
        # Hooks may record absolute paths; try absolute first, else repo-relative.
        p = Path(path_str)
        try:
            return p.read_text()
        except Exception:
            if p.is_absolute():
                # Best-effort: convert absolute "/.../<repo>/(...)" to relative "(...)".
                parts = _normalize(path_str).split("/ctrader_orchestrator/", 1)
                if len(parts) == 2:
                    try:
                        return Path(parts[1]).read_text()
                    except Exception:
                        return ""
            return ""

    # Track isolation: CURRENT.md must contain exactly one TRK header that matches folder name.
    isolation_violations = []
    scid_violations = []
    checkpoint_quality_violations = []

    for f in edited:
        fp = _normalize(f)
        fp_lower = fp.lower()

        if "/docs/context/tracks/" in fp_lower and fp_lower.endswith("/current.md"):
            # expected TRK from path segment after /tracks/
            expected_trk = ""
            try:
                after = fp_lower.split("/docs/context/tracks/", 1)[1]
                expected_trk = after.split("/", 1)[0]
            except Exception:
                expected_trk = ""

            content = _read_text_any(fp)
            if not content:
                isolation_violations.append(f"Could not read CURRENT.md for isolation check: {fp}")
                continue

            trk_lines = [ln.strip() for ln in content.splitlines() if ln.strip().startswith("TRK:")]
            trk_vals = []
            for ln in trk_lines:
                val = ln.split("TRK:", 1)[1].strip()
                if val:
                    trk_vals.append(val)
            uniq = sorted(set(trk_vals))
            if len(uniq) != 1:
                isolation_violations.append(
                    f"Track isolation: {fp} must contain exactly one TRK header; found {len(uniq)} ({', '.join(uniq) if uniq else 'none'})."
                )
            else:
                declared = uniq[0]
                if expected_trk and declared.lower() != expected_trk:
                    isolation_violations.append(
                        f"Track isolation: {fp} declared TRK '{declared}' but path implies '{expected_trk}'."
                    )

            scid_line = next((ln.strip() for ln in content.splitlines() if ln.strip().startswith("SCID:")), None)
            if scid_line:
                scid_val = scid_line.split("SCID:", 1)[1].strip()
                if scid_val and not scid_re.match(scid_val):
                    scid_violations.append(f"SCID format invalid in {fp}: '{scid_val}' (expected YYYYMMDD-NNN).")

        if "/checkpoints/" in fp_lower and fp_lower.endswith(".md"):
            content = _read_text_any(fp)
            if content:
                missing = []
                for required in ("Evidence / results", "Files changed", "Next actions"):
                    if required not in content:
                        missing.append(required)
                if missing:
                    checkpoint_quality_violations.append(
                        f"Checkpoint quality: {fp} missing sections: {', '.join(missing)}."
                    )

    if isolation_violations:
        warnings.append("Track isolation violations:")
        warnings += [f"- {w}" for w in isolation_violations]
        try:
            state[str(conv)]["generations"][str(gen)]["flags"]["track_isolation_violation"] = True
        except Exception:
            pass

    if scid_violations:
        warnings.append("SCID format violations:")
        warnings += [f"- {w}" for w in scid_violations]
        try:
            state[str(conv)]["generations"][str(gen)]["flags"]["scid_invalid"] = True
        except Exception:
            pass

    if checkpoint_quality_violations:
        warnings.append("Checkpoint quality warnings:")
        warnings += [f"- {w}" for w in checkpoint_quality_violations]

    required_paths = [
        # Prefer repo-root canonical artifacts if present; otherwise legacy .cursor/project.
        Path("docs/context/INDEX.md") if Path("docs/context/INDEX.md").exists() else Path(".cursor/project/docs/context/INDEX.md"),
        Path("docs/DECISIONS.MD") if Path("docs/DECISIONS.MD").exists() else Path(".cursor/project/docs/DECISIONS.MD"),
        Path("docs/RUNBOOK.md") if Path("docs/RUNBOOK.md").exists() else Path(".cursor/project/docs/RUNBOOK.md"),
        Path("docs/context/_templates/TRACK_CURRENT.md") if Path("docs/context/_templates/TRACK_CURRENT.md").exists() else Path(".cursor/project/docs/context/_templates/TRACK_CURRENT.md"),
        Path("docs/context/_templates/CHECKPOINT.md") if Path("docs/context/_templates/CHECKPOINT.md").exists() else Path(".cursor/project/docs/context/_templates/CHECKPOINT.md"),
        Path("docs/results/_templates/TRACK_LATEST.md") if Path("docs/results/_templates/TRACK_LATEST.md").exists() else Path(".cursor/project/docs/results/_templates/TRACK_LATEST.md"),
        Path("tasks/_templates/TASK.md") if Path("tasks/_templates/TASK.md").exists() else Path(".cursor/project/tasks/_templates/TASK.md"),
        Path("tasks/_templates/CONTEXT.md") if Path("tasks/_templates/CONTEXT.md").exists() else Path(".cursor/project/tasks/_templates/CONTEXT.md"),
    ]
    missing_required = [str(p) for p in required_paths if not p.exists()]
    if missing_required:
        warnings.append("Missing required core artifacts:")
        warnings += [f"- {p}" for p in missing_required]

    if flags.get("changed_code") and not flags.get("checkpoint_updated"):
        warnings.append(
            "Code changed in this generation but no checkpoint was updated in this generation (docs/context/tracks/**/checkpoints/*.md). Create a checkpoint."
        )
    if flags.get("changed_code") and not flags.get("results_updated"):
        warnings.append(
            "Code changed in this generation but no results latest.md was updated in this generation (docs/results/tracks/**/latest.md). If you ran tests/backtests, update results; otherwise ignore."
        )
    if flags.get("changed_code") and not flags.get("current_updated"):
        warnings.append(
            "Code changed in this generation but track CURRENT.md was not updated (docs/context/tracks/<TRK>/CURRENT.md). Update CURRENT with status/next actions."
        )
    if flags.get("changed_code") and not flags.get("task_updated"):
        warnings.append(
            "Code changed in this generation but no task envelope was updated (tasks/tracks/<TRK>/<TASKID>/...). Create/update TASK.md + CONTEXT.md."
        )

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

    # Rollup: keep last ~50 entries, most recent first.
    try:
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        rollup_path = REPORTS_DIR / "ROLLUP.md"
        entry = [f"- {ts} conv={conv} gen={gen} warnings={len(warnings)}"]
        for w in warnings[:8]:
            entry.append(f"  - {w}")
        existing = rollup_path.read_text().splitlines() if rollup_path.exists() else []
        existing_entries = [ln for ln in existing if ln.startswith("- ")]
        new_entries = (entry + existing_entries)[:50]
        out = ["# Stop reports rollup", f"Last updated: {ts}", "", "## Recent stop reports", *new_entries, ""]
        rollup_path.write_text("\n".join(out))
    except Exception:
        pass

    # Durable per-track command rollup (Option B).
    _append_command_rollups()

    try:
        _save_state(state)
    except Exception:
        pass

    if warnings:
        print(f"[hooks] stop_validate: WARN ({len(warnings)}) — see {report_path}")
    else:
        print(f"[hooks] stop_validate: OK — see {report_path}")


if __name__ == "__main__":
    main()

