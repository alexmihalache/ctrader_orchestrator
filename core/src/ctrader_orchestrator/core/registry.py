from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Generic, Optional, TypeVar

from .models import Build, Job, ParameterSet, Scenario, Strategy

T = TypeVar("T")


@dataclass(frozen=True)
class RegistryPaths:
    root: Path

    def _dir(self, name: str) -> Path:
        return self.root / "registry" / name

    def strategies_dir(self) -> Path:
        return self._dir("strategies")

    def builds_dir(self) -> Path:
        return self._dir("builds")

    def params_dir(self) -> Path:
        return self._dir("params")

    def scenarios_dir(self) -> Path:
        return self._dir("scenarios")

    def jobs_dir(self) -> Path:
        return self._dir("jobs")


class JsonFileRegistry:
    """
    Minimal registry persisted to JSON files under `artifacts/registry/*`.

    Decision: keep this dependency-free; DuckDB remains the results store.
    """

    def __init__(self, artifacts_root: Path) -> None:
        self._paths = RegistryPaths(root=artifacts_root)

    def _write(self, dir_path: Path, entity_id: str, payload: dict[str, Any]) -> Path:
        dir_path.mkdir(parents=True, exist_ok=True)
        out = dir_path / f"{entity_id}.json"
        out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return out

    def _read(self, dir_path: Path, entity_id: str) -> Optional[dict[str, Any]]:
        p = dir_path / f"{entity_id}.json"
        if not p.is_file():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    # ---- Strategy ----
    def put_strategy(self, s: Strategy) -> Path:
        return self._write(
            self._paths.strategies_dir(),
            s.strategy_id,
            {**asdict(s), "source_dir": str(s.source_dir)},
        )

    def get_strategy(self, strategy_id: str) -> Optional[Strategy]:
        raw = self._read(self._paths.strategies_dir(), strategy_id)
        if raw is None:
            return None
        return Strategy(
            strategy_id=str(raw["strategy_id"]),
            engine=str(raw["engine"]),  # type: ignore[arg-type]
            language=str(raw["language"]),  # type: ignore[arg-type]
            source_dir=Path(str(raw["source_dir"])),
            metadata_json=dict(raw.get("metadata_json") or {}),
        )

    # ---- Build ----
    def put_build(self, b: Build) -> Path:
        return self._write(
            self._paths.builds_dir(),
            b.build_id,
            {**asdict(b), "artifact_path": str(b.artifact_path)},
        )

    def get_build(self, build_id: str) -> Optional[Build]:
        raw = self._read(self._paths.builds_dir(), build_id)
        if raw is None:
            return None
        return Build(
            build_id=str(raw["build_id"]),
            strategy_id=str(raw["strategy_id"]),
            created_at_utc=str(raw["created_at_utc"]),
            artifact_path=Path(str(raw["artifact_path"])),
            toolchain_versions=dict(raw.get("toolchain_versions") or {}),
            build_config=dict(raw.get("build_config") or {}),
        )

    # ---- Params ----
    def put_params(self, p: ParameterSet) -> Path:
        return self._write(self._paths.params_dir(), p.params_id, asdict(p))

    def get_params(self, params_id: str) -> Optional[ParameterSet]:
        raw = self._read(self._paths.params_dir(), params_id)
        if raw is None:
            return None
        return ParameterSet(
            params_id=str(raw["params_id"]),
            strategy_id=str(raw["strategy_id"]),
            schema_version=str(raw["schema_version"]),
            params_json=dict(raw.get("params_json") or {}),
        )

    # ---- Scenario ----
    def put_scenario(self, s: Scenario) -> Path:
        return self._write(self._paths.scenarios_dir(), s.scenario_id, asdict(s))

    def get_scenario(self, scenario_id: str) -> Optional[Scenario]:
        raw = self._read(self._paths.scenarios_dir(), scenario_id)
        if raw is None:
            return None
        return Scenario(
            scenario_id=str(raw["scenario_id"]),
            symbol=str(raw["symbol"]),
            period=str(raw["period"]),
            start=str(raw["start"]),
            end=str(raw["end"]),
            commission=float(raw["commission"]),
            starting_balance=float(raw["starting_balance"]),
            profile=str(raw["profile"]),
            metadata_json=dict(raw.get("metadata_json") or {}),
        )

    # ---- Job ----
    def put_job(self, j: Job) -> Path:
        return self._write(self._paths.jobs_dir(), j.job_id, asdict(j))

    def get_job(self, job_id: str) -> Optional[Job]:
        raw = self._read(self._paths.jobs_dir(), job_id)
        if raw is None:
            return None
        return Job(
            job_id=str(raw["job_id"]),
            strategy_id=str(raw["strategy_id"]),
            build_id=str(raw["build_id"]),
            params_id=str(raw["params_id"]),
            scenario_id=str(raw["scenario_id"]),
            created_at_utc=str(raw["created_at_utc"]),
            tags=[str(x) for x in (raw.get("tags") or [])],
        )


