from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_report_json(path: Path) -> dict[str, Any]:
    """
    Load a cTrader `report.json` payload from disk.

    Decision: be strict about file existence and JSON validity, but keep payload schema
    validation lightweight because cTrader versions can vary.
    """
    if not path.is_file():
        raise FileNotFoundError(f"report.json not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in report.json: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"report.json payload must be a JSON object: {path}")
    return payload

