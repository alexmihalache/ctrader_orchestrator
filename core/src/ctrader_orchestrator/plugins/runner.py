from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from .api import PluginContext, StrategyPlugin


def _utcnow() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _migration_id(sql: str) -> str:
    # Decision: stable migration ids derived from SQL content (portable, no manual numbering required).
    return hashlib.sha256(sql.encode("utf-8")).hexdigest()[:12]


def ensure_plugin_migrations_table(store: Any) -> None:
    store.execute(
        """
        CREATE TABLE IF NOT EXISTS plugin_migrations (
          plugin_id VARCHAR,
          migration_id VARCHAR,
          applied_at TIMESTAMP
        );
        """.strip()
    )


def apply_migrations(store: Any, plugin: StrategyPlugin) -> list[str]:
    """
    Apply plugin migrations idempotently.

    Returns the migration_ids applied on this call.
    """
    ensure_plugin_migrations_table(store)
    applied: list[str] = []
    con = store._connect()  # noqa: SLF001 (internal helper)
    try:
        for sql in plugin.migrations():
            mid = _migration_id(sql)
            exists = con.execute(
                "SELECT COUNT(*) FROM plugin_migrations WHERE plugin_id = ? AND migration_id = ?",
                [plugin.plugin_id, mid],
            ).fetchone()[0]
            if int(exists) > 0:
                continue
            con.execute(sql)
            con.execute(
                "INSERT INTO plugin_migrations (plugin_id, migration_id, applied_at) VALUES (?, ?, ?)",
                [plugin.plugin_id, mid, _utcnow()],
            )
            applied.append(mid)
    finally:
        con.close()
    return applied


def validate_params(plugin: StrategyPlugin, params_json: dict[str, Any]) -> None:
    errors = plugin.validate_params(params_json)
    if errors:
        joined = "\n".join(f"- {e}" for e in errors)
        raise ValueError(f"Plugin param validation failed for plugin_id={plugin.plugin_id}:\n{joined}")


def run_ingest(store: Any, plugin: StrategyPlugin, ctx: PluginContext) -> None:
    apply_migrations(store, plugin)
    plugin.ingest(ctx, store)


