from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CatalogItem:
    workspace_id: str
    export_path: str
    updated_at: str
    title: str
    tags: list[str]


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _workspace_exports_root(repo_root: Path) -> Path:
    return repo_root / "research" / "workspaces"


def _catalog_root(repo_root: Path) -> Path:
    return repo_root / "research" / "catalog"


def _load_export(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"EXPORT.json must be a JSON object: {path}")
    return raw


def _as_item(workspace_id: str, export_path: Path, export: dict[str, Any]) -> CatalogItem:
    title = str(export.get("title") or workspace_id)
    updated_at = str(export.get("updated_at") or "")
    tags = export.get("tags") or []
    if not isinstance(tags, list):
        tags = []
    tags_s = [str(t) for t in tags if str(t).strip()]
    return CatalogItem(
        workspace_id=workspace_id,
        export_path=str(export_path),
        updated_at=updated_at,
        title=title,
        tags=tags_s,
    )


def rebuild() -> dict[str, Any]:
    repo_root = _repo_root()
    workspaces_root = _workspace_exports_root(repo_root)
    catalog_root = _catalog_root(repo_root)

    exports_dir = catalog_root / "exports"
    index_path = catalog_root / "INDEX.jsonl"

    exports_dir.mkdir(parents=True, exist_ok=True)
    items: list[CatalogItem] = []

    if workspaces_root.is_dir():
        for ws_dir in sorted(p for p in workspaces_root.iterdir() if p.is_dir()):
            export_path = ws_dir / "context" / "EXPORT.json"
            if not export_path.is_file():
                continue
            export = _load_export(export_path)
            ws_id = str(export.get("workspace_id") or ws_dir.name).strip() or ws_dir.name

            # Normalize/copy export into catalog for faster access (optional convenience).
            (exports_dir / f"{ws_dir.name}.json").write_text(
                json.dumps(export, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            items.append(_as_item(ws_id, export_path, export))

    # Sort newest-first where possible; fall back to name.
    def _sort_key(it: CatalogItem) -> tuple[str, str]:
        # ISO8601 sorts lexicographically if consistent; if empty, put last.
        return (it.updated_at or "", it.workspace_id)

    items_sorted = sorted(items, key=_sort_key, reverse=True)

    # Write jsonl index (small, grep-friendly).
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8") as f:
        for it in items_sorted:
            f.write(
                json.dumps(
                    {
                        "workspace_id": it.workspace_id,
                        "title": it.title,
                        "updated_at": it.updated_at,
                        "tags": it.tags,
                        "export_path": it.export_path,
                    },
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
                + "\n"
            )

    return {"ok": True, "generated_at": _utc_now_iso(), "workspaces": len(items_sorted), "index_path": str(index_path)}


def main() -> int:
    res = rebuild()
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

