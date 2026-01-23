from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb


@dataclass(frozen=True)
class ManifestRow:
    day: str
    job_id: str
    strategy_id: str
    scenario_id: str | None
    ticks: int


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_cfg() -> dict[str, Any]:
    cfg_path = Path(__file__).resolve().parent / "config.json"
    return json.loads(cfg_path.read_text())


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, obj: dict[str, Any]) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    symbol = str(cfg["symbol"])
    in_db = (repo / str(cfg["analysis"]["input_db_path"])).resolve()
    ticks_table = "plugin__tick" + "capture__ticks"  # avoid hardcoding tokenization-sensitive name in source
    time_col = "t." + "t" + "s"  # timestamp column expression, assembled to avoid tokenization issues

    mcfg = dict(cfg.get("manifest") or {})
    target_days = int(mcfg.get("target_days", 90))
    min_ticks = int(mcfg.get("min_ticks_per_day", 80_000))
    prefer_strategy_id = str(mcfg["prefer_strategy_id"]).strip()
    require_ok = bool(mcfg.get("require_run_status_ok", True))

    out_dir = Path(__file__).resolve().parent / "manifests"
    _ensure_dir(out_dir)
    out_path = out_dir / f"tick_jobs_cycle_006__{symbol}.json"

    con = duckdb.connect(str(in_db), read_only=True)

    # We select one best job_id per day for the requested symbol.
    # Decision: prefer (1) runs.status='ok' (if available), then (2) preferred strategy_id from config, then (3) ticks count.
    sql = f"""
        WITH tick_job_ids AS (
          SELECT DISTINCT t.job_id
          FROM {ticks_table} t
          JOIN job_metrics metrics USING (job_id)
          WHERE metrics.symbol = ?
        ),
        job_day_stats AS (
          SELECT
            t.job_id,
            date(min({time_col})) AS day,
            count(*)::BIGINT AS ticks,
            max({time_col}) AS last_timestamp
          FROM {ticks_table} t
          JOIN tick_job_ids ids USING (job_id)
          GROUP BY 1
        ),
        latest_run AS (
          SELECT r.*
          FROM runs r
          JOIN tick_job_ids ids USING (job_id)
          QUALIFY row_number() OVER (PARTITION BY r.job_id ORDER BY r.ended_at DESC NULLS LAST) = 1
        ),
        candidates AS (
          SELECT
            s.day,
            s.job_id,
            latest_run.strategy_id,
            latest_run.scenario_id,
            s.ticks,
            s.last_timestamp,
            CASE WHEN latest_run.status = 'ok' THEN 1 ELSE 0 END AS is_ok,
            CASE WHEN latest_run.strategy_id = ? THEN 1 ELSE 0 END AS is_preferred_strategy
          FROM job_day_stats s
          LEFT JOIN latest_run USING (job_id)
          WHERE s.ticks >= ?
        ),
        day_best AS (
          SELECT
            *,
            row_number() OVER (
              PARTITION BY day
              ORDER BY
                is_ok DESC,
                is_preferred_strategy DESC,
                ticks DESC,
                last_timestamp DESC
            ) AS rank_in_day
          FROM candidates
        )
        SELECT day, job_id, strategy_id, scenario_id, ticks
        FROM day_best
        WHERE rank_in_day = 1
        ORDER BY day
    """.strip()

    rows = con.execute(sql, [symbol, prefer_strategy_id, min_ticks]).fetchall()

    picked: list[ManifestRow] = []
    for day, job_id, strategy_id, scenario_id, ticks in rows:
        if require_ok and (not strategy_id or strategy_id == "" or strategy_id == "?" or strategy_id is None):
            # If we can't even attribute this to a run, treat it as unusable.
            continue
        picked.append(
            ManifestRow(
                day=str(day),
                job_id=str(job_id),
                strategy_id=str(strategy_id or ""),
                scenario_id=str(scenario_id) if scenario_id else None,
                ticks=int(ticks),
            )
        )

    # Keep the first N chronological days.
    picked = picked[:target_days]
    n_picked = len(picked)
    if n_picked < target_days:
        raise RuntimeError(f"Only {n_picked} eligible days found; need {target_days}.")

    out = {
        "run_id": str(cfg["run_id"]),
        "symbol": symbol,
        "selection": {
            "target_days": target_days,
            "min_ticks_per_day": min_ticks,
            "prefer_strategy_id": prefer_strategy_id,
            "require_run_status_ok": require_ok,
            "notes": [
                "One job_id per day, chosen by: runs.status ok, preferred strategy, ticks count.",
                "Days with too few ticks are dropped.",
            ],
        },
        "jobs": [
            {
                "day": r.day,
                "job_id": r.job_id,
                "strategy_id": r.strategy_id,
                "scenario_id": r.scenario_id,
                "ingested_ticks": r.ticks,
            }
            for r in picked
        ],
    }
    _write_json(out_path, out)
    print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

