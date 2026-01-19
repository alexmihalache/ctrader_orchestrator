from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_WS_RE = re.compile(r"^[a-zA-Z0-9_\\-]+$")


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _workspaces_root(repo_root: Path) -> Path:
    return repo_root / "research" / "workspaces"


def _workspace_dir(repo_root: Path, name: str) -> Path:
    return _workspaces_root(repo_root) / name


def _validate_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError("workspace name is required")
    if not _WS_RE.match(name):
        raise ValueError("workspace name must match ^[a-zA-Z0-9_-]+$")
    if name in {".", ".."}:
        raise ValueError("invalid workspace name")
    return name


def _default_export(repo_root: Path, name: str) -> dict[str, Any]:
    # Relative paths on purpose (portable across machines).
    artifacts_root = f"research/workspaces/{name}/artifacts"
    return {
        "workspace_id": name,
        "title": f"{name}",
        "updated_at": _utc_now_iso(),
        "tags": [],
        "artifacts": {
            "artifacts_root": artifacts_root,
            "duckdb_path": f"{artifacts_root}/results.duckdb",
            "key_tables": ["runs", "job_metrics", "trades", "daily_metrics"],
        },
        "high_signal_outputs": [],
        "status": {
            "summary": "",
            "next_actions": [],
        },
        "links": {
            "uv_docs": "docs/UV_WORKSPACE.md",
            "library_docs": "documentation/LIBRARY.md",
        },
    }


def create_workspace(name: str) -> dict[str, Any]:
    repo_root = _repo_root()
    name = _validate_name(name)
    ws_dir = _workspace_dir(repo_root, name)
    if ws_dir.exists():
        raise FileExistsError(f"workspace already exists: {ws_dir}")

    (ws_dir / "context").mkdir(parents=True, exist_ok=False)
    (ws_dir / "artifacts").mkdir(parents=True, exist_ok=False)
    (ws_dir / "runs").mkdir(parents=True, exist_ok=False)
    (ws_dir / "notebooks").mkdir(parents=True, exist_ok=False)

    export_path = ws_dir / "context" / "EXPORT.json"
    export = _default_export(repo_root, name)
    export_path.write_text(json.dumps(export, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return {"ok": True, "workspace": name, "path": str(ws_dir), "export_path": str(export_path)}


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="new_workspace")
    p.add_argument("name", help="Workspace name, e.g. research_2")
    args = p.parse_args(argv)

    res = create_workspace(str(args.name))
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

