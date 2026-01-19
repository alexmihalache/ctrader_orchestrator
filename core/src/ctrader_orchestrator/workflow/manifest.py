from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional


@dataclass(frozen=True)
class ManifestJob:
    strategy_id: str
    build_id: str
    scenario_id: str
    params_id: str
    label: str = ""
    tags: tuple[str, ...] = ()
    notes: str = ""
    raw: dict[str, Any] = None  # type: ignore[assignment]


def _as_str(v: Any) -> str:
    return str(v).strip()


def parse_manifest_jsonl(path: Path) -> list[ManifestJob]:
    """
    Parse `jobs.jsonl` (one JSON object per line) into typed `ManifestJob` objects.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Manifest not found: {path}")

    out: list[ManifestJob] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {i} of {path}: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"Each jsonl line must be a JSON object (line {i} of {path})")

        strategy_id = _as_str(obj.get("strategy_id"))
        build_id = _as_str(obj.get("build_id"))
        scenario_id = _as_str(obj.get("scenario_id"))
        params_id = _as_str(obj.get("params_id"))
        if not (strategy_id and build_id and scenario_id and params_id):
            raise ValueError(
                f"Missing required fields on line {i} of {path}. "
                "Required: strategy_id, build_id, scenario_id, params_id."
            )

        tags_raw = obj.get("tags") or []
        tags: tuple[str, ...]
        if isinstance(tags_raw, list):
            tags = tuple(_as_str(x) for x in tags_raw if _as_str(x))
        else:
            tags = ()

        out.append(
            ManifestJob(
                strategy_id=strategy_id,
                build_id=build_id,
                scenario_id=scenario_id,
                params_id=params_id,
                label=_as_str(obj.get("label")),
                tags=tags,
                notes=_as_str(obj.get("notes")),
                raw=dict(obj),
            )
        )
    return out


def iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    """
    Streaming iterator for jsonl files (useful for large manifests).
    """
    if not path.is_file():
        raise FileNotFoundError(f"Manifest not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {i} of {path}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"Each jsonl line must be a JSON object (line {i} of {path})")
            yield obj

