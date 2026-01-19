from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional


@dataclass(frozen=True)
class EnvLoadResult:
    loaded: int
    skipped: int


def _parse_env_lines(lines: Iterable[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]
        out[key] = value
    return out


def load_env_file(path: Path, *, override: bool = False) -> EnvLoadResult:
    """
    Minimal .env loader (no third-party deps).

    Decision: support the legacy harness `.env` format (KEY=VALUE lines) while keeping secrets out of code/commits.
    """
    if not path.is_file():
        return EnvLoadResult(loaded=0, skipped=0)

    parsed = _parse_env_lines(path.read_text(encoding="utf-8").splitlines())
    loaded = 0
    skipped = 0
    for k, v in parsed.items():
        if not override and os.environ.get(k) is not None:
            skipped += 1
            continue
        os.environ[k] = v
        loaded += 1
    return EnvLoadResult(loaded=loaded, skipped=skipped)


def default_env_path(repo_root: Path) -> Path:
    return repo_root / ".env"


