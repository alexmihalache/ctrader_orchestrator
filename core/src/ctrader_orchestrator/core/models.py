from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal


EngineId = Literal["ctrader"]
LanguageId = Literal["csharp"]


@dataclass(frozen=True)
class Strategy:
    strategy_id: str
    engine: EngineId
    language: LanguageId
    source_dir: Path
    metadata_json: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Build:
    build_id: str
    strategy_id: str
    created_at_utc: str  # ISO8601
    artifact_path: Path
    toolchain_versions: dict[str, str] = field(default_factory=dict)
    build_config: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParameterSet:
    params_id: str
    strategy_id: str
    schema_version: str
    params_json: dict[str, Any]


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    symbol: str
    period: str
    start: str  # ISO date or datetime string
    end: str
    commission: float
    starting_balance: float
    profile: str
    metadata_json: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Job:
    job_id: str
    strategy_id: str
    build_id: str
    params_id: str
    scenario_id: str
    created_at_utc: str
    tags: list[str] = field(default_factory=list)


def utc_now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


