from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Protocol

from ..core.models import Build, Job, ParameterSet, Scenario, Strategy


@dataclass(frozen=True)
class PluginContext:
    strategy: Strategy
    build: Optional[Build]
    params: Optional[ParameterSet]
    scenario: Optional[Scenario]
    job: Optional[Job]
    job_raw_dir: Optional[Path]


class StrategyPlugin(Protocol):
    """
    Strategy-specific extension surface.

    Decision: plugins can add validation, extra ingest, extra inspections, and optional table migrations
    without changing core harness code paths.
    """

    plugin_id: str

    def migrations(self) -> list[str]:  # optional DDL
        return []

    def validate_params(self, params_json: dict[str, Any]) -> list[str]:
        return []

    def ingest(self, ctx: PluginContext, store: Any) -> None:
        """
        Optional: ingest strategy-specific artifacts into plugin-specific DuckDB tables.

        `store` is intentionally typed as Any to avoid plugin->store coupling in the interface.
        """
        return

    def inspect(self, ctx: PluginContext) -> Optional[dict[str, Any]]:
        return None

    def prepare_params(self, ctx: PluginContext, params_json: dict[str, Any]) -> Optional[dict[str, Any]]:
        """
        Optional: return parameter overrides to apply at runtime (job-specific).

        This is intentionally NOT persisted as a new ParameterSet / params_id. It's meant for
        run-specific wiring like output paths, filenames, or other non-research knobs.
        """
        return None

    def rank_jobs(self, store: Any, job_ids: list[str]) -> Optional[list[dict[str, Any]]]:
        """
        Optional: strategy-specific ranking logic for a set of job_ids.

        If None is returned, the CLI will fall back to core ranking.
        """
        return None


_PLUGINS: dict[str, StrategyPlugin] = {}


def register_plugin(plugin: StrategyPlugin) -> None:
    _PLUGINS[plugin.plugin_id] = plugin


def get_plugin(plugin_id: str) -> Optional[StrategyPlugin]:
    return _PLUGINS.get(plugin_id)


