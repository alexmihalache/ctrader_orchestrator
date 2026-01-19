from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional


@dataclass(frozen=True)
class CBotsetChart:
    """Optional chart metadata embedded in `.cbotset`."""

    symbol: str
    period: str


def _to_ctrader_param_value(v: Any) -> str:
    """
    Decision: `.cbotset` parameter values are stored as strings for compatibility with cTrader CLI.
    """
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return format(v, ".15g")  # stable compact float representation
    if v is None:
        return ""
    return str(v)


def materialize_cbotset_json(
    *,
    params: Mapping[str, Any],
    chart: Optional[CBotsetChart] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if chart is not None:
        payload["Chart"] = {"Symbol": chart.symbol, "Period": chart.period}
    payload["Parameters"] = {str(k): _to_ctrader_param_value(v) for k, v in params.items()}
    return payload


def write_cbotset(
    *,
    out_path: Path,
    params: Mapping[str, Any],
    chart: Optional[CBotsetChart] = None,
) -> Path:
    """
    Write a `.cbotset` JSON file with deterministic formatting (useful for caching/hashing).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = materialize_cbotset_json(params=params, chart=chart)
    out_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return out_path


