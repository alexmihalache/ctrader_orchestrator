from __future__ import annotations

from datetime import datetime
import time
import gzip
from pathlib import Path
from typing import Any, Optional

import json

from ..inspectors.tick_file import preview_tick_file
from .api import PluginContext, StrategyPlugin, register_plugin


class TickcapturePlugin:
    plugin_id = "tickcapture"

    def migrations(self) -> list[str]:
        return [
            """
            CREATE TABLE IF NOT EXISTS plugin__tickcapture__ticks (
              job_id VARCHAR,
              ts TIMESTAMP,
              bid DOUBLE,
              ask DOUBLE,
              spread DOUBLE,
              raw_line VARCHAR
            );
            """.strip()
        ]

    def validate_params(self, params_json: dict[str, Any]) -> list[str]:
        # Decision: FilePath / FileNameSuffix are run-specific wiring and are set at runtime by the plugin
        # (via prepare_params). Keep params-add permissive so ParameterSets remain “research knobs”.
        return []

    def prepare_params(self, ctx: PluginContext, params_json: dict[str, Any]) -> Optional[dict[str, Any]]:
        if not ctx.job or not ctx.job_raw_dir:
            return None

        # Canonical plugin-owned output location under artifacts/.
        # We infer artifacts root from job_raw_dir = artifacts/jobs/<job_id>/raw.
        try:
            artifacts_root = ctx.job_raw_dir.parents[2]
        except Exception:
            return None

        out_dir = artifacts_root / "plugins" / self.plugin_id / "outputs" / ctx.strategy.strategy_id
        out_dir.mkdir(parents=True, exist_ok=True)

        base_suffix = str((params_json.get("FileNameSuffix") or "tickcapture")).strip()
        suffix = f"{base_suffix}__{ctx.job.job_id}"

        return {"FilePath": str(out_dir), "FileNameSuffix": suffix}

    def _effective_params(self, ctx: PluginContext) -> dict[str, Any]:
        """
        Prefer runtime-resolved params if present (job-specific overlays), otherwise fall back to the
        persisted ParameterSet params_json.
        """
        base = dict((ctx.params.params_json if ctx.params else {}) or {})
        if not ctx.job_raw_dir:
            return base
        rp = ctx.job_raw_dir / "resolved_params.json"
        if not rp.is_file():
            return base
        try:
            raw = json.loads(rp.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return dict(raw)
        except Exception:
            return base
        return base

    def ingest(self, ctx: PluginContext, store: Any) -> None:
        if not ctx.job or not ctx.scenario or not ctx.params:
            return
        eff = self._effective_params(ctx)
        file_path = str((eff.get("FilePath") or "")).strip()
        suffix = str((eff.get("FileNameSuffix") or "")).strip()
        if not file_path or not suffix:
            return

        base = Path(file_path)
        candidates = [
            base / f"{ctx.scenario.symbol}_ticks__{suffix}.csv.gz",
            base / f"{ctx.scenario.symbol}_ticks__{suffix}.csv",
            base / f"{ctx.scenario.symbol}_ticks__{suffix}.txt",
            base / f"{ctx.scenario.symbol}_ticks__{suffix}.txt.gz",
        ]
        tick_file: Optional[Path] = None
        for p in candidates:
            if p.is_file():
                tick_file = p
                break
        if tick_file is None:
            return

        # Replace rows for this job_id to be idempotent.
        store.execute("DELETE FROM plugin__tickcapture__ticks WHERE job_id = ?", [ctx.job.job_id])

        t0 = time.time()

        # Fast path: CSV/CSV.GZ -> DuckDB read_csv (no Python per-line parsing).
        if tick_file.suffix == ".csv" or tick_file.suffixes[-2:] == [".csv", ".gz"]:
            # Decision: keep schema stable; raw_line is NULL for CSV ingests.
            store.execute(
                """
                INSERT INTO plugin__tickcapture__ticks (job_id, ts, bid, ask, spread, raw_line)
                SELECT
                  ? AS job_id,
                  ts,
                  bid,
                  ask,
                  spread,
                  NULL AS raw_line
                FROM read_csv(
                  ?,
                  header=true,
                  columns={'ts':'TIMESTAMP','bid':'DOUBLE','ask':'DOUBLE','spread':'DOUBLE'},
                  timestampformat='%Y-%m-%d %H:%M:%S.%f'
                )
                """.strip(),
                [ctx.job.job_id, str(tick_file)],
            )
            dt = time.time() - t0
            try:
                print(f"[tickcapture] ingested {tick_file.name} via read_csv in {dt:.2f}s")
            except Exception:
                pass
            return

        def _parse_line(line: str) -> Optional[list[Any]]:
            # Example:
            # 2024-01-02 00:00:00.627, Bid: 16842.4, Ask: 16844.3, Spread: 1.9
            parts = [p.strip() for p in line.split(",")]
            if not parts:
                return None
            try:
                ts = datetime.strptime(parts[0], "%Y-%m-%d %H:%M:%S.%f")
            except Exception:
                return None

            bid = ask = spread = None
            for p in parts[1:]:
                if p.startswith("Bid:"):
                    try:
                        bid = float(p.split(":", 1)[1].strip())
                    except Exception:
                        bid = None
                elif p.startswith("Ask:"):
                    try:
                        ask = float(p.split(":", 1)[1].strip())
                    except Exception:
                        ask = None
                elif p.startswith("Spread:"):
                    try:
                        spread = float(p.split(":", 1)[1].strip())
                    except Exception:
                        spread = None
            return [ctx.job.job_id, ts, bid, ask, spread, line]

        batch: list[list[Any]] = []
        # Fallback: v0 text format (.txt or .txt.gz).
        opener = tick_file.open
        if tick_file.suffix == ".gz":
            opener = lambda *a, **k: gzip.open(tick_file, "rt", encoding="utf-8", errors="ignore")  # type: ignore

        with opener("r", encoding="utf-8", errors="ignore") as f:  # type: ignore[arg-type]
            for raw in f:
                row = _parse_line(raw.strip())
                if row is None:
                    continue
                batch.append(row)
                if len(batch) >= 10_000:
                    store.executemany(
                        """
                        INSERT INTO plugin__tickcapture__ticks (job_id, ts, bid, ask, spread, raw_line)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """.strip(),
                        batch,
                    )
                    batch.clear()
        if batch:
            store.executemany(
                """
                INSERT INTO plugin__tickcapture__ticks (job_id, ts, bid, ask, spread, raw_line)
                VALUES (?, ?, ?, ?, ?, ?)
                """.strip(),
                batch,
            )

        dt = time.time() - t0
        try:
            print(f"[tickcapture] ingested {tick_file.name} via python-parse in {dt:.2f}s")
        except Exception:
            pass

    def inspect(self, ctx: PluginContext) -> Optional[dict[str, Any]]:
        if not ctx.job or not ctx.scenario or not ctx.params or not ctx.job_raw_dir:
            return None

        # Plugin-owned inspection (reuses output helper; core remains strategy-agnostic).
        eff = self._effective_params(ctx)
        res = preview_tick_file(symbol=ctx.scenario.symbol, params_json=eff, max_lines=10)
        return {"plugin_id": self.plugin_id, "inspection": res}


register_plugin(TickcapturePlugin())  # side-effect registration


