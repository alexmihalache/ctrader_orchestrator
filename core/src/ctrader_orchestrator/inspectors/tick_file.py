from __future__ import annotations

import gzip
from pathlib import Path
from typing import Any, Optional


def preview_tick_file(
    *,
    symbol: str,
    params_json: dict[str, Any],
    max_lines: int = 10,
) -> Optional[dict[str, Any]]:
    """
    Output-specific helper (intended for plugins):
    - If a strategy writes a tick file using params {FilePath, FileNameSuffix} and naming convention
      "<SYMBOL>_ticks__<suffix>.txt", preview it.
    """
    file_path = str((params_json.get("FilePath") or "")).strip()
    suffix = str((params_json.get("FileNameSuffix") or "")).strip()
    if not file_path or not suffix:
        return None

    base = Path(file_path)
    candidates = [
        base / f"{symbol}_ticks__{suffix}.csv.gz",
        base / f"{symbol}_ticks__{suffix}.csv",
        base / f"{symbol}_ticks__{suffix}.txt",
        base / f"{symbol}_ticks__{suffix}.txt.gz",
    ]

    tick_file: Optional[Path] = None
    for p in candidates:
        if p.is_file():
            tick_file = p
            break
    if tick_file is None:
        return {"tick_file_expected": str(candidates[0]), "exists": False, "candidates": [str(p) for p in candidates]}

    n = max(1, int(max_lines))
    if tick_file.suffix == ".gz":
        with gzip.open(tick_file, "rt", encoding="utf-8", errors="ignore") as f:
            preview: list[str] = []
            for _ in range(n):
                line = f.readline()
                if not line:
                    break
                preview.append(line.rstrip("\n"))
    else:
        preview = tick_file.read_text(encoding="utf-8", errors="ignore").splitlines()[:n]

    return {"tick_file": str(tick_file), "preview_lines": preview}


