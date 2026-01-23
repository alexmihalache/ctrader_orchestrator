from __future__ import annotations

import json
import time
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
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, obj: dict[str, Any]) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[cycle_007][manifest][{ts}] {msg}", flush=True)


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    symbol = str(cfg["symbol"])
    in_db = (repo / str(cfg["analysis"]["input_db_path"])).resolve()

    mcfg = dict(cfg.get("manifest") or {})
    target_days = int(mcfg.get("target_days", 90))
    min_ticks = int(mcfg.get("min_ticks_per_day", 80_000))
    prefer_strategy_id = str(mcfg.get("prefer_strategy_id", "tickcapture_v1")).strip()
    require_ok = bool(mcfg.get("require_run_status_ok", True))

    out_dir = Path(__file__).resolve().parent / "manifests"
    _ensure_dir(out_dir)
    out_path = out_dir / f"tick_jobs_cycle_007__{symbol}.json"

    _log(f"db={in_db}")
    _log(f"symbol={symbol} target_days={target_days} min_ticks_per_day={min_ticks}")

    con = duckdb.connect(str(in_db), read_only=True)

    # Decision: compute `day` from the tick table itself (robust to scenario date formatting).
    sql = """
        WITH tick_job_ids AS (
          SELECT DISTINCT t.job_id
          FROM plugin__tickcapture__ticks t
          JOIN job_metrics metrics USING (job_id)
          WHERE metrics.symbol = ?
        ),
        job_day_stats AS (
          SELECT
            t.job_id,
            date(min(t.ts)) AS day,
            count(*)::BIGINT AS ticks,
            max(t.ts) AS last_ts
          FROM plugin__tickcapture__ticks t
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
            s.last_ts,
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
                last_ts DESC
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
        if require_ok and not (strategy_id and str(strategy_id).strip()):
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

    picked = picked[:target_days]
    if len(picked) < target_days:
        raise RuntimeError(f"Only {len(picked)} eligible days found; need {target_days}.")

    out = {
        "run_id": str(cfg["run_id"]),
        "symbol": symbol,
        "selection": {
            "target_days": target_days,
            "min_ticks_per_day": min_ticks,
            "prefer_strategy_id": prefer_strategy_id,
            "require_run_status_ok": require_ok,
            "notes": [
                "One job_id per day, chosen by: runs.status ok, preferred strategy_id, ticks count, last_ts.",
                "Day comes from tick timestamps (date(min(ts))).",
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
    _log(f"wrote {out_path} (days={len(picked)}, range={picked[0].day}..{picked[-1].day})")
    print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

