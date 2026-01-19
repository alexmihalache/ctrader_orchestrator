from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ArtifactPaths:
    root: Path

    def builds_dir(self) -> Path:
        return self.root / "builds"

    def build_dir(self, strategy_id: str, build_id: str) -> Path:
        return self.builds_dir() / strategy_id / build_id

    def materialized_cbotsets_dir(self) -> Path:
        return self.root / "materialized_cbotsets"

    def cbotset_path(self, strategy_id: str, build_id: str, params_id: str) -> Path:
        return self.materialized_cbotsets_dir() / strategy_id / build_id / f"{params_id}.cbotset"

    def jobs_dir(self) -> Path:
        return self.root / "jobs"

    def job_dir(self, job_id: str) -> Path:
        return self.jobs_dir() / job_id

    def job_raw_dir(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "raw"

    def job_meta_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "meta.json"


def default_artifacts_root(repo_root: Path) -> Path:
    # Default to the "primary" research workspace output root to keep repo root clean.
    # Other workspaces should pass `--artifacts-root` explicitly.
    return repo_root / "research" / "workspaces" / "research_1" / "artifacts"


